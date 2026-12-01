"""OCR-related models: OcrRun, ExtractedField, ClassificationResult."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


# ── Enums ──────────────────────────────────────────────────────────────


class OcrProvider(str, enum.Enum):
    LOCAL = "local"
    GOOGLE = "google"
    AWS = "aws"
    AZURE = "azure"


class OcrStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    DONE = "DONE"
    FAILED = "FAILED"
    RETRY = "RETRY"


class ExtractionMethod(str, enum.Enum):
    OCR = "ocr"
    REGEX = "regex"
    LLM = "llm"
    MANUAL = "manual"


class DocumentType(str, enum.Enum):
    MARKSHEET = "MARKSHEET"
    AADHAAR = "AADHAAR"
    PAN = "PAN"
    VOTER_ID = "VOTER_ID"
    PASSPORT = "PASSPORT"
    DRIVING_LICENCE = "DRIVING_LICENCE"
    INCOME_CERTIFICATE = "INCOME_CERTIFICATE"
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"


# ── Models ─────────────────────────────────────────────────────────────


class OcrRun(Base):
    __tablename__ = "ocr_runs"
    __table_args__ = (
        Index("ix_ocr_runs_document_id", "document_id"),
        Index("ix_ocr_runs_status", "status"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[OcrProvider] = mapped_column(
        Enum(OcrProvider, name="ocr_provider", create_constraint=True),
        nullable=False,
    )
    status: Mapped[OcrStatus] = mapped_column(
        Enum(OcrStatus, name="ocr_status", create_constraint=True),
        default=OcrStatus.QUEUED,
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    raw_result_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    document: Mapped["Document"] = relationship(  # noqa: F821
        "Document",
        back_populates="ocr_runs",
        lazy="selectin",
    )
    extracted_fields: Mapped[list["ExtractedField"]] = relationship(
        "ExtractedField",
        back_populates="ocr_run",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    classification_results: Mapped[list["ClassificationResult"]] = relationship(
        "ClassificationResult",
        back_populates="ocr_run",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<OcrRun {self.id} provider={self.provider.value} status={self.status.value}>"


class ExtractedField(Base):
    __tablename__ = "extracted_fields"
    __table_args__ = (
        Index("ix_extracted_fields_document_id", "document_id"),
        Index("ix_extracted_fields_ocr_run_id", "ocr_run_id"),
        Index("ix_extracted_fields_field_name", "field_name"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    ocr_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ocr_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(String(128), nullable=False)
    field_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    extraction_method: Mapped[ExtractionMethod] = mapped_column(
        Enum(ExtractionMethod, name="extraction_method", create_constraint=True),
        default=ExtractionMethod.OCR,
        nullable=False,
    )
    corrected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    corrected_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    document: Mapped["Document"] = relationship(  # noqa: F821
        "Document",
        back_populates="extracted_fields",
        lazy="selectin",
    )
    ocr_run: Mapped["OcrRun"] = relationship(
        "OcrRun",
        back_populates="extracted_fields",
        lazy="selectin",
    )
    corrector: Mapped["User | None"] = relationship(  # noqa: F821
        "User",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<ExtractedField {self.field_name}={self.field_value}>"


class ClassificationResult(Base):
    __tablename__ = "classification_results"
    __table_args__ = (
        Index("ix_classification_document_id", "document_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    ocr_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("ocr_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType, name="document_type", create_constraint=True),
        default=DocumentType.UNKNOWN,
        nullable=False,
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    overridden_type: Mapped[DocumentType | None] = mapped_column(
        Enum(DocumentType, name="document_type", create_constraint=False, create_type=False),
        nullable=True,
    )
    overridden_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ──────────────────────────────────────────────────
    document: Mapped["Document"] = relationship(  # noqa: F821
        "Document",
        back_populates="classification_results",
        lazy="selectin",
    )
    ocr_run: Mapped["OcrRun"] = relationship(
        "OcrRun",
        back_populates="classification_results",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<ClassificationResult {self.document_type.value} conf={self.confidence}>"
