"""Application CRUD, Submission, Consistency Checks, and Evaluation routes."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import delete, select

from app.core.dependencies import CurrentUser, DbSession
from app.models.application import Application, ApplicationStatus
from app.models.consistency import ConsistencyCheck, ConsistencyCheckStatus, ConsistencyCheckType
from app.models.document import Document
from app.models.ocr import ClassificationResult, ExtractedField
from app.models.scholarship import (
    Evaluation,
    EvaluationOutcome as OrmEvaluationOutcome,
    EvaluationRuleResult,
    EvalRuleResult as OrmEvalRuleResult,
    RuleSet,
    ScholarshipScheme,
)
from app.models.user import User, UserRole
from app.schemas.application import ApplicationCreate, ApplicationResponse, ConsistencyCheckResponse
from app.schemas.document import DocumentResponse
from app.schemas.scholarship import EvaluationResponse
from app.services.consistency_service import ConsistencyCheckService, DateValidator
from app.services.db_audit_service import DbAuditService
from app.services.pdf_report_service import PdfReportService
from app.services.rules_engine import ScholarshipRulesEngine

router = APIRouter(prefix="/applications", tags=["Applications"])


def _check_app_access(app: Application, user) -> None:
    if user.role == UserRole.APPLICANT and app.applicant_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
async def create_application(payload: ApplicationCreate, request: Request, current_user: CurrentUser, db: DbSession):
    scheme = (await db.execute(select(ScholarshipScheme).where(ScholarshipScheme.id == payload.scholarship_scheme_id))).scalar_one_or_none()
    if not scheme or not scheme.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active scholarship scheme not found")

    app = Application(
        applicant_id=current_user.id,
        scholarship_scheme_id=payload.scholarship_scheme_id,
        status=ApplicationStatus.DRAFT,
        notes=payload.notes,
    )
    db.add(app)
    await db.flush()

    await DbAuditService.log(
        db,
        action="APPLICATION_CREATED",
        resource_type="application",
        resource_id=str(app.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"scheme_id": str(payload.scholarship_scheme_id)},
    )
    return app


@router.get("", response_model=list[ApplicationResponse])
async def list_applications(current_user: CurrentUser, db: DbSession, limit: int = 50, offset: int = 0):
    stmt = select(Application).where(Application.deleted_at.is_(None))
    if current_user.role == UserRole.APPLICANT:
        stmt = stmt.where(Application.applicant_id == current_user.id)
    stmt = stmt.order_by(Application.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.get("/{application_id}", response_model=ApplicationResponse)
async def get_application(application_id: UUID, current_user: CurrentUser, db: DbSession):
    app = (await db.execute(select(Application).where(Application.id == application_id, Application.deleted_at.is_(None)))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)
    return app


@router.get("/{application_id}/documents", response_model=list[DocumentResponse])
async def get_application_documents(application_id: UUID, current_user: CurrentUser, db: DbSession):
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)

    docs = (await db.execute(select(Document).where(Document.application_id == application_id, Document.deleted_at.is_(None)))).scalars().all()
    return list(docs)


@router.post("/{application_id}/submit", response_model=ApplicationResponse)
async def submit_application(application_id: UUID, request: Request, current_user: CurrentUser, db: DbSession):
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)

    if app.status not in (ApplicationStatus.DRAFT, ApplicationStatus.APPEAL):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot submit application in status {app.status.value}")

    app.status = ApplicationStatus.SUBMITTED
    app.submitted_at = datetime.now(timezone.utc)
    await db.flush()

    await DbAuditService.log(
        db,
        action="APPLICATION_SUBMITTED",
        resource_type="application",
        resource_id=str(app.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )
    return app


@router.post("/{application_id}/run-checks", response_model=list[ConsistencyCheckResponse])
async def run_consistency_checks(application_id: UUID, current_user: CurrentUser, db: DbSession):
    """Run cross-document consistency checks for an application."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)

    docs = (await db.execute(select(Document).where(Document.application_id == application_id, Document.deleted_at.is_(None)))).scalars().all()
    doc_payloads = []
    for doc in docs:
        cls = (
            await db.execute(
                select(ClassificationResult)
                .where(ClassificationResult.document_id == doc.id)
                .order_by(ClassificationResult.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        fields = (await db.execute(select(ExtractedField).where(ExtractedField.document_id == doc.id))).scalars().all()
        doc_type = (cls.overridden_type or cls.document_type).value if cls else "UNKNOWN"
        field_map = {f.field_name: (f.corrected_value or f.field_value) for f in fields}
        doc_payloads.append({"id": str(doc.id), "type": doc_type, "fields": field_map})

    service = ConsistencyCheckService()
    results = service.run_all_checks(doc_payloads)

    await db.execute(delete(ConsistencyCheck).where(ConsistencyCheck.application_id == app.id))
    saved: list[ConsistencyCheck] = []
    for r in results:
        row = ConsistencyCheck(
            application_id=app.id,
            check_type=ConsistencyCheckType(r.check_type.value),
            status=ConsistencyCheckStatus(r.status.value),
            field_a_doc_id=UUID(r.field_a_doc) if r.field_a_doc else None,
            field_a_name=r.field_a_name,
            field_a_value=r.field_a_value,
            field_b_doc_id=UUID(r.field_b_doc) if r.field_b_doc else None,
            field_b_name=r.field_b_name,
            field_b_value=r.field_b_value,
            similarity_score=r.similarity_score,
            reason=r.reason,
        )
        db.add(row)
        saved.append(row)
    await db.flush()
    return saved


@router.post("/{application_id}/evaluate", response_model=EvaluationResponse)
async def evaluate_application(application_id: UUID, request: Request, current_user: CurrentUser, db: DbSession):
    """Evaluate application against active scholarship rule set with full explainability."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)

    rule_set = (
        await db.execute(
            select(RuleSet)
            .where(RuleSet.scheme_id == app.scholarship_scheme_id, RuleSet.is_active.is_(True))
            .order_by(RuleSet.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not rule_set:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active rule set for this scholarship scheme")

    docs = (await db.execute(select(Document).where(Document.application_id == application_id, Document.deleted_at.is_(None)))).scalars().all()
    doc_payloads = []
    extracted_fields_map = {}

    for doc in docs:
        cls = (
            await db.execute(
                select(ClassificationResult)
                .where(ClassificationResult.document_id == doc.id)
                .order_by(ClassificationResult.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        fields = (await db.execute(select(ExtractedField).where(ExtractedField.document_id == doc.id))).scalars().all()
        doc_type = (cls.overridden_type or cls.document_type).value if cls else "UNKNOWN"
        field_dict = {f.field_name: (f.corrected_value or f.field_value) for f in fields}
        doc_payloads.append({"id": str(doc.id), "type": doc_type, "fields": field_dict})

        for f in fields:
            extracted_fields_map[f.field_name] = {
                "value": f.corrected_value or f.field_value,
                "source_document": str(doc.id),
                "confidence": f.confidence,
                "verification_status": doc.status.value,
            }

    if "age" not in extracted_fields_map and "date_of_birth" in extracted_fields_map:
        dob_entry = extracted_fields_map["date_of_birth"]
        parsed_dob = DateValidator.parse_date(str(dob_entry["value"] or ""))
        if parsed_dob:
            today = datetime.now(timezone.utc).date()
            computed_age = today.year - parsed_dob.year - ((today.month, today.day) < (parsed_dob.month, parsed_dob.day))
            if 0 < computed_age < 120:
                extracted_fields_map["age"] = {
                    "value": str(computed_age),
                    "source_document": dob_entry["source_document"],
                    "confidence": dob_entry["confidence"],
                    "verification_status": dob_entry["verification_status"],
                }

    engine = ScholarshipRulesEngine()
    eval_result = engine.evaluate(rule_set.rules_json, {"extracted_fields": extracted_fields_map}, doc_payloads)

    evaluation = Evaluation(
        application_id=app.id,
        rule_set_id=rule_set.id,
        outcome=OrmEvaluationOutcome(eval_result.outcome.value),
        summary_text=eval_result.summary,
        evaluated_at=datetime.now(timezone.utc),
    )
    db.add(evaluation)
    await db.flush()

    rule_rows: list[EvaluationRuleResult] = []
    for rr in eval_result.rule_results:
        row = EvaluationRuleResult(
            evaluation_id=evaluation.id,
            rule_name=rr.rule_name,
            rule_description=rr.rule_description,
            threshold=rr.threshold,
            applicant_value=rr.applicant_value,
            source_document_id=UUID(rr.source_document) if rr.source_document else None,
            field_confidence=rr.field_confidence,
            verification_status=rr.verification_status,
            result=OrmEvalRuleResult(rr.result.value),
            reason=rr.reason,
        )
        db.add(row)
        rule_rows.append(row)
    await db.flush()

    await DbAuditService.log(
        db,
        action="APPLICATION_EVALUATED",
        resource_type="evaluation",
        resource_id=str(evaluation.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        after={"outcome": eval_result.outcome.value, "rule_set_version": rule_set.version},
    )
    return {
        "id": evaluation.id,
        "application_id": evaluation.application_id,
        "rule_set_id": evaluation.rule_set_id,
        "outcome": evaluation.outcome.value,
        "summary_text": evaluation.summary_text,
        "evaluated_at": evaluation.evaluated_at,
        "rule_results": [
            {
                "rule_name": r.rule_name,
                "rule_description": r.rule_description,
                "threshold": r.threshold,
                "applicant_value": r.applicant_value,
                "source_document_id": r.source_document_id,
                "field_confidence": r.field_confidence,
                "verification_status": r.verification_status,
                "result": r.result.value,
                "reason": r.reason,
            }
            for r in rule_rows
        ],
    }


@router.get("/{application_id}/checks", response_model=list[ConsistencyCheckResponse])
async def get_consistency_checks(application_id: UUID, current_user: CurrentUser, db: DbSession):
    """Fetch previously saved consistency checks for an application."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)
    checks = (
        await db.execute(select(ConsistencyCheck).where(ConsistencyCheck.application_id == application_id))
    ).scalars().all()
    return list(checks)


@router.get("/{application_id}/evaluation")
async def get_latest_evaluation(application_id: UUID, current_user: CurrentUser, db: DbSession):
    """Fetch latest saved explainable evaluation for an application."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)
    evaluation = (
        await db.execute(
            select(Evaluation).where(Evaluation.application_id == application_id).order_by(Evaluation.evaluated_at.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if not evaluation:
        return None
    rule_rows = (
        await db.execute(select(EvaluationRuleResult).where(EvaluationRuleResult.evaluation_id == evaluation.id))
    ).scalars().all()
    return {
        "id": evaluation.id,
        "application_id": evaluation.application_id,
        "rule_set_id": evaluation.rule_set_id,
        "outcome": evaluation.outcome.value,
        "summary_text": evaluation.summary_text,
        "evaluated_at": evaluation.evaluated_at,
        "rule_results": [
            {
                "rule_name": r.rule_name,
                "rule_description": r.rule_description,
                "threshold": r.threshold,
                "applicant_value": r.applicant_value,
                "source_document_id": r.source_document_id,
                "field_confidence": r.field_confidence,
                "verification_status": r.verification_status,
                "result": r.result.value,
                "reason": r.reason,
            }
            for r in rule_rows
        ],
    }


@router.get("/{application_id}/evaluation/report")
async def download_evaluation_report(application_id: UUID, current_user: CurrentUser, db: DbSession):
    """Download explainable eligibility evaluation PDF report."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)

    evaluation = (
        await db.execute(
            select(Evaluation).where(Evaluation.application_id == application_id).order_by(Evaluation.evaluated_at.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No evaluation found for this application")

    scheme = (await db.execute(select(ScholarshipScheme).where(ScholarshipScheme.id == app.scholarship_scheme_id))).scalar_one_or_none()
    applicant = (await db.execute(select(User).where(User.id == app.applicant_id))).scalar_one_or_none()
    rule_results = (
        await db.execute(select(EvaluationRuleResult).where(EvaluationRuleResult.evaluation_id == evaluation.id))
    ).scalars().all()
    report_bytes = await asyncio.to_thread(PdfReportService.generate_pdf, {
        "application_id": str(app.id),
        "applicant_name": applicant.full_name if applicant else current_user.full_name,
        "scheme_name": scheme.name if scheme else "Scholarship Scheme",
        "outcome": evaluation.outcome.value,
        "summary": evaluation.summary_text or "",
        "rule_results": [
            {
                "rule_name": r.rule_name,
                "rule_description": r.rule_description,
                "threshold": r.threshold,
                "applicant_value": r.applicant_value,
                "source_document": str(r.source_document_id) if r.source_document_id else None,
                "field_confidence": r.field_confidence,
                "verification_status": r.verification_status,
                "result": r.result.value,
                "reason": r.reason,
            }
            for r in rule_results
        ],
    })

    is_pdf = report_bytes[:4] == b"%PDF"
    media_type = "application/pdf" if is_pdf else "text/html"
    ext = "pdf" if is_pdf else "html"
    return Response(
        content=report_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="eligibility-report-{app.id}.{ext}"'},
    )


@router.post("/{application_id}/appeal", response_model=ApplicationResponse)
async def appeal_application(
    application_id: UUID,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    reason: str = "Applicant requested re-review",
):
    """Allow applicant to appeal or request re-review on a decided application."""
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    _check_app_access(app, current_user)

    before_status = app.status.value
    app.status = ApplicationStatus.APPEAL
    app.notes = f"{app.notes or ''}\n[Appeal]: {reason}".strip()
    await db.flush()

    await DbAuditService.log(
        db,
        action="APPLICATION_APPEALED",
        resource_type="application",
        resource_id=str(app.id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        before={"status": before_status},
        after={"status": app.status.value, "reason": reason},
    )
    return app
