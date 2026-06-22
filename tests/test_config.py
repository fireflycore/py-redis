from __future__ import annotations

import pytest
from firefly.utils import TLSConfig

from firefly.redis import PoolConfig, RedisConfig, RedisConfigError, build_connection_kwargs, build_redis_url, parse_database


def test_parse_database_empty_string_defaults_to_zero() -> None:
    assert parse_database("") == 0
    assert parse_database("2") == 2
    assert parse_database(3) == 3


def test_parse_database_rejects_invalid_value() -> None:
    with pytest.raises(RedisConfigError):
        parse_database("bad")
    with pytest.raises(RedisConfigError):
        parse_database("-1")


def test_build_redis_url_with_auth_and_tls() -> None:
    config = RedisConfig(
        address="redis.internal:6380",
        database="4",
        username="svc",
        password="p@ ss",
        tls=TLSConfig(ca_cert="/ca.pem", client_cert="/client.pem", client_cert_key="/client.key"),
    )

    assert build_redis_url(config) == "rediss://svc:p%40%20ss@redis.internal:6380/4"


def test_build_connection_kwargs_maps_pool_and_tls_fields() -> None:
    config = RedisConfig(
        address="127.0.0.1",
        database=1,
        username="svc",
        password="secret",
        pool=PoolConfig(max_open_connects=20, socket_timeout=3.0, socket_connect_timeout=2.0),
        tls=TLSConfig(ca_cert="/ca.pem", client_cert="/client.pem", client_cert_key="/client.key"),
    )

    kwargs = build_connection_kwargs(config)

    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == 6379
    assert kwargs["db"] == 1
    assert kwargs["username"] == "svc"
    assert kwargs["password"] == "secret"
    assert kwargs["max_connections"] == 20
    assert kwargs["ssl"] is True
    assert kwargs["ssl_ca_certs"] == "/ca.pem"


def test_pool_config_rejects_negative_values() -> None:
    config = RedisConfig(pool=PoolConfig(max_open_connects=-1))

    with pytest.raises(RedisConfigError):
        config.validate()
