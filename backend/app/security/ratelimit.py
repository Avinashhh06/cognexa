"""Fixed-window rate limiter. Redis-backed when available, in-memory fallback (single process)."""
import time
from collections import defaultdict

from app.core.errors import RateLimitedError


class RateLimiter:
    def __init__(self, redis_client=None):
        self._redis = redis_client
        self._mem: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))

    def hit(self, key: str, limit: int, window_seconds: int = 60) -> None:
        bucket = int(time.time() // window_seconds)
        if self._redis is not None:
            rkey = f"rl:{key}:{bucket}"
            try:
                count = self._redis.incr(rkey)
                if count == 1:
                    self._redis.expire(rkey, window_seconds)
            except Exception:  # Redis down: fail open to in-memory, never block logins on infra
                count = self._bump(key, bucket)
        else:
            count = self._bump(key, bucket)
        if count > limit:
            raise RateLimitedError("Too many requests. Try again shortly.")

    def _bump(self, key: str, bucket: int) -> int:
        b, c = self._mem[key]
        c = c + 1 if b == bucket else 1
        self._mem[key] = (bucket, c)
        return c

    def reset(self) -> None:
        self._mem.clear()


login_limiter = RateLimiter()
