"""Authentication, Registration, Email Verification, Password Reset, Turnstile, and Demo Sandbox."""

from __future__ import annotations

import hashlib
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response, status
from jose import JWTError
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession, SettingsDep
from app.core.rate_limit import check_rate_limit, client_ip
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    verify_token_type,
)
from app.core.turnstile import verify_turnstile
from app.models.consent import Consent, ConsentType
from app.models.job import StaffInvitation
from app.models.user import User, UserRole
from app.schemas.review import ConsentRequest
from app.schemas.user import (
    AcceptInviteRequest,
    EmailVerifyRequest,
    ForgotPasswordRequest,
    OtpSendRequest,
    OtpVerifyRequest,
    RefreshRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.services.db_audit_service import DbAuditService
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/auth", tags=["Authentication"])

_OTP_STORE: dict[str, tuple[str, float]] = {}


def _validate_strong_password(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters long.")
    if not (re.search(r"[A-Z]", password) and re.search(r"[a-z]", password) and re.search(r"\d", password)):
        raise HTTPException(
            status_code=400,
            detail="Password must include uppercase, lowercase, and at least one number.",
        )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: UserCreate, request: Request, db: DbSession, settings: SettingsDep):
    """Self-signup for APPLICANT role only, with Turnstile, strong password, consent, and email verification."""
    ip = client_ip(request)
    check_rate_limit(f"register:{ip}", max_requests=10, window_seconds=300)
    await verify_turnstile(payload.turnstile_token, ip)
    _validate_strong_password(payload.password)

    if not payload.consent_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit consent under DPDP Act principles is required before registration.",
        )

    existing = await db.execute(select(User).where(User.email == payload.email.lower()))
    if existing.scalar_one_or_none():
        # Generic message avoids enumerating whether an email exists
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to complete registration with those details. Please sign in or reset your password.",
        )

    user = User(
        email=payload.email.lower(),
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        role=UserRole.APPLICANT,
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    await db.flush()

    db.add(Consent(
        user_id=user.id,
        consent_type=ConsentType.DATA_PROCESSING,
        granted_at=datetime.now(timezone.utc),
        ip_address=ip,
        consent_text_version="v1.0-dpdp-draft",
    ))

    # Send verification email via Brevo
    verify_token = create_access_token(
        user.id,
        extra_claims={"purpose": "email_verify", "email": user.email},
        expires_delta=timedelta(hours=24),
    )
    verify_link = f"{settings.frontend_url}/verify-email?token={verify_token}"
    await NotificationService.send_email(
        db=db,
        user_id=user.id,
        to_email=user.email,
        subject="Verify your ScholarFlow email",
        body=f"Welcome to ScholarFlow!\n\nVerify your email by opening:\n{verify_link}\n\nVerification token: {verify_token}",
    )

    await DbAuditService.log(
        db,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=ip,
        after={"role": user.role.value},
    )
    return user


@router.post("/verify-email")
async def verify_email(payload: EmailVerifyRequest, db: DbSession):
    """Verify user email from signed verification token."""
    try:
        claims = verify_token_type(payload.token, "access")
        if claims.get("purpose") != "email_verify":
            raise JWTError("Wrong token purpose")
        user_id = UUID_parse(claims["sub"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification token")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    user.is_verified = True
    await db.flush()
    return {"verified": True, "email": user.email}


def UUID_parse(val: str) -> uuid.UUID:
    return uuid.UUID(val)


@router.post("/login", response_model=TokenResponse)
async def login(payload: UserLogin, request: Request, response: Response, db: DbSession, settings: SettingsDep):
    """Authenticate with email + password; sets httpOnly cookies and returns tokens."""
    ip = client_ip(request)
    check_rate_limit(f"login:{ip}", max_requests=20, window_seconds=300)
    await verify_turnstile(payload.turnstile_token, ip)

    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()

    now_ts = time.time()
    if user and user.locked_until and user.locked_until > now_ts:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Account temporarily locked due to failed attempts")

    if not user or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                user.locked_until = now_ts + 900
            await db.flush()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = datetime.now(timezone.utc)
    await db.flush()

    access_token = create_access_token(
        user.id,
        extra_claims={"role": user.role.value, "must_change_password": user.must_change_password},
    )
    refresh_token = create_refresh_token(user.id)

    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        samesite="none" if settings.environment == "production" else "lax",
        secure=settings.environment == "production",
        max_age=settings.jwt_access_token_expire_minutes * 60,
    )

    await DbAuditService.log(
        db,
        action="USER_LOGIN",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=ip,
    )

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/demo-session", response_model=TokenResponse)
async def create_demo_sandbox_session(request: Request, db: DbSession):
    """Create an isolated, resettable synthetic sandbox applicant session ('Try Demo Mode')."""
    ip = client_ip(request)
    check_rate_limit(f"demo:{ip}", max_requests=10, window_seconds=300)

    sandbox_email = f"sandbox-{uuid.uuid4().hex[:10]}@sandbox.scholarflow.invalid"
    user = User(
        email=sandbox_email,
        password_hash=hash_password(secrets.token_urlsafe(24)),
        full_name="Sandbox Demo Applicant",
        role=UserRole.APPLICANT,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.flush()

    db.add(Consent(
        user_id=user.id,
        consent_type=ConsentType.DATA_PROCESSING,
        granted_at=datetime.now(timezone.utc),
        ip_address=ip,
        consent_text_version="v1.0-sandbox",
    ))
    await DbAuditService.log(
        db,
        action="SANDBOX_SESSION_CREATED",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=ip,
    )

    return TokenResponse(
        access_token=create_access_token(user.id, extra_claims={"role": "APPLICANT", "sandbox": True}),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/forgot-password")
async def forgot_password(payload: ForgotPasswordRequest, request: Request, db: DbSession, settings: SettingsDep):
    """Non-enumerating password reset request via Brevo email."""
    ip = client_ip(request)
    check_rate_limit(f"forgot:{ip}", max_requests=5, window_seconds=300)
    await verify_turnstile(payload.turnstile_token, ip)

    user = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if user and user.is_active:
        reset_tok = create_access_token(
            user.id,
            extra_claims={"purpose": "password_reset"},
            expires_delta=timedelta(minutes=30),
        )
        link = f"{settings.frontend_url}/reset-password?token={reset_tok}"
        await NotificationService.send_email(
            db=db,
            user_id=user.id,
            to_email=user.email,
            subject="ScholarFlow Password Reset",
            body=f"Reset your password (valid for 30 minutes):\n{link}\n\nToken: {reset_tok}",
        )
    return {"message": "If an account exists for that email, a password reset link has been sent."}


@router.post("/reset-password")
async def reset_password(payload: ResetPasswordRequest, request: Request, db: DbSession):
    ip = client_ip(request)
    await verify_turnstile(payload.turnstile_token, ip)
    _validate_strong_password(payload.new_password)

    try:
        claims = verify_token_type(payload.token, "access")
        if claims.get("purpose") != "password_reset":
            raise JWTError("Wrong purpose")
        user_id = uuid.UUID(claims["sub"])
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.failed_login_attempts = 0
    user.locked_until = None
    await db.flush()
    await DbAuditService.log(db, action="PASSWORD_RESET", resource_type="user", resource_id=str(user.id), user_id=user.id, ip_address=ip)
    return {"status": "password_reset_complete"}


@router.post("/accept-invitation", response_model=UserResponse)
async def accept_staff_invitation(payload: AcceptInviteRequest, request: Request, db: DbSession):
    """Onboard invitation-only staff (REVIEWER, ADMIN, AUDITOR)."""
    _validate_strong_password(payload.password)
    tok_hash = hashlib.sha256(payload.token.encode()).hexdigest()
    inv = (await db.execute(select(StaffInvitation).where(StaffInvitation.token_hash == tok_hash))).scalar_one_or_none()
    if not inv or inv.accepted_at is not None or inv.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Invalid or expired staff invitation")

    existing = (await db.execute(select(User).where(User.email == inv.email.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Account already exists for this email")

    user = User(
        email=inv.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        role=UserRole(inv.role),
        is_active=True,
        is_verified=True,
        must_change_password=False,
    )
    db.add(user)
    inv.accepted_at = datetime.now(timezone.utc)
    await db.flush()
    await DbAuditService.log(
        db,
        action="STAFF_INVITATION_ACCEPTED",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=client_ip(request),
        after={"role": user.role.value},
    )
    return user


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(payload: RefreshRequest, db: DbSession):
    try:
        claims = verify_token_type(payload.refresh_token, "refresh")
        user_id = uuid.UUID(claims["sub"])
    except (JWTError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return TokenResponse(
        access_token=create_access_token(user.id, extra_claims={"role": user.role.value}),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token")
    return {"message": "Logged out"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: CurrentUser):
    return current_user


@router.post("/change-password")
async def change_password(
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    current_password: str = "",
    new_password: str = "",
):
    if not verify_password(current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    _validate_strong_password(new_password)
    if len(new_password) < 12:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must be at least 12 characters")
    current_user.password_hash = hash_password(new_password)
    current_user.must_change_password = False
    await db.flush()
    await DbAuditService.log(
        db,
        action="PASSWORD_CHANGED",
        resource_type="user",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        ip_address=client_ip(request),
    )
    return {"status": "password_updated", "must_change_password": False}


@router.post("/otp/send")
async def send_otp(payload: OtpSendRequest, request: Request, db: DbSession):
    check_rate_limit(f"otp:{client_ip(request)}", max_requests=5, window_seconds=300)
    otp = f"{secrets.randbelow(1000000):06d}"
    _OTP_STORE[payload.email.lower()] = (otp, time.time() + 300)
    await NotificationService.send_email(
        db=db,
        user_id=None,
        to_email=payload.email,
        subject="ScholarFlow Verification OTP",
        body=f"Your ScholarFlow OTP is: {otp}. Valid for 5 minutes.",
    )
    return {"message": "OTP sent if account exists"}


@router.post("/otp/verify")
async def verify_otp(payload: OtpVerifyRequest, db: DbSession):
    record = _OTP_STORE.get(payload.email.lower())
    if not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP expired or not found")

    stored_otp, expires_at = record
    if time.time() > expires_at or not secrets.compare_digest(stored_otp, payload.otp):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OTP")

    _OTP_STORE.pop(payload.email.lower(), None)
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if user:
        user.is_verified = True
        await db.flush()
    return {"verified": True}


@router.post("/consent")
async def record_consent(payload: ConsentRequest, request: Request, current_user: CurrentUser, db: DbSession):
    consent = Consent(
        user_id=current_user.id,
        consent_type=ConsentType(payload.consent_type),
        granted_at=datetime.now(timezone.utc),
        ip_address=client_ip(request),
        consent_text_version=payload.consent_text_version,
    )
    db.add(consent)
    await DbAuditService.log(
        db,
        action="CONSENT_GRANTED",
        resource_type="consent",
        resource_id=str(current_user.id),
        user_id=current_user.id,
        after={"consent_type": payload.consent_type, "version": payload.consent_text_version},
    )
    return {"status": "recorded"}
