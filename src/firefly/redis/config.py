"""Redis 连接配置与 redis-py 参数构造。"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import quote

from firefly.utils import TLSConfig, join_host_port, split_host_port


class RedisConfigError(ValueError):
    """Redis 配置无法归一化或无法安全使用。"""


@dataclass(slots=True)
class PoolConfig:
    """Redis 连接池配置，字段语义对齐 Go go-redis.Config。"""

    # max_open_connects 对应 redis-py 的 max_connections。
    max_open_connects: int = 100
    # max_idle_connects 当前 redis-py 无直接等价参数，保留字段用于跨语言配置兼容。
    max_idle_connects: int = 10
    # conn_max_life_time 当前 redis-py 无直接等价参数，保留字段用于后续连接池扩展。
    conn_max_life_time: int = 600
    # socket_timeout 控制命令读写超时，避免请求永久挂起。
    socket_timeout: float = 10.0
    # socket_connect_timeout 控制首次连接超时，默认跟 Go New 内置 Ping 超时保持同量级。
    socket_connect_timeout: float = 10.0
    # health_check_interval 交给 redis-py 维护空闲连接健康检查。
    health_check_interval: int = 30

    def validate(self) -> None:
        """校验连接池边界。"""

        if self.max_open_connects < 0:
            # Go 版只把 0 作为“不设置”，负数没有业务含义。
            raise RedisConfigError("max_open_connects must be greater than or equal to 0")
        if self.max_idle_connects < 0:
            # 空闲连接数保留跨语言配置字段，同样不接受负值。
            raise RedisConfigError("max_idle_connects must be greater than or equal to 0")
        if self.conn_max_life_time < 0:
            # 连接生命周期使用秒，0 表示不设置。
            raise RedisConfigError("conn_max_life_time must be greater than or equal to 0")
        if self.socket_timeout <= 0:
            # 命令超时必须为正数，否则调用行为会变得不可预测。
            raise RedisConfigError("socket_timeout must be greater than 0")
        if self.socket_connect_timeout <= 0:
            # 连接超时必须为正数，避免启动期立即失败或无限等待。
            raise RedisConfigError("socket_connect_timeout must be greater than 0")
        if self.health_check_interval < 0:
            # redis-py 使用 0 表示关闭健康检查，负数没有意义。
            raise RedisConfigError("health_check_interval must be greater than or equal to 0")


@dataclass(slots=True)
class RedisConfig:
    """Redis 客户端初始化配置。"""

    # address 是 host 或 host:port；缺端口时按 Go 版默认 6379 补齐。
    address: str = "127.0.0.1:6379"
    # database 保持 Go 版字符串字段口径，同时兼容 Python 调用方传 int。
    database: str | int = "0"
    # username/password 为空时不写入鉴权参数。
    username: str = ""
    password: str = ""
    # tls 字段完整时启用 rediss 和 redis-py TLS 参数。
    tls: TLSConfig | None = None
    # pool 汇总连接池、超时和健康检查参数。
    pool: PoolConfig = field(default_factory=PoolConfig)
    # timeout 兼容早期同步工厂入口，同时映射连接超时和命令超时。
    timeout: float = 0
    # 以下三个字段保留 Go go-redis.Config 的扁平写法，normalized 时会合并进 pool。
    max_open_connects: int = 0
    max_idle_connects: int = 0
    conn_max_life_time: int = 0
    # decode_responses 为 True 时 redis-py 返回 str，适合多数业务配置。
    decode_responses: bool = True

    def validate(self) -> None:
        """校验配置是否足够创建 redis-py client。"""

        if not self.address.strip():
            # address 是唯一 host 来源，空值无法构造连接参数。
            raise RedisConfigError("address must not be empty")
        # parse_database 会同时处理空字符串、数字字符串和负数校验。
        parse_database(self.database)
        # split_host_port 会处理 IPv6、缺省端口和端口范围。
        split_host_port(self.address, "6379")
        # 连接池字段单独校验，错误信息更贴近具体配置项。
        self._normalized_pool().validate()

    def normalized(self) -> "RedisConfig":
        """返回裁剪空白后的配置副本。"""

        self.validate()
        return replace(
            self,
            address=self.address.strip(),
            username=self.username.strip(),
            password=self.password,
            pool=self._normalized_pool(),
        )

    def _normalized_pool(self) -> PoolConfig:
        """把 Go 风格扁平字段合并进 PoolConfig。"""

        # 复制 pool，避免归一化流程修改调用方传入对象。
        pool = replace(self.pool)
        if self.timeout > 0:
            # timeout 同时控制连接和命令读写，兼容旧同步工厂测试口径。
            pool.socket_connect_timeout = self.timeout
            pool.socket_timeout = self.timeout
        if self.max_open_connects > 0:
            # Go Config.MaxOpenConnects 映射 redis-py max_connections。
            pool.max_open_connects = self.max_open_connects
        if self.max_idle_connects > 0:
            # redis-py 没有直接等价参数，但 RedisOptions 需要保留该元信息。
            pool.max_idle_connects = self.max_idle_connects
        if self.conn_max_life_time > 0:
            # redis-py 当前不直接消费该字段，保留给后续连接池扩展。
            pool.conn_max_life_time = self.conn_max_life_time
        return pool


@dataclass(slots=True)
class RedisOptions:
    """Redis 客户端构造选项，兼容同步工厂和测试读取。"""

    url: str
    client_kwargs: dict[str, object]
    tls_enabled: bool
    max_idle_connects: int = 0
    conn_max_life_time: int = 0


def parse_database(database: str | int) -> int:
    """解析 Redis DB 库号，空字符串表示 0。"""

    if isinstance(database, int):
        # Python 调用方可直接传 int；仍需拒绝负数。
        value = database
    else:
        raw = database.strip()
        if raw == "":
            # 对齐 Go parseDatabase：空字符串使用默认 DB=0。
            return 0
        try:
            value = int(raw)
        except ValueError as exc:
            raise RedisConfigError("invalid redis database") from exc
    if value < 0:
        # redis DB 库号不能为负，Go 包未显式处理，Python 首期做更严格防御。
        raise RedisConfigError("redis database must be greater than or equal to 0")
    return value


def build_redis_url(config: RedisConfig) -> str:
    """构造 redis:// 或 rediss:// URL，不创建网络连接。"""

    normalized = config.normalized()
    host_port = split_host_port(normalized.address, "6379")
    # TLS 字段完整时使用 rediss scheme，否则使用普通 redis scheme。
    scheme = "rediss" if _tls_enabled(normalized.tls) else "redis"
    # URL 中的用户名和密码必须百分号编码，避免特殊字符破坏连接串。
    auth = _auth_part(normalized.username, normalized.password)
    # join_host_port 会自动处理 IPv6 方括号。
    netloc = f"{auth}{join_host_port(host_port.host, host_port.port)}"
    # redis URL 的 path 表达 DB 库号。
    return f"{scheme}://{netloc}/{parse_database(normalized.database)}"


