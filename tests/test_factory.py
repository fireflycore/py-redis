from __future__ import annotations

from typing import Any

import pytest

from firefly.redis import RedisConfig, build_redis_options, build_redis_url, new_client
from firefly.utils.tlsx import TLSConfig


class FakeRedis:
    def __init__(self, **kwargs: object) -> None:
        self.kwargs = kwargs
        self.closed = False
        self.ping_calls = 0
        self.ping_error = kwargs.pop("_ping_error", None)

    def ping(self) -> bool:
        self.ping_calls += 1
        if self.ping_error is not None:
            raise RuntimeError(str(self.ping_error))
        return True

    def close(self) -> None:
        self.closed = True


def test_build_options_default_address_database_and_timeout() -> None:
    config = RedisConfig(address="redis.service", timeout=5)

    options = build_redis_options(config)

    assert options.url == "redis://redis.service:6379/0"
    assert options.client_kwargs == {
        "host": "redis.service",
        "port": 6379,
        "db": 0,
        "socket_connect_timeout": 5,
        "socket_timeout": 5,
        "ssl": False,
    }


def test_build_options_auth_pool_and_database() -> None:
    config = RedisConfig(
        address="redis.service:6380",
        database="3",
        username="firefly",
        password="p@ ss",
        max_open_connects=20,
        max_idle_connects=5,
        conn_max_life_time=60,
    )

    options = build_redis_options(config)

    assert options.url == "redis://firefly:p%40%20ss@redis.service:6380/3"
    assert options.client_kwargs["username"] == "firefly"
    assert options.client_kwargs["password"] == "p@ ss"
    assert options.client_kwargs["max_connections"] == 20
    assert options.max_idle_connects == 5
    assert options.conn_max_life_time == 60
    assert "max_idle_connects" not in options.client_kwargs
    assert "conn_max_life_time" not in options.client_kwargs


def test_tls_config_enables_rediss_and_ssl_file_options() -> None:
    config = RedisConfig(
        address="[::1]:6380",
        tls=TLSConfig(
            ca_cert="/certs/ca.pem",
            client_cert="/certs/client.pem",
            client_cert_key="/certs/client-key.pem",
        ),
    )

    options = build_redis_options(config)

    assert build_redis_url(config) == "rediss://[::1]:6380/0"
    assert options.tls_enabled is True
    assert options.client_kwargs["host"] == "::1"
    assert options.client_kwargs["ssl"] is True
    assert options.client_kwargs["ssl_ca_certs"] == "/certs/ca.pem"
    assert options.client_kwargs["ssl_certfile"] == "/certs/client.pem"
    assert options.client_kwargs["ssl_keyfile"] == "/certs/client-key.pem"


def test_incomplete_tls_config_does_not_enable_ssl() -> None:
    config = RedisConfig(address="redis.service", tls=TLSConfig(ca_cert="/certs/ca.pem"))

    options = build_redis_options(config)

    assert options.url == "redis://redis.service:6379/0"
    assert options.tls_enabled is False
    assert options.client_kwargs["ssl"] is False


def test_new_client_pings_and_returns_fake_client() -> None:
    created: list[FakeRedis] = []

    def factory(**kwargs: object) -> FakeRedis:
        client = FakeRedis(**kwargs)
        created.append(client)
        return client

    client = new_client(RedisConfig(address="localhost:6380"), client_factory=factory)

    assert client is created[0]
    assert created[0].kwargs["host"] == "localhost"
    assert created[0].kwargs["port"] == 6380
    assert created[0].ping_calls == 1
    assert created[0].closed is False


def test_new_client_closes_on_ping_failure() -> None:
    created: list[FakeRedis] = []

    def factory(**kwargs: Any) -> FakeRedis:
        client = FakeRedis(**kwargs, _ping_error="down")
        created.append(client)
        return client

    with pytest.raises(RuntimeError, match="down"):
        new_client(RedisConfig(address="localhost"), client_factory=factory)

    assert created[0].closed is True
