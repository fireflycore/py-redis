"""redis-py 异步客户端工厂。"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, TypeVar, cast, overload

from .config import RedisConfig, build_connection_kwargs


class RedisClientProtocol(Protocol):
    """create_async_redis_client 返回对象需要满足的最小协议。"""

    def ping(self) -> object:
        """执行 Redis PING。"""


ClientT = TypeVar("ClientT", bound=RedisClientProtocol)
RedisFactory = Callable[..., ClientT | Awaitable[ClientT]]


@overload
async def create_async_redis_client(
    config: RedisConfig,
    *,
    ping: bool = True,
    client_factory: None = None,
) -> RedisClientProtocol: ...


@overload
async def create_async_redis_client(
    config: RedisConfig,
    *,
    ping: bool = True,
    client_factory: RedisFactory[ClientT],
) -> ClientT: ...


async def create_async_redis_client(
    config: RedisConfig,
    *,
    ping: bool = True,
    client_factory: RedisFactory[ClientT] | None = None,
) -> RedisClientProtocol | ClientT:
    """创建 redis.asyncio.Redis client，并可选执行 PING 校验。"""

    # 参数构造集中在 config 模块，便于单独测试且不触发真实网络连接。
    kwargs = build_connection_kwargs(config)
    # factory 可注入测试桩；未传时使用 redis-py 官方 asyncio client。
    factory = client_factory or _default_client_factory
    client = factory(**kwargs)
    if inspect.isawaitable(client):
        client = await client
    if ping:
        try:
            # Go New 内置 Ping；Python 版保留开关，方便单元测试和延迟连接场景。
            result = client.ping()
            if inspect.isawaitable(result):
                await result
        except BaseException:
            # ping 失败时尽力关闭客户端，避免连接池泄露。
            await _close_client(client)
            raise
    return client


def _default_client_factory(**kwargs: Any) -> RedisClientProtocol:
    # 延迟导入 redis.asyncio，避免只使用 URL/配置 helper 时强制加载 redis-py。
    from redis.asyncio import Redis

    return Redis(**kwargs)


async def _close_client(client: RedisClientProtocol) -> None:
    raw_client = cast(Any, client)
    if hasattr(raw_client, "aclose"):
        # redis-py 5.x 推荐使用 aclose 关闭 asyncio client。
        result = raw_client.aclose()
    elif hasattr(raw_client, "close"):
        # 兼容旧版或测试桩 close 方法。
        result = raw_client.close()
    else:
        # 没有关闭方法时只能忽略，保持异常原样抛给调用方。
        return
    if inspect.isawaitable(result):
        await result
