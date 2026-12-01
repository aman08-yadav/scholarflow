"""Document Upload (with quotas & bomb protection), PG Queue status, Field Correction, and Verification routes."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import magic
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from PIL import Image
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession, SettingsDep
from app.core.rate_limit import check_rate_limit, client_ip
from app.models.document import Document, DocumentStatus
from app.models.job import Job, JobStatus
from app.models.ocr import ClassificationResult, ExtractedField
from app.models.user import UserRole
from app.providers.verification.provider import QRSignatureVerifier, create_verification_registry
from app.schemas.document import (
    ClassificationOverrideRequest,
    ClassificationResponse,
    DocumentResponse,
    ExtractedFieldResponse,
    FieldCorrectionRequest,
    PreviewUrlResponse,
)
from app.services.db_audit_service import DbAuditService
from app.services.storage_service import get_storage_service
from app.tasks.pg_worker import enqueue_document_ocr_job

router = APIRouter(prefix="/documents", tags=["Documents"])

Image.MAX_IMAGE_PIXELS = 25_000_000


def _sanitize_filename(name: str) -> str:
    base = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return (cleaned or "document")[:120]


def _check_doc_access(doc: Document, user) -> None:
    if user.role == UserRole.APPLICANT and doc.uploaded_by != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
    file: UploadFile = File(...),
    application_id: UUID | None = Form(default=None),
):
    """Upload a document with magic-byte sniffing, fair-use quotas, bomb protection, S3 storage, and PG OCR job."""
    check_rate_limit(f"upload:{current_user.id}:{client_ip(request)}", max_requests=20, window_seconds=300)

    # Fair-use quota 1: daily upload count
    day_ago = datetime.now(timezone.utc) - timedelta(hours=24)
    daily_count = (
        await db.execute(
            select(func.count(Document.id)).where(
                Document.uploaded_by == current_user.id,
                Document.created_at >= day_ago,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    if daily_count >= settings.daily_upload_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily upload quota reached ({settings.daily_upload_limit} files per 24 hours). Please try again tomorrow.",
        )

    # Fair-use quota 2: per-user total storage
    used_bytes = (
        await db.execute(
            select(func.coalesce(func.sum(Document.file_size), 0)).where(
                Document.uploaded_by == current_user.id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one()

    file_bytes = await file.read()
    if len(file_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(file_bytes) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds free-tier maximum size of {settings.max_upload_size_bytes // (1024 * 1024)} MB.",
        )
    if used_bytes + len(file_bytes) > settings.user_storage_quota_bytes:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Your storage quota (50 MB) is full. Delete old documents or wait for 30-day cleanup.",
        )

    # Magic-byte MIME verification
    detected_mime = magic.from_buffer(file_bytes[:4096], mime=True)
    if detected_mime not in settings.allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{detected_mime}'. Allowed: PDF, JPG, PNG, TIFF, WEBP.",
        )

    # Image / PDF bomb protection
    if detected_mime == "application/pdf":
        try:
            from pdf2image import pdfinfo_from_bytes
            info = pdfinfo_from_bytes(file_bytes)
            pages = int(info.get("Pages", 1))
            if pages > settings.max_pdf_pages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"PDF has {pages} pages, exceeding the free-tier limit of {settings.max_pdf_pages} pages.",
                )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid or corrupted PDF file.")
    else:
        try:
            with Image.open(io.BytesIO(file_bytes)) as im:
                im.verify()
        except Image.DecompressionBombError:
            raise HTTPException(status_code=400, detail="Image exceeds safe pixel dimensions (25MP limit).")
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid or corrupted image file.")

    file_hash = hashlib.sha256(file_bytes).hexdigest()
    dup_stmt = select(Document).where(
        Document.uploaded_by == current_user.id,
        Document.file_hash_sha256 == file_hash,
        Document.deleted_at.is_(None),
    )
    if application_id:
        dup_stmt = dup_stmt.where(Document.application_id == application_id)
    dup = (await db.execute(dup_stmt)).scalar_one_or_none()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate document already uploaded (id={dup.id}).",
        )

    safe_name = _sanitize_filename(file.filename or "document")
    doc_id = uuid.uuid4()
    s3_key = f"documents/{current_user.id}/{doc_id}/{safe_name}"

    storage = get_storage_service()
    storage.ensure_bucket_exists()
    storage.upload_file(file_bytes, s3_key, content_type=detected_mime)

    doc = Document(
        id=doc_id,
        uploaded_by=current_user.id,
        application_id=application_id,
        file_key=s3_key,
        original_filename=safe_name,
        mime_type=detected_mime,
        file_size=len(file_bytes),
        file_hash_sha256=file_hash,
        status=DocumentStatus.QUEUED_OCR,
        page_count=0,
    )
    db.add(doc)
    await db.flush()

    await enqueue_document_ocr_job(db, doc.id)

    await DbAuditService.log(
        db,
        action="DOCUMENT_UPLOADED",
        resource_type="document",
        resource_id=str(doc.id),
        user_id=current_user.id,
        ip_address=client_ip(request),
        after={"filename": safe_name, "mime": detected_mime, "size": len(file_bytes)},
    )
    return doc


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: UUID, current_user: CurrentUser, db: DbSession):
    doc = (await db.execute(select(Document).where(Document.id == document_id, Document.deleted_at.is_(None)))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)
    return doc


@router.get("/{document_id}/job-status")
async def get_document_job_status(document_id: UUID, current_user: CurrentUser, db: DbSession):
    """Return live PG job status, queue position, and estimated wait time."""
    doc = (await db.execute(select(Document).where(Document.id == document_id, Document.deleted_at.is_(None)))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    _check_doc_access(doc, current_user)

    job = (await db.execute(select(Job).where(Job.idempotency_key == f"ocr:{document_id}"))).scalar_one_or_none()
    if not job:
        return {"document_status": doc.status.value, "job_status": "UNKNOWN", "queue_position": 0, "estimated_wait_seconds": 0}

    queue_pos = 0
    if job.status in (JobStatus.QUEUED, JobStatus.RETRY):
        queue_pos = (
            await db.execute(
                select(func.count(Job.id)).where(
                    Job.status.in_([JobStatus.QUEUED, JobStatus.RETRY]),
                    Job.created_at <= job.created_at,
                )
            )
        ).scalar_one()

    return {
        "document_status": doc.status.value,
        "job_status": job.status.value,
        "attempts": job.attempts,
        "max_attempts": job.max_attempts,
        "queue_position": queue_pos,
        "estimated_wait_seconds": queue_pos * 5,
        "error_message": job.error_message,
        "retake_guidance": (doc.metadata_json or {}).get("retake_guidance"),
        "quality_score": doc.quality_score,
    }


@router.get("/{document_id}/fields", response_model=list[ExtractedFieldResponse])
async def get_document_fields(document_id: UUID, current_user: CurrentUser, db: DbSession):
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)

    fields = (await db.execute(select(ExtractedField).where(ExtractedField.document_id == document_id))).scalars().all()
    return list(fields)


@router.put("/{document_id}/fields/{field_id}", response_model=ExtractedFieldResponse)
async def correct_extracted_field(
    document_id: UUID,
    field_id: UUID,
    payload: FieldCorrectionRequest,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)

    field = (
        await db.execute(
            select(ExtractedField).where(ExtractedField.id == field_id, ExtractedField.document_id == document_id)
        )
    ).scalar_one_or_none()
    if not field:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field not found")

    before = {"field_value": field.field_value, "corrected_value": field.corrected_value}
    field.corrected_value = payload.corrected_value
    field.corrected_by = current_user.id
    field.corrected_at = datetime.now(timezone.utc)
    await db.flush()

    await DbAuditService.log(
        db,
        action="FIELD_CORRECTED",
        resource_type="extracted_field",
        resource_id=str(field.id),
        user_id=current_user.id,
        ip_address=client_ip(request),
        before=before,
        after={"corrected_value": payload.corrected_value, "reason": payload.reason},
    )
    return field


@router.get("/{document_id}/classification", response_model=ClassificationResponse | None)
async def get_classification(document_id: UUID, current_user: CurrentUser, db: DbSession):
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)

    cls = (
        await db.execute(
            select(ClassificationResult)
            .where(ClassificationResult.document_id == document_id)
            .order_by(ClassificationResult.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return cls


@router.put("/{document_id}/classification", response_model=ClassificationResponse)
async def override_classification(
    document_id: UUID,
    payload: ClassificationOverrideRequest,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    if current_user.role not in (UserRole.REVIEWER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Reviewer or Admin role required")

    cls = (
        await db.execute(
            select(ClassificationResult)
            .where(ClassificationResult.document_id == document_id)
            .order_by(ClassificationResult.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Classification not found")

    before = {"document_type": cls.document_type.value, "overridden_type": cls.overridden_type.value if cls.overridden_type else None}
    cls.overridden_type = payload.document_type
    cls.overridden_by = current_user.id
    await db.flush()

    await DbAuditService.log(
        db,
        action="CLASSIFICATION_OVERRIDDEN",
        resource_type="classification",
        resource_id=str(cls.id),
        user_id=current_user.id,
        ip_address=client_ip(request),
        before=before,
        after={"overridden_type": payload.document_type.value, "reason": payload.reason},
    )
    return cls


@router.get("/{document_id}/preview-url", response_model=PreviewUrlResponse)
async def get_preview_url(document_id: UUID, current_user: CurrentUser, db: DbSession, settings: SettingsDep):
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)

    storage = get_storage_service()
    url = storage.get_signed_url(doc.file_key, expiry_seconds=settings.s3_presigned_url_expiry)
    return PreviewUrlResponse(url=url, expires_in_seconds=settings.s3_presigned_url_expiry)


@router.post("/{document_id}/reprocess")
async def reprocess_document(document_id: UUID, current_user: CurrentUser, db: DbSession):
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)

    doc.status = DocumentStatus.QUEUED_OCR
    await db.flush()
    job = await enqueue_document_ocr_job(db, doc.id)
    return {"status": job.status.value, "document_id": str(doc.id)}


@router.post("/{document_id}/verify")
async def verify_document_against_source(
    document_id: UUID,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    provider_name: str = "mock_provider",
):
    """Run authorised-source verification or QR signature verification."""
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    _check_doc_access(doc, current_user)

    if provider_name == "qr_verifier":
        qr_payload = (doc.metadata_json or {}).get("qr_payload", "")
        result = await QRSignatureVerifier.verify_qr_data(qr_payload)
    else:
        fields = (await db.execute(select(ExtractedField).where(ExtractedField.document_id == document_id))).scalars().all()
        cls = (
            await db.execute(
                select(ClassificationResult)
                .where(ClassificationResult.document_id == document_id)
                .order_by(ClassificationResult.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        doc_type = (cls.overridden_type or cls.document_type).value if cls else "UNKNOWN"
        field_map = {f.field_name: (f.corrected_value or f.field_value) for f in fields}

        registry = create_verification_registry()
        provider = registry.get_provider(provider_name)
        if not provider:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown provider: {provider_name}")
        result = await provider.verify_document(doc_type, field_map, str(doc.id))

    await DbAuditService.log(
        db,
        action="DOCUMENT_SOURCE_VERIFICATION",
        resource_type="document",
        resource_id=str(doc.id),
        user_id=current_user.id,
        ip_address=client_ip(request),
        after=result.to_dict(),
    )

    return {
        **result.to_dict(),
        "disclaimer": (
            "SIMULATED – not a real verification."
            if result.is_simulated
            else "Authorised source / cryptographic QR verification result."
        ),
    }
