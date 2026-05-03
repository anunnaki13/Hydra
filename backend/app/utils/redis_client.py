from typing import Any

import redis.asyncio as aioredis

from app.config import get_settings

_redis_pool: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    global _redis_pool
    if _redis_pool is None:
        settings = get_settings()
        _redis_pool = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_pool


async def close_redis() -> None:
    global _redis_pool
    if _redis_pool is not None:
        await _redis_pool.aclose()
        _redis_pool = None


async def get(key: str) -> str | None:
    r = await get_redis()
    return await r.get(key)


async def set(key: str, value: Any, ex: int | None = None) -> None:
    r = await get_redis()
    await r.set(key, value, ex=ex)


async def hget(name: str, key: str) -> str | None:
    r = await get_redis()
    return await r.hget(name, key)


async def hset(name: str, key: str, value: Any) -> None:
    r = await get_redis()
    await r.hset(name, key, value)


async def hincrby(name: str, key: str, amount: int) -> int:
    r = await get_redis()
    return await r.hincrby(name, key, amount)


async def hincrbyfloat(name: str, key: str, amount: float) -> float:
    r = await get_redis()
    return await r.hincrbyfloat(name, key, amount)


async def hgetall(name: str) -> dict[str, str]:
    r = await get_redis()
    return await r.hgetall(name)


async def expire(key: str, seconds: int) -> None:
    r = await get_redis()
    await r.expire(key, seconds)
