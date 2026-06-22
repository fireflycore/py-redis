"""同步 redis-py 客户端兼容工厂。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, cast

import redis as redis_py

from firefly.redis.config import RedisConfig, RedisOptions
from firefly.redis.config import build_redis_options as _build_redis_options
from firefly.redis.config import build_redis_url as _build_redis_url


class RedisClientProtocol(Protocol):
    """工厂返回的最小 Redis 客户端协议，方便测试使用 fake client。"""

    def ping(self) -> Any:
        """执行 Redis PING；真实客户端通常返回 True。"""

    def close(self) -> Any:
        """关闭客户端和连接池资源。"""


RedisClientFactory = Callable[..., RedisClientProtocol]


def build_redis_url(config: RedisConfig) -> str:
    """生成 Redis URL；TLS 启用时使用 rediss scheme。"""

    # 兼容模块只透传到 config 中的唯一实现，避免 URL 规则分叉。
    return _build_redis_url(config)


def build_redis_options(config: RedisConfig) -> RedisOptions:
    """生成 redis-py 客户端参数；不创建网络连接。"""

    # 兼容模块只透传到 config 中的唯一实现，避免参数映射分叉。
    return _build_redis_options(config)


def new_client(
    config: RedisConfig,
    *,
    client_factory: RedisClientFactory | None = None,
    ping: bool = True,
) -> RedisClientProtocol:
    """创建 Redis 客户端；默认创建后立即 PING 校验连通性。"""

    options = build_redis_options(config)
    factory = client_factory or cast(RedisClientFactory, redis_py.Redis)
    client = factory(**options.client_kwargs)

    if ping:
        try:
            client.ping()
        except Exception:
            # PING 失败时主动关闭客户端，避免泄漏已打开的连接资源。
            client.close()
            raise

    return client
