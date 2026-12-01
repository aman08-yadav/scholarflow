"""Scholarship Scheme, RuleSet, and Evaluation schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ScholarshipSchemeCreate(BaseModel):
    name: str = Field(min_length=3, max_length=256)
    description: str | None = None
    required_documents: list[str] = Field(default_factory=lambda: ["MARKSHEET", "INCOME_CERTIFICATE", "AADHAAR"])
    is_active: bool = True


class ScholarshipSchemeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    is_active: bool
    required_documents: list[str] | dict[str, Any]
    created_at: datetime


class RuleSetCreate(BaseModel):
    rules_json: dict[str, Any]
    notes: str | None = None


class RuleSetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    scheme_id: UUID
    version: int
    rules_json: dict[str, Any]
    is_active: bool
    activated_at: datetime | None = None
    notes: str | None = None
    created_at: datetime


class RuleTestRunRequest(BaseModel):
    applicant_data: dict[str, Any]
    documents: list[dict[str, Any]] = Field(default_factory=list)


class EvaluationRuleResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rule_name: str
    rule_description: str | None
    threshold: str | None
    applicant_value: str | None
    source_document_id: UUID | None
    field_confidence: float | None
    verification_status: str | None
    result: str
    reason: str | None


class EvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID
    rule_set_id: UUID
    outcome: str
    summary_text: str | None
    evaluated_at: datetime
    rule_results: list[EvaluationRuleResultResponse] = Field(default_factory=list)
    disclaimer: str = (
        "Automated recommendation only. A human reviewer makes the final decision. "
        "OCR and consistency checks are NOT proof of authenticity."
    )
