"""Firefly Redis 公共入口。"""

from __future__ import annotations

from firefly.utils import TLSConfig

from .client import RedisClientProtocol, RedisFactory, create_async_redis_client
from .config import (
    PoolConfig,
    RedisConfig,
    RedisConfigError,
    RedisOptions,
    build_connection_kwargs,
    build_redis_options,
    build_redis_url,
    parse_database,
)
from .factory import RedisClientFactory, new_client

__all__ = [
    "PoolConfig",
    "RedisClientFactory",
    "RedisClientProtocol",
    "RedisConfig",
    "RedisConfigError",
    "RedisFactory",
    "RedisOptions",
    "TLSConfig",
    "build_connection_kwargs",
    "build_redis_options",
    "build_redis_url",
    "create_async_redis_client",
    "new_client",
    "parse_database",
]
