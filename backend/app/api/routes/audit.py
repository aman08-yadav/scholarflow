"""Audit & Compliance routes (Auditor / Admin read-only)."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.models.audit import AuditLog
from app.models.user import UserRole
from app.schemas.review import AuditLogResponse
from app.services.db_audit_service import DbAuditService

router = APIRouter(prefix="/audit", tags=["Audit"])


def _require_auditor_or_admin(user) -> None:
    if user.role not in (UserRole.AUDITOR, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Auditor or Admin role required")


@router.get("/logs", response_model=list[AuditLogResponse])
async def get_audit_logs(
    current_user: CurrentUser,
    db: DbSession,
    action: str | None = None,
    resource_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    _require_auditor_or_admin(current_user)
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    stmt = stmt.order_by(AuditLog.timestamp.desc()).limit(limit).offset(offset)
    logs = (await db.execute(stmt)).scalars().all()
    return list(logs)


@router.get("/verify-chain")
async def verify_audit_chain(current_user: CurrentUser, db: DbSession):
    """Verify SHA-256 hash chain integrity of the entire audit log."""
    _require_auditor_or_admin(current_user)
    return await DbAuditService.verify_chain(db)


@router.get("/export")
async def export_audit_logs_csv(current_user: CurrentUser, db: DbSession):
    """Export audit logs as CSV."""
    _require_auditor_or_admin(current_user)
    logs = (await db.execute(select(AuditLog).order_by(AuditLog.timestamp.asc()))).scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "timestamp", "user_id", "action", "resource_type", "resource_id", "ip_address", "prev_hash", "hash"])
    for log in logs:
        writer.writerow([
            str(log.id),
            log.timestamp.isoformat(),
            str(log.user_id) if log.user_id else "",
            log.action,
            log.resource_type,
            log.resource_id or "",
            log.ip_address or "",
            log.prev_hash or "",
            log.hash,
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="scholarflow-audit-log.csv"'},
    )
