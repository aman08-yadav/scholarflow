"""FastAPI dependency injection helpers."""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Annotated, AsyncGenerator
from uuid import UUID

import boto3
from fastapi import Depends, HTTPException, Request, status
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings as _get_settings
from app.core.security import decode_token

# ── Engine & Session factory (lazy singletons) ────────────────────────

_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _get_engine(settings: Settings):
    global _engine  # noqa: PLW0603
    if _engine is None:
        _engine = create_async_engine(
            settings.database_url,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_timeout=settings.database_pool_timeout,
            echo=settings.database_echo,
        )
    return _engine


def _get_session_factory(settings: Settings) -> async_sessionmaker[AsyncSession]:
    global _session_factory  # noqa: PLW0603
    if _session_factory is None:
        engine = _get_engine(settings)
        _session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return _session_factory


# ── get_settings ───────────────────────────────────────────────────────


def get_settings() -> Settings:
    """Return cached application settings."""
    return _get_settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]


# ── get_db ─────────────────────────────────────────────────────────────


async def get_db(settings: SettingsDep) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session, rolling back on error."""
    factory = _get_session_factory(settings)
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


DbSession = Annotated[AsyncSession, Depends(get_db)]


# ── get_current_user ───────────────────────────────────────────────────


async def get_current_user(
    request: Request,
    db: DbSession,
    settings: SettingsDep,
):
    """Extract and validate the Bearer token, return the User ORM object."""
    from app.models.user import User  # local import to avoid circular deps

    auth_header: str | None = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = auth_header.split(" ", 1)[1]
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise JWTError("Not an access token")
        user_id = UUID(payload["sub"])
    except (JWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deactivated")
    if user.locked_until and user.locked_until > time.time():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account temporarily locked")
    return user


CurrentUser = Annotated["User", Depends(get_current_user)]  # type: ignore[name-defined]


# ── require_role ───────────────────────────────────────────────────────


def require_role(*roles: str):
    """Return a dependency that checks the current user has one of *roles*."""

    async def _check(current_user: CurrentUser):
        if current_user.role.value not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.value}' is not permitted. Required: {roles}",
            )
        return current_user

    return _check


# ── get_storage_client ─────────────────────────────────────────────────

_s3_client = None


def get_storage_client(settings: SettingsDep):
    """Return a boto3 S3 client configured from settings."""
    global _s3_client  # noqa: PLW0603
    if _s3_client is None:
        kwargs: dict = {
            "service_name": "s3",
            "region_name": settings.s3_region,
        }
        if settings.s3_endpoint_url:
            kwargs["endpoint_url"] = settings.s3_endpoint_url
        if settings.s3_access_key_id:
            kwargs["aws_access_key_id"] = settings.s3_access_key_id
            kwargs["aws_secret_access_key"] = settings.s3_secret_access_key
        _s3_client = boto3.client(**kwargs)
    return _s3_client


StorageClient = Annotated[object, Depends(get_storage_client)]


# ── rate_limiter ───────────────────────────────────────────────────────

# Simple in-memory sliding-window rate limiter (use Redis in prod cluster).
_request_counts: dict[str, list[float]] = defaultdict(list)


async def rate_limiter(request: Request, settings: SettingsDep) -> None:
    """Raise 429 if the caller exceeds the per-minute rate limit."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = 60.0
    # Prune old entries
    _request_counts[client_ip] = [t for t in _request_counts[client_ip] if now - t < window]
    if len(_request_counts[client_ip]) >= settings.rate_limit_per_minute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again later.",
        )
    _request_counts[client_ip].append(now)
