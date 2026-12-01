"""Document, OCR, Classification, and Verification schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.document import DocumentStatus
from app.models.ocr import DocumentType, ExtractionMethod


class ExtractedFieldResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    field_name: str
    field_value: str | None
    confidence: float
    bbox_json: dict[str, Any] | None = None
    extraction_method: ExtractionMethod
    corrected_value: str | None = None
    corrected_by: UUID | None = None
    corrected_at: datetime | None = None
    source_page: int


class FieldCorrectionRequest(BaseModel):
    corrected_value: str = Field(min_length=1, max_length=2048)
    reason: str | None = Field(default=None, max_length=512)


class ClassificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_type: DocumentType
    confidence: float
    method: str
    overridden_type: DocumentType | None = None
    overridden_by: UUID | None = None


class ClassificationOverrideRequest(BaseModel):
    document_type: DocumentType
    reason: str = Field(min_length=3, max_length=512)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID | None = None
    original_filename: str
    mime_type: str
    file_size: int
    file_hash_sha256: str
    status: DocumentStatus
    page_count: int = 0
    quality_score: float | None = None
    metadata_json: dict[str, Any] | None = None
    created_at: datetime
    disclaimer: str = (
        "OCR and consistency checks are NOT proof of authenticity. "
        "Only a match against an authorised source yields SOURCE_VERIFIED."
    )


class PreviewUrlResponse(BaseModel):
    url: str
    expires_in_seconds: int