def build_connection_kwargs(config: RedisConfig) -> dict[str, Any]:
    """构造 redis.asyncio.Redis 可接受的关键字参数。"""

    normalized = config.normalized()
    host_port = split_host_port(normalized.address, "6379")
    kwargs: dict[str, Any] = {
        "host": host_port.host,
        "port": int(host_port.port),
        "db": parse_database(normalized.database),
        "decode_responses": normalized.decode_responses,
        "socket_timeout": normalized.pool.socket_timeout,
        "socket_connect_timeout": normalized.pool.socket_connect_timeout,
        "health_check_interval": normalized.pool.health_check_interval,
    }
    if normalized.username:
        # username 只在非空时写入，兼容不启用 ACL 的 Redis。
        kwargs["username"] = normalized.username
    if normalized.password:
        # password 只在非空时写入，避免 redis-py 发送空密码。
        kwargs["password"] = normalized.password
    if normalized.pool.max_open_connects > 0:
        # redis-py 用 max_connections 表达连接池上限。
        kwargs["max_connections"] = normalized.pool.max_open_connects
    if _tls_enabled(normalized.tls):
        # redis-py TLS 参数接受文件路径；字段完整才启用，语义对齐 Go tlsx。
        assert normalized.tls is not None
        kwargs.update(
            {
                "ssl": True,
                "ssl_ca_certs": normalized.tls.ca_cert,
                "ssl_certfile": normalized.tls.client_cert,
                "ssl_keyfile": normalized.tls.client_cert_key,
                "ssl_check_hostname": True,
            }
        )
    return kwargs


def build_redis_options(config: RedisConfig) -> RedisOptions:
    """构造同步 redis.Redis 使用的选项对象，保留旧入口兼容性。"""

    normalized = config.normalized()
    host_port = split_host_port(normalized.address, "6379")
    tls_enabled = _tls_enabled(normalized.tls)
    client_kwargs: dict[str, object] = {
        # host/port/db 是 redis.Redis 的核心连接参数。
        "host": host_port.host,
        "port": int(host_port.port),
        "db": parse_database(normalized.database),
        # socket 超时覆盖连接和读写，避免默认无限等待。
        "socket_connect_timeout": normalized.pool.socket_connect_timeout,
        "socket_timeout": normalized.pool.socket_timeout,
        # 同步工厂明确传 ssl 布尔值，便于测试和排查 TLS 开关。
        "ssl": tls_enabled,
    }
    if normalized.username:
        # username 只在非空时写入，兼容未启用 ACL 的 Redis。
        client_kwargs["username"] = normalized.username
    if normalized.password:
        # password 保持原文传给 redis-py，只有 URL 展示时做百分号编码。
        client_kwargs["password"] = normalized.password
    if normalized.max_open_connects > 0:
        # 同步兼容入口只在调用方显式写 Go 扁平字段时传 max_connections，保持旧默认测试口径。
        client_kwargs["max_connections"] = normalized.pool.max_open_connects
    if tls_enabled:
        # TLS 文件参数只在字段齐全时写入，避免 redis-py 尝试加载半套证书。
        assert normalized.tls is not None
        client_kwargs["ssl_ca_certs"] = normalized.tls.ca_cert
        client_kwargs["ssl_certfile"] = normalized.tls.client_cert
        client_kwargs["ssl_keyfile"] = normalized.tls.client_cert_key
    return RedisOptions(
        url=build_redis_url(normalized),
        client_kwargs=client_kwargs,
        tls_enabled=tls_enabled,
        max_idle_connects=normalized.pool.max_idle_connects,
        conn_max_life_time=normalized.pool.conn_max_life_time,
    )


def _auth_part(username: str, password: str) -> str:
    if not username and not password:
        # 无 ACL/密码配置时 URL 不携带 auth 段。
        return ""
    if username:
        # username:password 两段都需要编码；password 可为空以兼容 ACL 用户无密码场景。
        return f"{quote(username, safe='')}:{quote(password, safe='')}@"
    # 只有 password 时使用 Redis URL 的 :password@ 形式。
    return f":{quote(password, safe='')}@"


def _tls_enabled(tls: TLSConfig | None) -> bool:
    # firefly.utils.TLSConfig.is_complete 语义对齐 Go tlsx：三个文件字段齐全才启用 TLS。
    return bool(tls is not None and tls.is_complete())
