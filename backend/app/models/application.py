"""Application and ApplicationDocument models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ApplicationStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    APPEAL = "APPEAL"
    WITHDRAWN = "WITHDRAWN"


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_applications_applicant_id", "applicant_id"),
        Index("ix_applications_status", "status"),
        Index("ix_applications_scheme_id", "scholarship_scheme_id"),
    )

    applicant_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    scholarship_scheme_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scholarship_schemes.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus, name="application_status", create_constraint=True),
        default=ApplicationStatus.DRAFT,
        nullable=False,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    applicant: Mapped["User"] = relationship(  # noqa: F821
        "User",
        back_populates="applications",
        lazy="selectin",
    )
    scholarship_scheme: Mapped["ScholarshipScheme"] = relationship(  # noqa: F821
        "ScholarshipScheme",
        back_populates="applications",
        lazy="selectin",
    )
    application_documents: Mapped[list["ApplicationDocument"]] = relationship(
        "ApplicationDocument",
        back_populates="application",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    reviews: Mapped[list["Review"]] = relationship(  # noqa: F821
        "Review",
        back_populates="application",
        lazy="selectin",
    )
    consistency_checks: Mapped[list["ConsistencyCheck"]] = relationship(  # noqa: F821
        "ConsistencyCheck",
        back_populates="application",
        lazy="selectin",
    )
    evaluations: Mapped[list["Evaluation"]] = relationship(  # noqa: F821
        "Evaluation",
        back_populates="application",
        lazy="selectin",
    )
    documents: Mapped[list["Document"]] = relationship(  # noqa: F821
        "Document",
        back_populates="application",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Application {self.id} status={self.status.value}>"


class ApplicationDocument(Base):
    __tablename__ = "application_documents"
    __table_args__ = (
        Index("ix_appdocs_application_id", "application_id"),
        Index("ix_appdocs_document_id", "document_id"),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_type_required: Mapped[str] = mapped_column(String(100), nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # ── Relationships ──────────────────────────────────────────────────
    application: Mapped["Application"] = relationship(
        "Application",
        back_populates="application_documents",
        lazy="selectin",
    )
    document: Mapped["Document"] = relationship(  # noqa: F821
        "Document",
        back_populates="application_documents",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<ApplicationDocument app={self.application_id} doc={self.document_id}>"
