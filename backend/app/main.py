"""
ScholarFlow FastAPI Application Entrypoint.
Runs in-container PostgreSQL SKIP LOCKED OCR worker, Sentry PII scrubbing,
security headers, CORS allow-list, and API v1 routes.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import get_settings

settings = get_settings()

structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    logger_factory=structlog.stdlib.LoggerFactory(),
)
logger = structlog.get_logger(__name__)


def _scrub_sentry_pii(event, hint):  # noqa: ARG001
    """Strip sensitive PII/tokens before sending errors to Sentry."""
    req = event.get("request")
    if isinstance(req, dict):
        headers = req.get("headers") or {}
        for k in list(headers.keys()):
            if k.lower() in ("authorization", "cookie", "x-api-key"):
                headers[k] = "[REDACTED]"
        if isinstance(req.get("data"), dict):
            for k in list(req["data"].keys()):
                if any(s in k.lower() for s in ("password", "aadhaar", "token", "secret")):
                    req["data"][k] = "[REDACTED]"
    return event


if settings.sentry_dsn:
    import sentry_sdk
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        environment=settings.environment,
        send_default_pii=False,
        before_send=_scrub_sentry_pii,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("scholarflow_startup", environment=settings.environment)
    worker_task: asyncio.Task | None = None
    try:
        from sqlalchemy import select, text
        from app.core.dependencies import _get_engine, _get_session_factory
        from app.core.security import hash_password
        from app.models import Base
        from app.models.scholarship import RuleSet, ScholarshipScheme
        from app.models.user import User, UserRole
        from app.services.rules_engine import SAMPLE_RULE_SET
        from app.services.storage_service import get_storage_service
        from app.tasks.pg_worker import run_pg_worker_loop

        if (settings.s3_access_key_id and settings.s3_secret_access_key) or (settings.supabase_url and settings.supabase_service_role_key):
            try:
                get_storage_service().ensure_bucket_exists()
            except Exception as s3_exc:
                logger.warning("scholarflow_s3_init_warning", error=str(s3_exc))

        engine = _get_engine(settings)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE"))

        demo_creds = [
            ("admin@scholarflow.in", os.getenv("DEMO_ADMIN_PASSWORD"), "System Admin", UserRole.ADMIN, True),
            ("reviewer@scholarflow.in", os.getenv("DEMO_REVIEWER_PASSWORD"), "Priya Reviewer", UserRole.REVIEWER, True),
            ("auditor@scholarflow.in", os.getenv("DEMO_AUDITOR_PASSWORD"), "Vikram Auditor", UserRole.AUDITOR, True),
            ("applicant1@scholarflow.in", os.getenv("DEMO_APPLICANT_PASSWORD"), "Kavita Verma", UserRole.APPLICANT, False),
        ]

        factory = _get_session_factory(settings)
        async with factory() as session:
            admin_user = None
            for email, raw_pw, full_name, role, force_change in demo_creds:
                if not raw_pw:
                    continue
                user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
                if not user:
                    user = User(
                        email=email,
                        password_hash=hash_password(raw_pw),
                        full_name=full_name,
                        role=role,
                        is_verified=True,
                        must_change_password=force_change,
                    )
                    session.add(user)
                    await session.flush()
                else:
                    user.password_hash = hash_password(raw_pw)
                    user.must_change_password = force_change
                if role == UserRole.ADMIN:
                    admin_user = user

            existing_scheme = (await session.execute(select(ScholarshipScheme).limit(1))).scalar_one_or_none()
            if not existing_scheme:
                scheme = ScholarshipScheme(
                    name="Post-Matric Scholarship for SC/ST (Sample)",
                    description="Sample scholarship scheme for demonstration.",
                    is_active=True,
                    required_documents=["MARKSHEET", "INCOME_CERTIFICATE", "AADHAAR"],
                    created_by=admin_user.id if admin_user else None,
                )
                session.add(scheme)
                await session.flush()
                session.add(RuleSet(scheme_id=scheme.id, version=1, rules_json=SAMPLE_RULE_SET, is_active=True, notes="Initial seeded rule set"))
            await session.commit()

        if os.getenv("RUN_IN_CONTAINER_WORKER", "true").lower() == "true":
            worker_task = asyncio.create_task(run_pg_worker_loop())
    except Exception as exc:
        logger.warning("scholarflow_startup_db_init_skipped", error=str(exc))

    yield

    if worker_task is not None:
        worker_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker_task
    logger.info("scholarflow_shutdown")


app = FastAPI(
    title="ScholarFlow API",
    description="OCR-Based Document Verification & Explainable Scholarship Eligibility Platform",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-CSRF-Token"],
)


@app.middleware("http")
async def security_headers_and_request_id(request: Request, call_next) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    response: Response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none';"
    if settings.environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=str(request.url), error=str(exc))
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. Please try again."})


app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "disclaimer": "OCR and consistency checks are NOT proof of authenticity.",
    }
