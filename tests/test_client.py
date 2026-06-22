from __future__ import annotations

import pytest

from firefly.redis import RedisConfig, create_async_redis_client


class FakeRedis:
    def __init__(self, *, fail_ping: bool = False, **kwargs: object) -> None:
        self.kwargs = kwargs
        self.fail_ping = fail_ping
        self.ping_called = False
        self.closed = False

    async def ping(self) -> bool:
        self.ping_called = True
        if self.fail_ping:
            raise RuntimeError("redis down")
        return True

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_create_async_redis_client_uses_factory_and_pings() -> None:
    created: list[FakeRedis] = []

    def factory(**kwargs: object) -> FakeRedis:
        client = FakeRedis(**kwargs)  # type: ignore[arg-type]
        created.append(client)
        return client

    client = await create_async_redis_client(RedisConfig(address="redis:6379", database="2"), client_factory=factory)

    assert client.ping_called is True
    assert client.kwargs["host"] == "redis"
    assert client.kwargs["db"] == 2


@pytest.mark.asyncio
async def test_create_async_redis_client_closes_client_when_ping_fails() -> None:
    created: list[FakeRedis] = []

    def factory(**kwargs: object) -> FakeRedis:
        client = FakeRedis(fail_ping=True, **kwargs)
        created.append(client)
        return client

    with pytest.raises(RuntimeError):
        await create_async_redis_client(RedisConfig(), client_factory=factory)

    assert created[0].closed is True


@pytest.mark.asyncio
async def test_create_async_redis_client_can_skip_ping() -> None:
    def factory(**kwargs: object) -> FakeRedis:
        return FakeRedis(**kwargs)  # type: ignore[arg-type]

    client = await create_async_redis_client(RedisConfig(), ping=False, client_factory=factory)

    assert client.ping_called is False
