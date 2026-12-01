"""Scholarship, RuleSet, Evaluation, EvaluationRuleResult models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSON, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class EvaluationOutcome(str, enum.Enum):
    LIKELY_ELIGIBLE = "LIKELY_ELIGIBLE"
    LIKELY_INELIGIBLE = "LIKELY_INELIGIBLE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class EvalRuleResult(str, enum.Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class ScholarshipScheme(Base):
    __tablename__ = "scholarship_schemes"
    __table_args__ = (
        Index("ix_schemes_is_active", "is_active"),
    )

    name: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    required_documents: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ──────────────────────────────────────────────────
    rule_sets: Mapped[list["RuleSet"]] = relationship(
        "RuleSet",
        back_populates="scheme",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    applications: Mapped[list["Application"]] = relationship(  # noqa: F821
        "Application",
        back_populates="scholarship_scheme",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<ScholarshipScheme {self.name}>"


class RuleSet(Base):
    __tablename__ = "rule_sets"
    __table_args__ = (
        Index("ix_rulesets_scheme_id", "scheme_id"),
    )

    scheme_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("scholarship_schemes.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(default=1, nullable=False)
    rules_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    scheme: Mapped["ScholarshipScheme"] = relationship(
        "ScholarshipScheme",
        back_populates="rule_sets",
        lazy="selectin",
    )
    evaluations: Mapped[list["Evaluation"]] = relationship(
        "Evaluation",
        back_populates="rule_set",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<RuleSet scheme={self.scheme_id} v{self.version}>"


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        Index("ix_evaluations_application_id", "application_id"),
        Index("ix_evaluations_rule_set_id", "rule_set_id"),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rule_sets.id", ondelete="CASCADE"),
        nullable=False,
    )
    outcome: Mapped[EvaluationOutcome] = mapped_column(
        Enum(EvaluationOutcome, name="evaluation_outcome", create_constraint=True),
        nullable=False,
    )
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    application: Mapped["Application"] = relationship(  # noqa: F821
        "Application",
        back_populates="evaluations",
        lazy="selectin",
    )
    rule_set: Mapped["RuleSet"] = relationship(
        "RuleSet",
        back_populates="evaluations",
        lazy="selectin",
    )
    rule_results: Mapped[list["EvaluationRuleResult"]] = relationship(
        "EvaluationRuleResult",
        back_populates="evaluation",
        lazy="selectin",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Evaluation {self.id} outcome={self.outcome.value}>"


class EvaluationRuleResult(Base):
    __tablename__ = "evaluation_rule_results"
    __table_args__ = (
        Index("ix_err_evaluation_id", "evaluation_id"),
    )

    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_name: Mapped[str] = mapped_column(String(256), nullable=False)
    rule_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    threshold: Mapped[str | None] = mapped_column(String(256), nullable=True)
    applicant_value: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    field_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    verification_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[EvalRuleResult] = mapped_column(
        Enum(EvalRuleResult, name="eval_rule_result", create_constraint=True),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Relationships ──────────────────────────────────────────────────
    evaluation: Mapped["Evaluation"] = relationship(
        "Evaluation",
        back_populates="rule_results",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<EvaluationRuleResult {self.rule_name} result={self.result.value}>"
