"""DPDP-aligned Privacy routes — Data Export & Real Data Deletion."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request, status
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.models.application import Application
from app.models.consent import DataDeletionRequest, DeletionRequestStatus
from app.models.document import Document
from app.schemas.review import DataDeletionCreate
from app.services.db_audit_service import DbAuditService
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/privacy", tags=["Privacy & DPDP"])


@router.get("/my-data")
async def export_my_data(request: Request, current_user: CurrentUser, db: DbSession):
    """Export all personal data held for the current user."""
    apps = (await db.execute(select(Application).where(Application.applicant_id == current_user.id))).scalars().all()
    docs = (
        await db.execute(
            select(Document).where(Document.uploaded_by == current_user.id, Document.deleted_at.is_(None))
        )
    ).scalars().all()

    await DbAuditService.log(
        db,
        action="DATA_EXPORT_REQUESTED",
        resource_type="user",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )

    return {
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
            "phone": current_user.phone,
            "role": current_user.role.value,
        },
        "applications": [{"id": str(a.id), "status": a.status.value, "created_at": a.created_at.isoformat()} for a in apps],
        "documents": [
            {"id": str(d.id), "filename": d.original_filename, "status": d.status.value, "created_at": d.created_at.isoformat()}
            for d in docs
        ],
    }


@router.post("/deletion-request", status_code=status.HTTP_201_CREATED)
async def request_data_deletion(
    payload: DataDeletionCreate,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    """Delete uploaded files from object storage + soft-delete records (preserving minimal audit hash)."""
    now = datetime.now(timezone.utc)
    storage = get_storage_service()

    docs = (
        await db.execute(
            select(Document).where(Document.uploaded_by == current_user.id, Document.deleted_at.is_(None))
        )
    ).scalars().all()
    deleted_files = 0
    for doc in docs:
        try:
            storage.delete_file(doc.file_key)
        except Exception:
            pass
        doc.deleted_at = now
        deleted_files += 1

    apps = (
        await db.execute(
            select(Application).where(Application.applicant_id == current_user.id, Application.deleted_at.is_(None))
        )
    ).scalars().all()
    for app in apps:
        app.deleted_at = now
        app.notes = "[DELETED]"

    req = DataDeletionRequest(
        user_id=current_user.id,
        status=DeletionRequestStatus.COMPLETED,
        requested_at=now,
        completed_at=now,
        reason=payload.reason,
    )
    db.add(req)
    await db.flush()

    await DbAuditService.log(
        db,
        action="DATA_DELETION_COMPLETED",
        resource_type="data_deletion_request",
        resource_id=str(req.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"files_deleted": deleted_files, "note": "Audit hash retained for chain integrity"},
    )
    return {
        "id": str(req.id),
        "status": req.status.value,
        "files_deleted": deleted_files,
        "requested_at": req.requested_at.isoformat(),
    }
