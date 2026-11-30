"""Fixed-window rate limits (login and ask), in Redis, or in memory for tests and single runs."""

from __future__ import annotations

import threading
import time
from typing import Protocol


class Limiter(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Count one request; True when it is within the limit."""
        ...


class MemoryLimiter:
    def __init__(self) -> None:
        self.counts: dict[tuple[str, int], int] = {}
        self.lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        window = int(time.time() // window_seconds)
        with self.lock:
            count = self.counts.get((key, window), 0) + 1
            self.counts[(key, window)] = count
            if len(self.counts) > 100_000:
                self.counts = {k: v for k, v in self.counts.items() if k[1] >= window}
        return count <= limit


class RedisLimiter:
    def __init__(self, url: str) -> None:
        import redis

        self.client = redis.Redis.from_url(url, socket_timeout=2)

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        window = int(time.time() // window_seconds)
        name = f"gc:rl:{key}:{window}"
        pipe = self.client.pipeline()
        pipe.incr(name)
        pipe.expire(name, window_seconds + 5)
        count = int(pipe.execute()[0])
        return count <= limit


def make_limiter(redis_url: str) -> Limiter:
    return RedisLimiter(redis_url) if redis_url else MemoryLimiter()
