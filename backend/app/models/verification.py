"""Verification models: VerificationRequest, VerificationResult."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class VerificationRequestStatus(str, enum.Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"


class VerificationResultStatus(str, enum.Enum):
    SOURCE_VERIFIED = "SOURCE_VERIFIED"
    SOURCE_MISMATCH = "SOURCE_MISMATCH"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    NEEDS_HUMAN_REVIEW = "NEEDS_HUMAN_REVIEW"


class VerificationRequest(Base):
    __tablename__ = "verification_requests"
    __table_args__ = (
        Index("ix_vreq_document_id", "document_id"),
        Index("ix_vreq_status", "status"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_name: Mapped[str] = mapped_column(String(128), nullable=False)
    request_type: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[VerificationRequestStatus] = mapped_column(
        Enum(VerificationRequestStatus, name="verification_request_status", create_constraint=True),
        default=VerificationRequestStatus.PENDING,
        nullable=False,
    )
    request_payload_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    document: Mapped["Document"] = relationship(  # noqa: F821
        "Document",
        back_populates="verification_requests",
        lazy="selectin",
    )
    results: Mapped[list["VerificationResult"]] = relationship(
        "VerificationResult",
        back_populates="request",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<VerificationRequest {self.id} provider={self.provider_name}>"


class VerificationResult(Base):
    __tablename__ = "verification_results"
    __table_args__ = (
        Index("ix_vres_request_id", "request_id"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("verification_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[VerificationResultStatus] = mapped_column(
        Enum(VerificationResultStatus, name="verification_result_status", create_constraint=True),
        nullable=False,
    )
    matched_fields_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    mismatched_fields_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    provider_reference_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    request: Mapped["VerificationRequest"] = relationship(
        "VerificationRequest",
        back_populates="results",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<VerificationResult {self.id} status={self.status.value}>"
