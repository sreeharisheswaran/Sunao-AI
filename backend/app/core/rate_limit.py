"""Thread-safe in-memory sliding-window rate limiter.

For multi-instance production deployments, replace the store with Redis.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait before retrying.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def client_identifier(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_auth_rate_limit(request: Request) -> None:
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return
    rate_limiter.check(
        f"auth:{client_identifier(request)}",
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
        window_seconds=60,
    )


def enforce_ai_rate_limit(request: Request, user_key: str | None = None) -> None:
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return
    ident = user_key or client_identifier(request)
    rate_limiter.check(
        f"ai:{ident}",
        limit=settings.AI_RATE_LIMIT_PER_MINUTE,
        window_seconds=60,
    )
