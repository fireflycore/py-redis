# firefly-redis

`firefly-redis` 是 Firefly Python 的 Redis 公共包，import 根为 `firefly.redis`。

首期能力参考 Go `go-redis`：

- Redis 地址、DB、用户名、密码配置模型。
- TLS 字段对齐 `firefly.utils.TLSConfig`，字段完整时启用 `rediss` / redis-py TLS 参数。
- 连接池大小、超时和健康检查参数映射。
- redis-py `redis.asyncio.Redis` 创建工厂。
- 可选 `PING` 连通性校验。

```python
from firefly.redis import RedisConfig, create_async_redis_client

client = await create_async_redis_client(
    RedisConfig(address="127.0.0.1:6379", database="0"),
    ping=True,
)
```

本包只提供连接配置与工厂，不封装业务缓存命令。
