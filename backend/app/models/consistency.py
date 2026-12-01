"""Consistency check model."""

from __future__ import annotations

import enum
import uuid

from sqlalchemy import Enum, Float, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ConsistencyCheckType(str, enum.Enum):
    NAME_MATCH = "NAME_MATCH"
    DOB_MATCH = "DOB_MATCH"
    GUARDIAN_MATCH = "GUARDIAN_MATCH"
    ADDRESS_MATCH = "ADDRESS_MATCH"
    DATE_SANITY = "DATE_SANITY"
    ARITHMETIC = "ARITHMETIC"
    FORMAT = "FORMAT"
    CROSS_DOC = "CROSS_DOC"


class ConsistencyCheckStatus(str, enum.Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"


class ConsistencyCheck(Base):
    __tablename__ = "consistency_checks"
    __table_args__ = (
        Index("ix_cc_application_id", "application_id"),
        Index("ix_cc_check_type", "check_type"),
        Index("ix_cc_status", "status"),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    check_type: Mapped[ConsistencyCheckType] = mapped_column(
        Enum(ConsistencyCheckType, name="consistency_check_type", create_constraint=True),
        nullable=False,
    )
    status: Mapped[ConsistencyCheckStatus] = mapped_column(
        Enum(ConsistencyCheckStatus, name="consistency_check_status", create_constraint=True),
        nullable=False,
    )
    field_a_doc_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    field_a_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    field_a_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    field_b_doc_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    field_b_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    field_b_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    similarity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    application: Mapped["Application"] = relationship(  # noqa: F821
        "Application",
        back_populates="consistency_checks",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<ConsistencyCheck {self.check_type.value} status={self.status.value}>"
