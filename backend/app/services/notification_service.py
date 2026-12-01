"""
Notification Service — Real Brevo / Resend Transactional Email, SMS (disabled adapter), and In-App notifications.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.notification import Notification, NotificationStatus, NotificationType

logger = logging.getLogger(__name__)


class NotificationService:
    """Send notifications across channels and persist in-app records."""

    @staticmethod
    async def send_in_app(
        db: AsyncSession,
        user_id: UUID,
        subject: str,
        body: str,
        metadata: dict[str, Any] | None = None,
    ) -> Notification:
        notif = Notification(
            user_id=user_id,
            type=NotificationType.IN_APP,
            subject=subject,
            body=body,
            status=NotificationStatus.SENT,
            sent_at=datetime.now(timezone.utc),
            metadata_json=metadata,
        )
        db.add(notif)
        await db.flush()
        return notif

    @staticmethod
    async def send_email(
        db: AsyncSession | None,
        user_id: UUID | None,
        to_email: str,
        subject: str,
        body: str,
        html_body: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        provider = "console"
        status_val = NotificationStatus.SENT
        error_msg: str | None = None

        if settings.brevo_api_key:
            provider = "brevo"
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    res = await client.post(
                        "https://api.brevo.com/v3/smtp/email",
                        headers={
                            "api-key": settings.brevo_api_key,
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                        },
                        json={
                            "sender": {"name": settings.app_name, "email": settings.email_from},
                            "to": [{"email": to_email}],
                            "subject": subject,
                            "textContent": body,
                            "htmlContent": html_body or f"<pre style='font-family:sans-serif'>{body}</pre>",
                        },
                    )
                    if res.status_code not in (200, 201, 202):
                        status_val = NotificationStatus.FAILED
                        error_msg = f"Brevo HTTP {res.status_code}: {res.text[:200]}"
                        logger.warning("Brevo email failed: %s", error_msg)
            except Exception as exc:
                status_val = NotificationStatus.FAILED
                error_msg = str(exc)
                logger.warning("Brevo email exception: %s", exc)
        elif settings.resend_api_key:
            provider = "resend"
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    res = await client.post(
                        "https://api.resend.com/emails",
                        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                        json={
                            "from": f"{settings.app_name} <{settings.email_from}>",
                            "to": [to_email],
                            "subject": subject,
                            "text": body,
                        },
                    )
                    if res.status_code not in (200, 201):
                        status_val = NotificationStatus.FAILED
                        error_msg = f"Resend HTTP {res.status_code}"
            except Exception as exc:
                status_val = NotificationStatus.FAILED
                error_msg = str(exc)
        else:
            logger.info("[EMAIL CONSOLE] To=%s | Subject=%s | Body=%s", to_email, subject, body[:120])

        if db is not None and user_id is not None:
            notif = Notification(
                user_id=user_id,
                type=NotificationType.EMAIL,
                subject=subject,
                body=body,
                status=status_val,
                sent_at=datetime.now(timezone.utc),
                metadata_json={"to": to_email, "provider": provider, "error": error_msg, **(metadata or {})},
            )
            db.add(notif)
            await db.flush()

        return {
            "status": status_val.value.lower(),
            "provider": provider,
            "simulated": provider == "console",
            "error": error_msg,
        }

    @staticmethod
    async def send_sms(
        db: AsyncSession,
        user_id: UUID | None,
        to_phone: str,
        body: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        logger.info("[SMS DISABLED] To=%s | Body=%s", to_phone, body[:80])
        if user_id:
            notif = Notification(
                user_id=user_id,
                type=NotificationType.SMS,
                subject="SMS Notification (Disabled)",
                body=body,
                status=NotificationStatus.FAILED,
                sent_at=datetime.now(timezone.utc),
                metadata_json={"to": to_phone, "provider": "disabled", **(metadata or {})},
            )
            db.add(notif)
            await db.flush()
        return {"status": "disabled", "provider": "disabled", "simulated": True}
