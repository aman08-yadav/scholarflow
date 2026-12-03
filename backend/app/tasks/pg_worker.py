"""
PostgreSQL-backed Job Queue & In-Container OCR Worker.
Replaces Celery+Redis to run on Rs 0 free-tier Docker hosts (Hugging Face Spaces).
Features:
- SELECT ... FOR UPDATE SKIP LOCKED
- Exponential backoff retries (QUEUED -> PROCESSING -> DONE / RETRY / FAILED)
- Idempotency key deduplication
- Stuck-job recovery (locked > 180s)
- Page-by-page PDF processing & image/PDF bomb protection
- 30-day retention auto-cleanup
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import io
import json
import logging
import os
import socket
from datetime import datetime, timedelta, timezone
from uuid import UUID

import cv2
import numpy as np
from PIL import Image
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.models.document import Document, DocumentPage, DocumentStatus
from app.models.job import Job, JobStatus
from app.models.ocr import (
    ClassificationResult,
    DocumentType as OrmDocumentType,
    ExtractedField,
    ExtractionMethod,
    OcrProvider as OrmOcrProvider,
    OcrRun,
    OcrStatus,
)
from app.providers.ocr.provider import ImagePreprocessor, LocalOcrProvider
from app.services.classification_service import DocumentClassifier
from app.services.extraction_service import FieldExtractionService
from app.services.storage_service import get_storage_service

logger = logging.getLogger(__name__)

# Decompression bomb guard (~25 MP max)
Image.MAX_IMAGE_PIXELS = 25_000_000

_WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"
_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr-worker")
_STOP_EVENT = asyncio.Event()
_SYNC_ENGINE = None
_SYNC_SESSION_FACTORY = None


def _get_sync_session():
    global _SYNC_ENGINE, _SYNC_SESSION_FACTORY
    if _SYNC_SESSION_FACTORY is None:
        settings = get_settings()
        sync_url = (settings.database_url_sync or settings.database_url).replace("+asyncpg", "").replace("ssl=require", "sslmode=require")
        _SYNC_ENGINE = create_engine(sync_url, pool_pre_ping=True, pool_size=2, max_overflow=2, pool_recycle=300)
        _SYNC_SESSION_FACTORY = sessionmaker(bind=_SYNC_ENGINE, expire_on_commit=False)
    return _SYNC_SESSION_FACTORY()


async def enqueue_document_ocr_job(db, document_id: UUID) -> Job:
    """Idempotently enqueue an OCR job into PostgreSQL `jobs` table."""
    idem_key = f"ocr:{document_id}"
    existing = (await db.execute(select(Job).where(Job.idempotency_key == idem_key))).scalar_one_or_none()
    if existing:
        if existing.status in (JobStatus.FAILED, JobStatus.DONE):
            existing.status = JobStatus.QUEUED
            existing.attempts = 0
            existing.run_after = datetime.now(timezone.utc)
            existing.error_message = None
            await db.flush()
        return existing

    job = Job(
        job_type="DOCUMENT_OCR",
        payload_json={"document_id": str(document_id)},
        status=JobStatus.QUEUED,
        attempts=0,
        max_attempts=3,
        run_after=datetime.now(timezone.utc),
        idempotency_key=idem_key,
    )
    db.add(job)
    await db.flush()
    return job


def _extract_qr_payload(image: np.ndarray) -> str | None:
    """Detect and decode QR code across direct views and localized square QR contours."""
    try:
        detector = cv2.QRCodeDetector()
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        for cand in (image, gray, otsu):
            data, _, _ = detector.detectAndDecode(cand)
            if data and data.strip():
                return data.strip()
            ok, decoded_info, _, _ = detector.detectAndDecodeMulti(cand)
            if ok and decoded_info:
                for item in decoded_info:
                    if item and item.strip():
                        return item.strip()

        # Localize dark square QR regions on full-page documents
        _, inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
        closed = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        h_img, w_img = gray.shape[:2]
        for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            x, y, w, h = cv2.boundingRect(cnt)
            if w < 60 or h < 60 or not (0.7 <= w / float(h) <= 1.35):
                continue
            pad = max(12, int(max(w, h) * 0.08))
            roi = gray[max(0, y - pad):min(h_img, y + h + pad), max(0, x - pad):min(w_img, x + w + pad)]
            for scale in (1.0, 1.5, 2.0):
                rc = roi if scale == 1.0 else cv2.resize(roi, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                _, rc_bin = cv2.threshold(rc, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
                for variant in (rc, rc_bin):
                    data, _, _ = detector.detectAndDecode(variant)
                    if data and data.strip():
                        return data.strip()
        return None
    except Exception:
        return None


def _run_ocr_sync(document_id_str: str) -> dict:
    """Execute OCR, classification, extraction, and QR detection synchronously inside worker thread."""
    settings = get_settings()
    storage = get_storage_service()
    db = _get_sync_session()

    try:
        doc_id = UUID(document_id_str)
        doc = db.execute(select(Document).where(Document.id == doc_id)).scalar_one_or_none()
        if not doc:
            return {"status": "error", "reason": "Document not found"}

        file_bytes = storage.download_file(doc.file_key)

        ocr_run = OcrRun(
            document_id=doc.id,
            provider=OrmOcrProvider.LOCAL,
            status=OcrStatus.PROCESSING,
            started_at=datetime.now(timezone.utc),
            retry_count=0,
        )
        db.add(ocr_run)
        doc.status = DocumentStatus.PROCESSING
        db.commit()

        # Lazy-loaded Tesseract-only provider for predictable low RAM on free tier
        provider = LocalOcrProvider()
        # Disable heavy PaddleOCR model download if FREE_TIER_TESSERACT_ONLY is set (default True on HF/free)
        provider._get_paddle_ocr = lambda lang="en": None  # type: ignore[method-assign]

        is_pdf = doc.mime_type == "application/pdf"
        languages = ["en", "hi", "pa"]
        qr_detected: str | None = None

        pages_out = []
        if is_pdf:
            from pdf2image import convert_from_bytes, pdfinfo_from_bytes
            info = pdfinfo_from_bytes(file_bytes)
            total_pages = int(info.get("Pages", 1))
            if total_pages > settings.max_pdf_pages:
                raise ValueError(f"PDF has {total_pages} pages, exceeding free-tier limit of {settings.max_pdf_pages} pages.")

            loop = asyncio.new_event_loop()
            try:
                for page_idx in range(1, total_pages + 1):
                    # Render one page at a time at 150 DPI to stay fast & light on 0.1 CPU / 512MB RAM
                    imgs = convert_from_bytes(file_bytes, dpi=150, first_page=page_idx, last_page=page_idx)
                    if not imgs:
                        continue
                    buf = io.BytesIO()
                    imgs[0].save(buf, format="PNG")
                    if page_idx == 1 and not qr_detected:
                        page_np = cv2.cvtColor(np.array(imgs[0]), cv2.COLOR_RGB2BGR)
                        qr_detected = _extract_qr_payload(page_np)
                        if qr_detected:
                            doc.metadata_json = {**(doc.metadata_json or {}), "qr_payload": qr_detected}
                    res = loop.run_until_complete(provider.extract_text(buf.getvalue(), languages))
                    if res.pages:
                        p = res.pages[0]
                        p.page_number = page_idx - 1
                        pages_out.append(p)
            finally:
                loop.close()
        else:
            nparr = np.frombuffer(file_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError("Unable to decode uploaded image.")
            if img.shape[0] * img.shape[1] > 25_000_000:
                raise ValueError("Image resolution exceeds 25MP safety limit.")

            quality = ImagePreprocessor.compute_quality_score(img)
            doc.quality_score = quality["overall_quality"]
            guidance = (
                "Image quality acceptable."
                if quality["is_acceptable"]
                else "Low quality detected (blur, low resolution, or low contrast). Please retake photo in bright light."
            )
            qr_detected = _extract_qr_payload(img)
            doc.metadata_json = {
                **(doc.metadata_json or {}),
                "quality_details": quality,
                "retake_guidance": guidance,
                "qr_payload": qr_detected,
            }

            loop = asyncio.new_event_loop()
            try:
                res = loop.run_until_complete(provider.extract_text(file_bytes, languages))
            finally:
                loop.close()
            pages_out = res.pages

        if not pages_out:
            raise RuntimeError("OCR produced no output pages.")

        doc.page_count = len(pages_out)
        full_text = "\n\n".join(p.full_text for p in pages_out)

        for p in pages_out:
            existing_page = db.execute(
                select(DocumentPage).where(DocumentPage.document_id == doc.id, DocumentPage.page_number == p.page_number)
            ).scalar_one_or_none()
            if not existing_page:
                db.add(DocumentPage(
                    document_id=doc.id,
                    page_number=p.page_number,
                    image_key=doc.file_key,
                    width=p.width,
                    height=p.height,
                ))

        raw_key = f"ocr-raw/{doc.id}/{ocr_run.id}.json"
        raw_payload = json.dumps({
            "provider": "tesseract_local",
            "full_text": full_text,
            "pages": [
                {
                    "page": p.page_number,
                    "confidence": p.confidence,
                    "text": p.full_text,
                    "lines": [{"text": ln.text, "confidence": ln.confidence, "bbox": ln.bbox.to_dict()} for ln in p.lines],
                }
                for p in pages_out
            ],
        }).encode("utf-8")
        storage.upload_file(raw_payload, raw_key, content_type="application/json")

        ocr_run.status = OcrStatus.DONE
        ocr_run.completed_at = datetime.now(timezone.utc)
        ocr_run.raw_result_key = raw_key
        doc.status = DocumentStatus.EXTRACTED
        db.commit()

        classifier = DocumentClassifier()
        cls_out = classifier.classify(full_text, page_count=len(pages_out))
        db.add(ClassificationResult(
            document_id=doc.id,
            ocr_run_id=ocr_run.id,
            document_type=OrmDocumentType(cls_out.primary.document_type.value),
            confidence=cls_out.primary.confidence,
            method=cls_out.primary.method,
        ))

        extractor = FieldExtractionService()
        for p in pages_out:
            ext_out = extractor.extract(p.full_text, cls_out.primary.document_type, page_number=p.page_number)
            for f in ext_out.fields:
                # Attach matching line bounding box when available
                matched_bbox = f.bbox
                if not matched_bbox and f.value:
                    val_low = f.value.lower()
                    for ln in p.lines:
                        if val_low in ln.text.lower() or f.field_name.replace("_", " ") in ln.text.lower():
                            matched_bbox = ln.bbox.to_dict()
                            break
                db.add(ExtractedField(
                    document_id=doc.id,
                    ocr_run_id=ocr_run.id,
                    field_name=f.field_name,
                    field_value=f.value,
                    confidence=f.confidence,
                    bbox_json=matched_bbox,
                    extraction_method=ExtractionMethod.REGEX,
                    source_page=f.source_page,
                ))

        doc.status = DocumentStatus.CLASSIFIED
        db.commit()
        return {"status": "done", "document_id": str(doc.id), "type": cls_out.primary.document_type.value}

    except Exception as exc:
        db.rollback()
        try:
            doc = db.execute(select(Document).where(Document.id == UUID(document_id_str))).scalar_one_or_none()
            if doc:
                doc.metadata_json = {**(doc.metadata_json or {}), "last_ocr_error": str(exc)}
                db.commit()
        except Exception:
            pass
        raise
    finally:
        db.close()


def _claim_next_job_sync() -> tuple[str, str, int, int] | None:
    """Recover stuck jobs (>180s) and claim one QUEUED/RETRY job using SKIP LOCKED."""
    db = _get_sync_session()
    try:
        now = datetime.now(timezone.utc)
        stale_cutoff = now - timedelta(seconds=180)
        # Reclaim stuck PROCESSING jobs
        db.execute(
            text(
                """
                UPDATE jobs
                SET status = CASE WHEN attempts >= max_attempts THEN 'FAILED'::job_status ELSE 'RETRY'::job_status END,
                    error_message = 'Reclaimed after worker timeout',
                    locked_at = NULL,
                    locked_by = NULL
                WHERE status = 'PROCESSING'::job_status AND locked_at < :cutoff
                """
            ),
            {"cutoff": stale_cutoff},
        )
        db.commit()

        row = db.execute(
            text(
                """
                SELECT id, job_type, payload_json, attempts, max_attempts
                FROM jobs
                WHERE status IN ('QUEUED'::job_status, 'RETRY'::job_status)
                  AND run_after <= :now
                ORDER BY created_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            ),
            {"now": now},
        ).fetchone()

        if not row:
            db.rollback()
            return None

        job_id, job_type, payload, attempts, max_attempts = row
        db.execute(
            text(
                """
                UPDATE jobs
                SET status = 'PROCESSING'::job_status,
                    attempts = :next_attempts,
                    locked_at = :now,
                    locked_by = :worker,
                    started_at = COALESCE(started_at, :now)
                WHERE id = :jid
                """
            ),
            {"jid": job_id, "next_attempts": attempts + 1, "now": now, "worker": _WORKER_ID},
        )
        db.commit()
        doc_id = payload.get("document_id", "") if isinstance(payload, dict) else ""
        return str(job_id), str(doc_id), attempts + 1, max_attempts
    except Exception as exc:
        db.rollback()
        logger.debug("Worker poll error: %s", exc)
        return None
    finally:
        db.close()


