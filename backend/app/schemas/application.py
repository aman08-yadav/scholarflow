"""Application and Consistency Check schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.application import ApplicationStatus


class ApplicationCreate(BaseModel):
    scholarship_scheme_id: UUID
    notes: str | None = Field(default=None, max_length=2000)


class ApplicationUpdate(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    applicant_id: UUID
    scholarship_scheme_id: UUID
    status: ApplicationStatus
    submitted_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ConsistencyCheckResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    check_type: str
    status: str
    field_a_name: str
    field_a_value: str | None
    field_b_name: str
    field_b_value: str | None
    similarity_score: float | None
    reason: str
    disclaimer: str = "Consistency checks do NOT prove authenticity."
