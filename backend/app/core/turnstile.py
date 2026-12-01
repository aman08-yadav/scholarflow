"""Cloudflare Turnstile bot-protection verification."""

from __future__ import annotations

import logging

import httpx
from fastapi import HTTPException, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile(token: str | None, remote_ip: str | None = None) -> None:
    """Verify Cloudflare Turnstile token when TURNSTILE_SECRET_KEY is configured."""
    settings = get_settings()
    if not settings.turnstile_secret_key:
        return

    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Human verification check (Turnstile) is required.",
        )

    payload = {"secret": settings.turnstile_secret_key, "response": token}
    if remote_ip:
        payload["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(VERIFY_URL, data=payload)
            body = res.json()
    except Exception as exc:
        logger.warning("Turnstile verification request failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification service temporarily unavailable. Please retry.",
        ) from exc

    if not body.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Human verification failed or expired. Please complete the check again.",
        )
