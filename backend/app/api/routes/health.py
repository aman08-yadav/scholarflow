"""Health and Readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.core.dependencies import DbSession, SettingsDep
from app.services.storage_service import get_storage_service

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health():
    """Liveness probe."""
    return {"status": "ok", "service": "scholarflow-api"}


@router.get("/ready")
async def readiness(db: DbSession, settings: SettingsDep):
    """Readiness probe checking PostgreSQL, Optional Upstash Redis, and Object Storage."""
    checks: dict[str, str] = {}

    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"

    redis_url = settings.upstash_redis_url or settings.redis_url
    if not redis_url:
        checks["redis"] = "in_memory_fallback"
    else:
        try:
            import redis.asyncio as aioredis
            r = aioredis.from_url(redis_url)
            await r.ping()
            await r.aclose()
            checks["redis"] = "ok"
        except Exception as e:
            checks["redis"] = f"degraded: {e}"

    try:
        storage = get_storage_service()
        checks["storage"] = "ok" if storage.check_health() else "degraded"
    except Exception as e:
        checks["storage"] = f"error: {e}"

    is_ready = checks.get("database") == "ok" and checks.get("storage") == "ok"
    return {"status": "ready" if is_ready else "degraded", "checks": checks}
