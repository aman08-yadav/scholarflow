"""Review, Audit, and Consent schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.review import ReviewDecision


class ReviewDecisionRequest(BaseModel):
    decision: ReviewDecision
    reason: str = Field(min_length=5, max_length=2000)
    requires_second_review: bool = False


class ReviewCommentRequest(BaseModel):
    comment_text: str = Field(min_length=1, max_length=2000)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID
    reviewer_id: UUID
    decision: ReviewDecision
    reason: str
    assigned_at: datetime | None = None
    decided_at: datetime | None = None
    is_final: bool
    requires_second_review: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    timestamp: datetime
    user_id: UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    before_json: dict[str, Any] | None = None
    after_json: dict[str, Any] | None = None
    prev_hash: str | None = None
    hash: str


class ConsentRequest(BaseModel):
    consent_type: str = Field(default="DATA_PROCESSING")
    consent_text_version: str = Field(default="v1.0-dpdp-2023")


class DataDeletionCreate(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)
