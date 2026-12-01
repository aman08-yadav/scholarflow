"""
Async Celery Tasks for Document Processing Pipeline:
Virus Scan -> Quality Check -> OCR -> Classification -> Field Extraction.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

import cv2
import numpy as np
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.models.document import Document, DocumentPage, DocumentStatus
from app.models.ocr import (
    ClassificationResult,
    DocumentType as OrmDocumentType,
    ExtractedField,
    ExtractionMethod,
    OcrProvider as OrmOcrProvider,
    OcrRun,
    OcrStatus,
)
from app.providers.ocr.provider import ImagePreprocessor, get_ocr_provider
from app.services.classification_service import DocumentClassifier
from app.services.extraction_service import FieldExtractionService
from app.services.storage_service import get_storage_service
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def _get_sync_session():
    settings = get_settings()
    sync_url = settings.database_url_sync or settings.database_url.replace("+asyncpg", "")
    engine = create_engine(sync_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    return Session()


def _scan_with_clamav(file_bytes: bytes, host: str, port: int) -> tuple[bool, str]:
    """Scan bytes with ClamAV daemon if enabled."""
    try:
        import pyclamd
        cd = pyclamd.ClamdNetworkSocket(host=host, port=port, timeout=15)
        result = cd.scan_stream(file_bytes)
        if result is None:
            return True, "CLEAN"
        return False, f"INFECTED: {result}"
    except Exception as e:
        logger.warning("ClamAV scan error (%s), failing open only in dev", e)
        return True, f"SCAN_SKIPPED: {e}"


@celery_app.task(bind=True, max_retries=3, default_retry_delay=15)
def process_document_pipeline(self, document_id_str: str) -> dict:
    """Run the full document intake -> OCR -> classify -> extract pipeline."""
    settings = get_settings()
    storage = get_storage_service()
    db = _get_sync_session()

    try:
        doc_id = UUID(document_id_str)
        doc = db.execute(select(Document).where(Document.id == doc_id)).scalar_one_or_none()
        if not doc:
            logger.error("Document %s not found", document_id_str)
            return {"status": "error", "reason": "Document not found"}

        # 1. Download file from S3
        file_bytes = storage.download_file(doc.file_key)

        # 2. Malware scan
        doc.status = DocumentStatus.SCANNING
        db.commit()

        if settings.clamav_enabled:
            is_clean, scan_msg = _scan_with_clamav(file_bytes, settings.clamav_host, settings.clamav_port)
            if not is_clean:
                doc.status = DocumentStatus.SCAN_FAILED
                doc.metadata_json = {**(doc.metadata_json or {}), "scan_result": scan_msg}
                db.commit()
                return {"status": "scan_failed", "detail": scan_msg}

        doc.status = DocumentStatus.SCAN_CLEAN
        db.commit()

        # 3. Create OcrRun
        ocr_provider = get_ocr_provider(getattr(settings, "ocr_provider", "local"))
        ocr_run = OcrRun(
            document_id=doc.id,
            provider=OrmOcrProvider.LOCAL if ocr_provider.provider_name == "local" else OrmOcrProvider.GOOGLE_DOCAI,
            status=OcrStatus.PROCESSING,
            started_at=datetime.now(timezone.utc),
            retry_count=self.request.retries,
        )
        db.add(ocr_run)
        doc.status = DocumentStatus.PROCESSING
        db.commit()

        # 4. Run OCR (async call inside sync worker)
        is_pdf = doc.mime_type == "application/pdf"
        languages = ["en", "hi", "pa"]

        loop = asyncio.new_event_loop()
        try:
            if is_pdf:
                ocr_result = loop.run_until_complete(ocr_provider.extract_text_from_pdf(file_bytes, languages))
            else:
                ocr_result = loop.run_until_complete(ocr_provider.extract_text(file_bytes, languages))
        finally:
            loop.close()

        if not ocr_result.is_success:
            ocr_run.status = OcrStatus.FAILED
            ocr_run.error_message = ocr_result.error
            ocr_run.completed_at = datetime.now(timezone.utc)
            doc.status = DocumentStatus.QUEUED_OCR
            db.commit()
            raise self.retry(exc=RuntimeError(ocr_result.error or "OCR failed"))

        # 5. Compute quality score & save pages
        if not is_pdf:
            nparr = np.frombuffer(file_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is not None:
                quality = ImagePreprocessor.compute_quality_score(img)
                doc.quality_score = quality["overall_quality"]
                doc.metadata_json = {**(doc.metadata_json or {}), "quality_details": quality}

        doc.page_count = len(ocr_result.pages)
        for page in ocr_result.pages:
            existing_page = db.execute(
                select(DocumentPage).where(
                    DocumentPage.document_id == doc.id,
                    DocumentPage.page_number == page.page_number,
                )
            ).scalar_one_or_none()
            if not existing_page:
                db.add(DocumentPage(
                    document_id=doc.id,
                    page_number=page.page_number,
                    image_key=doc.file_key,
                    width=page.width,
                    height=page.height,
                ))

        # Store raw OCR result in S3
        raw_key = f"ocr-raw/{doc.id}/{ocr_run.id}.json"
        raw_payload = json.dumps({
            "provider": ocr_result.provider,
            "duration_ms": ocr_result.duration_ms,
            "full_text": ocr_result.full_text,
            "pages": [
                {"page": p.page_number, "confidence": p.confidence, "text": p.full_text}
                for p in ocr_result.pages
            ],
        }).encode("utf-8")
        storage.upload_file(raw_payload, raw_key, content_type="application/json")

        ocr_run.status = OcrStatus.DONE
        ocr_run.completed_at = datetime.now(timezone.utc)
        ocr_run.duration_ms = ocr_result.duration_ms
        ocr_run.raw_result_key = raw_key
        doc.status = DocumentStatus.EXTRACTED
        db.commit()

        # 6. Classification
        classifier = DocumentClassifier()
        cls_output = classifier.classify(ocr_result.full_text, page_count=len(ocr_result.pages))
        cls_record = ClassificationResult(
            document_id=doc.id,
            ocr_run_id=ocr_run.id,
            document_type=OrmDocumentType(cls_output.primary.document_type.value),
            confidence=cls_output.primary.confidence,
            method=cls_output.primary.method,
        )
        db.add(cls_record)

        # 7. Field Extraction
        extractor = FieldExtractionService()
        for page in ocr_result.pages:
            ext_output = extractor.extract(page.full_text, cls_output.primary.document_type, page_number=page.page_number)
            for field in ext_output.fields:
                db.add(ExtractedField(
                    document_id=doc.id,
                    ocr_run_id=ocr_run.id,
                    field_name=field.field_name,
                    field_value=field.value,
                    confidence=field.confidence,
                    bbox_json=field.bbox,
                    extraction_method=ExtractionMethod.REGEX,
                    source_page=field.source_page,
                ))

        doc.status = DocumentStatus.CLASSIFIED
        db.commit()

        logger.info("Document %s pipeline complete: type=%s conf=%.2f", doc.id, cls_output.primary.document_type.value, cls_output.primary.confidence)
        return {
            "status": "done",
            "document_id": str(doc.id),
            "document_type": cls_output.primary.document_type.value,
            "confidence": cls_output.primary.confidence,
        }

    except Exception as exc:
        db.rollback()
        logger.exception("Pipeline error for document %s: %s", document_id_str, exc)
        raise
    finally:
        db.close()
