"""Rate limiting with Upstash Redis (free tier) and graceful in-memory fallback."""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from threading import Lock

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_mem_buckets: dict[str, list[float]] = defaultdict(list)
_mem_lock = Lock()
_redis_client = None


def _get_redis():
    global _redis_client  # noqa: PLW0603
    settings = get_settings()
    url = settings.upstash_redis_url or settings.redis_url
    if not url:
        return None
    if _redis_client is None:
        try:
            import redis
            _redis_client = redis.from_url(url, socket_connect_timeout=2, socket_timeout=2, decode_responses=True)
        except Exception as exc:
            logger.warning("Redis unavailable, using in-memory rate limiter: %s", exc)
            return None
    return _redis_client


def check_rate_limit(key: str, max_requests: int = 30, window_seconds: int = 60) -> None:
    """Enforce a sliding-window rate limit. Degrades gracefully if Redis is unavailable."""
    r = _get_redis()
    if r is not None:
        try:
            pipe = r.pipeline()
            r_key = f"rl:{key}:{int(time.time() // window_seconds)}"
            pipe.incr(r_key)
            pipe.expire(r_key, window_seconds + 5)
            count, _ = pipe.execute()
            if int(count) > max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait a minute and try again.",
                )
            return
        except HTTPException:
            raise
        except Exception as exc:
            logger.debug("Redis rate-limit fallback to memory: %s", exc)

    now = time.time()
    cutoff = now - window_seconds
    with _mem_lock:
        timestamps = [t for t in _mem_buckets[key] if t > cutoff]
        if len(timestamps) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a minute and try again.",
            )
        timestamps.append(now)
        _mem_buckets[key] = timestamps


def client_ip(request: Request) -> str:
    fwd = request.headers.get("X-Forwarded-For")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
