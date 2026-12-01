"""User and auth schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=256)
    phone: str | None = Field(default=None, max_length=20)
    consent_accepted: bool = Field(default=False, description="DPDP Act 2023 explicit consent")
    turnstile_token: str | None = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    turnstile_token: str | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr
    turnstile_token: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)
    turnstile_token: str | None = None


class EmailVerifyRequest(BaseModel):
    token: str = Field(min_length=16)


class StaffInviteCreate(BaseModel):
    email: EmailStr
    role: UserRole


class AcceptInviteRequest(BaseModel):
    token: str = Field(min_length=16)
    full_name: str = Field(min_length=2, max_length=256)
    password: str = Field(min_length=12, max_length=128)


class OtpSendRequest(BaseModel):
    email: EmailStr


class OtpVerifyRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=6, max_length=6)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    phone: str | None = None
    full_name: str
    role: UserRole
    is_active: bool
    is_verified: bool
    must_change_password: bool = False
    last_login: datetime | None = None
    created_at: datetime


class UserRoleUpdate(BaseModel):
    role: UserRole
    is_active: bool | None = None
