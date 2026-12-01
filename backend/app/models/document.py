"""Document and DocumentPage models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class DocumentStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    SCANNING = "SCANNING"
    SCAN_CLEAN = "SCAN_CLEAN"
    SCAN_FAILED = "SCAN_FAILED"
    QUEUED_OCR = "QUEUED_OCR"
    PROCESSING = "PROCESSING"
    EXTRACTED = "EXTRACTED"
    CLASSIFIED = "CLASSIFIED"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_uploaded_by", "uploaded_by"),
        Index("ix_documents_application_id", "application_id"),
        Index("ix_documents_status", "status"),
        Index("ix_documents_file_hash", "file_hash_sha256"),
    )

    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("applications.id", ondelete="SET NULL"),
        nullable=True,
    )
    file_key: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(256), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    encryption_key_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status", create_constraint=True),
        default=DocumentStatus.UPLOADED,
        nullable=False,
    )
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    uploader: Mapped["User"] = relationship(  # noqa: F821
        "User",
        back_populates="documents",
        lazy="selectin",
    )
    application: Mapped["Application"] = relationship(  # noqa: F821
        "Application",
        back_populates="documents",
        lazy="selectin",
    )
    pages: Mapped[list["DocumentPage"]] = relationship(
        "DocumentPage",
        back_populates="document",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    ocr_runs: Mapped[list["OcrRun"]] = relationship(  # noqa: F821
        "OcrRun",
        back_populates="document",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    extracted_fields: Mapped[list["ExtractedField"]] = relationship(  # noqa: F821
        "ExtractedField",
        back_populates="document",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    classification_results: Mapped[list["ClassificationResult"]] = relationship(  # noqa: F821
        "ClassificationResult",
        back_populates="document",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    verification_requests: Mapped[list["VerificationRequest"]] = relationship(  # noqa: F821
        "VerificationRequest",
        back_populates="document",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    application_documents: Mapped[list["ApplicationDocument"]] = relationship(  # noqa: F821
        "ApplicationDocument",
        back_populates="document",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Document {self.id} filename={self.original_filename}>"


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        Index("ix_docpages_document_id", "document_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    image_key: Mapped[str] = mapped_column(String(512), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)

    # ── Relationships ──────────────────────────────────────────────────
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="pages",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<DocumentPage doc={self.document_id} page={self.page_number}>"