def _finish_job_sync(job_id_str: str, success: bool, attempts: int, max_attempts: int, error: str | None = None) -> None:
    db = _get_sync_session()
    try:
        now = datetime.now(timezone.utc)
        if success:
            db.execute(
                text(
                    "UPDATE jobs SET status = 'DONE'::job_status, completed_at = :now, locked_at = NULL, error_message = NULL WHERE id = :jid"
                ),
                {"jid": UUID(job_id_str), "now": now},
            )
        else:
            if attempts >= max_attempts:
                status_val = "FAILED"
                run_after = now
            else:
                status_val = "RETRY"
                backoff = min(5 * (2 ** attempts), 300)
                run_after = now + timedelta(seconds=backoff)
            db.execute(
                text(
                    """
                    UPDATE jobs
                    SET status = CAST(:st AS job_status),
                        run_after = :run_after,
                        locked_at = NULL,
                        error_message = :err
                    WHERE id = :jid
                    """
                ),
                {"jid": UUID(job_id_str), "st": status_val, "run_after": run_after, "err": (error or "")[:1000]},
            )
            if status_val == "FAILED":
                db.execute(
                    text(
                        """
                        UPDATE documents
                        SET status = 'FAILED'::document_status
                        WHERE id = (
                            SELECT (payload_json->>'document_id')::uuid FROM jobs WHERE id = :jid
                        )
                        """
                    ),
                    {"jid": UUID(job_id_str)},
                )
        db.commit()
    finally:
        db.close()


