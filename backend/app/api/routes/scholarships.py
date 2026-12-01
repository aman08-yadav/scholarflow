"""Scholarship Scheme & Versioned RuleSet routes."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.models.scholarship import RuleSet, ScholarshipScheme
from app.models.user import UserRole
from app.schemas.scholarship import (
    RuleSetCreate,
    RuleSetResponse,
    RuleTestRunRequest,
    ScholarshipSchemeCreate,
    ScholarshipSchemeResponse,
)
from app.services.db_audit_service import DbAuditService
from app.services.rules_engine import ScholarshipRulesEngine

router = APIRouter(prefix="/scholarships", tags=["Scholarships"])


def _require_admin(user) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")


@router.get("", response_model=list[ScholarshipSchemeResponse])
async def list_schemes(db: DbSession):
    schemes = (await db.execute(select(ScholarshipScheme).where(ScholarshipScheme.deleted_at.is_(None)))).scalars().all()
    return list(schemes)


@router.post("", response_model=ScholarshipSchemeResponse, status_code=status.HTTP_201_CREATED)
async def create_scheme(payload: ScholarshipSchemeCreate, request: Request, current_user: CurrentUser, db: DbSession):
    _require_admin(current_user)
    scheme = ScholarshipScheme(
        name=payload.name,
        description=payload.description,
        required_documents=payload.required_documents,
        is_active=payload.is_active,
        created_by=current_user.id,
    )
    db.add(scheme)
    await db.flush()

    await DbAuditService.log(
        db,
        action="SCHEME_CREATED",
        resource_type="scholarship_scheme",
        resource_id=str(scheme.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"name": scheme.name},
    )
    return scheme


@router.get("/{scheme_id}/rule-sets", response_model=list[RuleSetResponse])
async def list_rule_sets(scheme_id: UUID, db: DbSession):
    rule_sets = (
        await db.execute(select(RuleSet).where(RuleSet.scheme_id == scheme_id).order_by(RuleSet.version.desc()))
    ).scalars().all()
    return list(rule_sets)


@router.post("/{scheme_id}/rule-sets", response_model=RuleSetResponse, status_code=status.HTTP_201_CREATED)
async def create_rule_set(
    scheme_id: UUID,
    payload: RuleSetCreate,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    _require_admin(current_user)
    scheme = (await db.execute(select(ScholarshipScheme).where(ScholarshipScheme.id == scheme_id))).scalar_one_or_none()
    if not scheme:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scheme not found")

    latest = (
        await db.execute(select(RuleSet).where(RuleSet.scheme_id == scheme_id).order_by(RuleSet.version.desc()).limit(1))
    ).scalar_one_or_none()
    next_version = (latest.version + 1) if latest else 1

    rs = RuleSet(
        scheme_id=scheme_id,
        version=next_version,
        rules_json={**payload.rules_json, "version": next_version},
        is_active=False,
        notes=payload.notes,
    )
    db.add(rs)
    await db.flush()

    await DbAuditService.log(
        db,
        action="RULESET_CREATED",
        resource_type="rule_set",
        resource_id=str(rs.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"scheme_id": str(scheme_id), "version": next_version},
    )
    return rs


@router.put("/{scheme_id}/rule-sets/{version}/activate", response_model=RuleSetResponse)
async def activate_rule_set(
    scheme_id: UUID,
    version: int,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    _require_admin(current_user)
    all_sets = (await db.execute(select(RuleSet).where(RuleSet.scheme_id == scheme_id))).scalars().all()
    target = None
    for rs in all_sets:
        if rs.version == version:
            rs.is_active = True
            rs.activated_at = datetime.now(timezone.utc)
            rs.activated_by = current_user.id
            target = rs
        else:
            rs.is_active = False

    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="RuleSet version not found")

    await db.flush()
    await DbAuditService.log(
        db,
        action="RULESET_ACTIVATED",
        resource_type="rule_set",
        resource_id=str(target.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"scheme_id": str(scheme_id), "version": version},
    )
    return target


@router.post("/{scheme_id}/rule-sets/{version}/test-run")
async def test_run_rule_set(
    scheme_id: UUID,
    version: int,
    payload: RuleTestRunRequest,
    current_user: CurrentUser,
    db: DbSession,
):
    """Dry-run a rule set against sample applicant data without persisting."""
    _require_admin(current_user)
    rs = (
        await db.execute(select(RuleSet).where(RuleSet.scheme_id == scheme_id, RuleSet.version == version))
    ).scalar_one_or_none()
    if not rs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="RuleSet version not found")

    engine = ScholarshipRulesEngine()
    result = engine.evaluate(rs.rules_json, payload.applicant_data, payload.documents)
    return result.to_dict()
