"""Support, Contact/Feedback, In-App Notifications, and Public Config routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession, SettingsDep
from app.core.rate_limit import check_rate_limit, client_ip
from app.models.job import FeedbackMessage
from app.models.notification import Notification
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/support", tags=["Support & Notifications"])


class FeedbackRequest(BaseModel):
    email: EmailStr
    subject: str = Field(min_length=3, max_length=256)
    message: str = Field(min_length=10, max_length=4000)


@router.get("/public-config")
async def public_config(settings: SettingsDep):
    """Non-sensitive frontend runtime configuration."""
    return {
        "turnstile_site_key": settings.turnstile_site_key,
        "max_upload_mb": settings.max_upload_size_bytes // (1024 * 1024),
        "max_pdf_pages": settings.max_pdf_pages,
        "daily_upload_limit": settings.daily_upload_limit,
        "retention_days": settings.retention_days,
    }


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
async def submit_feedback(payload: FeedbackRequest, request: Request, db: DbSession, settings: SettingsDep):
    """Store user feedback/contact message and email admin via Brevo."""
    check_rate_limit(f"feedback:{client_ip(request)}", max_requests=5, window_seconds=300)

    fb = FeedbackMessage(
        email=payload.email.lower(),
        subject=payload.subject,
        message=payload.message,
        status="OPEN",
    )
    db.add(fb)
    await db.flush()

    await NotificationService.send_email(
        db=db,
        user_id=None,
        to_email=settings.email_from,
        subject=f"[ScholarFlow Feedback] {payload.subject}",
        body=f"From: {payload.email}\n\n{payload.message}",
    )
    return {"id": str(fb.id), "status": "received", "message": "Thank you! Your message has been recorded."}


@router.get("/notifications")
async def get_my_notifications(current_user: CurrentUser, db: DbSession, limit: int = 30):
    items = (
        await db.execute(
            select(Notification)
            .where(Notification.user_id == current_user.id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": str(n.id),
            "type": n.type.value,
            "subject": n.subject,
            "body": n.body,
            "status": n.status.value,
            "sent_at": n.sent_at.isoformat() if n.sent_at else None,
            "read_at": n.read_at.isoformat() if n.read_at else None,
        }
        for n in items
    ]


@router.post("/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: str, current_user: CurrentUser, db: DbSession):
    from uuid import UUID
    n = (
        await db.execute(
            select(Notification).where(Notification.id == UUID(notif_id), Notification.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if n:
        n.read_at = datetime.now(timezone.utc)
        await db.flush()
    return {"ok": True}