def cleanup_expired_documents_sync() -> int:
    """Auto-delete documents older than RETENTION_DAYS from S3 and soft/hard delete from DB."""
    settings = get_settings()
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.retention_days)
    storage = get_storage_service()
    db = _get_sync_session()
    removed = 0
    try:
        expired = db.execute(
            select(Document).where(Document.created_at < cutoff, Document.deleted_at.is_(None)).limit(50)
        ).scalars().all()
        for doc in expired:
            try:
                storage.delete_file(doc.file_key)
            except Exception:
                pass
            doc.deleted_at = datetime.now(timezone.utc)
            removed += 1
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Retention cleanup error: %s", exc)
    finally:
        db.close()
    return removed


async def run_pg_worker_loop() -> None:
    """In-container async worker loop polling PostgreSQL SKIP LOCKED queue."""
    settings = get_settings()
    logger.info("Starting in-container PostgreSQL OCR worker (%s)", _WORKER_ID)
    loop = asyncio.get_running_loop()
    last_cleanup = datetime.now(timezone.utc)

    while not _STOP_EVENT.is_set():
        try:
            claimed = await loop.run_in_executor(_EXECUTOR, _claim_next_job_sync)
            if claimed:
                job_id, doc_id, attempts, max_attempts = claimed
                try:
                    await asyncio.wait_for(
                        loop.run_in_executor(_EXECUTOR, _run_ocr_sync, doc_id),
                        timeout=float(settings.ocr_job_timeout_seconds),
                    )
                    await loop.run_in_executor(_EXECUTOR, _finish_job_sync, job_id, True, attempts, max_attempts, None)
                except asyncio.TimeoutError:
                    err = f"OCR job timed out after {settings.ocr_job_timeout_seconds}s"
                    await loop.run_in_executor(_EXECUTOR, _finish_job_sync, job_id, False, attempts, max_attempts, err)
                except Exception as exc:
                    await loop.run_in_executor(_EXECUTOR, _finish_job_sync, job_id, False, attempts, max_attempts, str(exc))
                continue

            if (datetime.now(timezone.utc) - last_cleanup).total_seconds() > 3600:
                await loop.run_in_executor(_EXECUTOR, cleanup_expired_documents_sync)
                last_cleanup = datetime.now(timezone.utc)

            await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("PG worker loop exception: %s", exc)
            await asyncio.sleep(3.0)
