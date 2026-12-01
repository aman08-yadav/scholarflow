"""Admin Console routes — User management, Invitations, Analytics, Provider & PG Worker Health."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession, SettingsDep
from app.models.application import Application, ApplicationStatus
from app.models.document import Document
from app.models.job import Job, JobStatus, StaffInvitation
from app.models.user import User, UserRole
from app.providers.verification.provider import create_verification_registry
from app.schemas.user import StaffInviteCreate, UserResponse, UserRoleUpdate
from app.services.db_audit_service import DbAuditService
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/admin", tags=["Admin"])


def _require_admin(user) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")


@router.get("/users", response_model=list[UserResponse])
async def list_users(current_user: CurrentUser, db: DbSession, limit: int = 50, offset: int = 0):
    _require_admin(current_user)
    users = (await db.execute(select(User).order_by(User.created_at.desc()).limit(limit).offset(offset))).scalars().all()
    return list(users)


@router.put("/users/{user_id}/role", response_model=UserResponse)
async def update_user_role(
    user_id: UUID,
    payload: UserRoleUpdate,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    _require_admin(current_user)
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    before = {"role": user.role.value, "is_active": user.is_active}
    user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    await db.flush()

    await DbAuditService.log(
        db,
        action="USER_ROLE_UPDATED",
        resource_type="user",
        resource_id=str(user.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        before=before,
        after={"role": user.role.value, "is_active": user.is_active},
    )
    return user


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
async def invite_staff(
    payload: StaffInviteCreate,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
):
    """Create an invitation-only onboarding token for REVIEWER, ADMIN, or AUDITOR."""
    _require_admin(current_user)
    if payload.role == UserRole.APPLICANT:
        raise HTTPException(status_code=400, detail="Applicants use open self-signup.")

    raw_token = secrets.token_urlsafe(24)
    inv = StaffInvitation(
        email=payload.email.lower(),
        role=payload.role.value,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        invited_by=current_user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(inv)
    await db.flush()

    await NotificationService.send_email(
        db=db,
        user_id=None,
        to_email=payload.email.lower(),
        subject=f"ScholarFlow Staff Invitation ({payload.role.value})",
        body=f"You have been invited as {payload.role.value}. Accept here:\n{settings.frontend_url}/accept-invite?token={raw_token}",
    )

    await DbAuditService.log(
        db,
        action="STAFF_INVITED",
        resource_type="staff_invitation",
        resource_id=str(inv.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"email": payload.email.lower(), "role": payload.role.value},
    )
    return {"id": str(inv.id), "email": inv.email, "role": inv.role, "expires_at": inv.expires_at.isoformat()}


@router.get("/analytics")
async def get_analytics(current_user: CurrentUser, db: DbSession):
    _require_admin(current_user)

    total_users = (await db.execute(select(func.count(User.id)))).scalar_one()
    total_apps = (await db.execute(select(func.count(Application.id)))).scalar_one()
    total_docs = (await db.execute(select(func.count(Document.id)).where(Document.deleted_at.is_(None)))).scalar_one()

    status_counts = {}
    for st in ApplicationStatus:
        cnt = (await db.execute(select(func.count(Application.id)).where(Application.status == st))).scalar_one()
        status_counts[st.value] = cnt

    return {
        "total_users": total_users,
        "total_applications": total_apps,
        "total_documents": total_docs,
        "applications_by_status": status_counts,
    }


@router.get("/providers/health")
async def providers_health(current_user: CurrentUser):
    _require_admin(current_user)
    registry = create_verification_registry()
    return await registry.health_check_all()


@router.get("/workers/health")
async def workers_health(current_user: CurrentUser, db: DbSession):
    """Return PostgreSQL job queue metrics, failure count, last job time, and process RAM."""
    _require_admin(current_user)

    queued = (
        await db.execute(select(func.count(Job.id)).where(Job.status.in_([JobStatus.QUEUED, JobStatus.RETRY])))
    ).scalar_one()
    processing = (
        await db.execute(select(func.count(Job.id)).where(Job.status == JobStatus.PROCESSING))
    ).scalar_one()
    failed = (
        await db.execute(select(func.count(Job.id)).where(Job.status == JobStatus.FAILED))
    ).scalar_one()
    latest = (await db.execute(select(Job).order_by(Job.updated_at.desc()).limit(1))).scalar_one_or_none()

    rss_mb = None
    try:
        with open("/proc/self/status", "r") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    rss_mb = round(int(line.split()[1]) / 1024.0, 1)
                    break
    except Exception:
        pass

    return {
        "worker_status": "online",
        "queue_backend": "postgresql_skip_locked",
        "queue_length": queued,
        "processing_count": processing,
        "failure_count": failed,
        "last_job_at": latest.updated_at.isoformat() if latest else None,
        "last_job_status": latest.status.value if latest else None,
        "memory_rss_mb": rss_mb,
    }
