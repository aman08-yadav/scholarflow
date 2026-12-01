"""Reviewer Workspace routes — Queue, Decisions (with four-eyes option), Comments."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.models.application import Application, ApplicationStatus
from app.models.review import Review, ReviewComment, ReviewDecision
from app.models.user import UserRole
from app.schemas.application import ApplicationResponse
from app.schemas.review import ReviewCommentRequest, ReviewDecisionRequest, ReviewResponse
from app.services.db_audit_service import DbAuditService

router = APIRouter(prefix="/reviews", tags=["Reviews"])


def _require_reviewer(user) -> None:
    if user.role not in (UserRole.REVIEWER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Reviewer or Admin role required")


@router.get("/queue", response_model=list[ApplicationResponse])
async def get_review_queue(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: ApplicationStatus | None = None,
    limit: int = 50,
    offset: int = 0,
):
    _require_reviewer(current_user)
    stmt = select(Application).where(Application.deleted_at.is_(None))
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    else:
        stmt = stmt.where(
            Application.status.in_([
                ApplicationStatus.SUBMITTED,
                ApplicationStatus.UNDER_REVIEW,
                ApplicationStatus.APPEAL,
            ])
        )
    stmt = stmt.order_by(Application.submitted_at.asc().nullslast()).limit(limit).offset(offset)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post("/{application_id}/decide", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def decide_application(
    application_id: UUID,
    payload: ReviewDecisionRequest,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
):
    """Record a human reviewer's decision (mandatory reason, optional four-eyes check)."""
    _require_reviewer(current_user)
    app = (await db.execute(select(Application).where(Application.id == application_id))).scalar_one_or_none()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    # Four-eyes check: if an existing non-final review exists, a DIFFERENT reviewer must finalize
    existing_reviews = (
        await db.execute(select(Review).where(Review.application_id == application_id).order_by(Review.created_at.desc()))
    ).scalars().all()
    if existing_reviews and existing_reviews[0].requires_second_review and not existing_reviews[0].is_final:
        if existing_reviews[0].reviewer_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Four-eyes policy: a second independent reviewer must confirm this decision.",
            )

    is_final = not payload.requires_second_review
    review = Review(
        application_id=application_id,
        reviewer_id=current_user.id,
        decision=payload.decision,
        reason=payload.reason,
        decided_at=datetime.now(timezone.utc),
        is_final=is_final,
        requires_second_review=payload.requires_second_review,
    )
    db.add(review)

    before_status = app.status.value
    if is_final:
        if payload.decision == ReviewDecision.APPROVED:
            app.status = ApplicationStatus.APPROVED
        elif payload.decision == ReviewDecision.REJECTED:
            app.status = ApplicationStatus.REJECTED
        elif payload.decision == ReviewDecision.REQUEST_MORE_INFO:
            app.status = ApplicationStatus.DRAFT
        else:
            app.status = ApplicationStatus.UNDER_REVIEW
    else:
        app.status = ApplicationStatus.UNDER_REVIEW

    await db.flush()
    await DbAuditService.log(
        db,
        action="REVIEW_DECIDED",
        resource_type="application",
        resource_id=str(application_id),
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        before={"status": before_status},
        after={"decision": payload.decision.value, "new_status": app.status.value, "reason": payload.reason},
    )

    # Notify applicant via in-app notification + email
    from app.models.user import User
    from app.services.notification_service import NotificationService

    applicant = (await db.execute(select(User).where(User.id == app.applicant_id))).scalar_one_or_none()
    if applicant:
        subj = f"ScholarFlow Application Update: {app.status.value}"
        msg = f"Your scholarship application ({str(app.id)[:8]}) status is now {app.status.value}.\nReviewer note: {payload.reason}"
        await NotificationService.send_in_app(db, applicant.id, subj, msg)
        if "@" in applicant.email and not applicant.email.endswith(".invalid"):
            await NotificationService.send_email(db, applicant.id, applicant.email, subj, msg)

    return review


@router.post("/{application_id}/comment")
async def add_comment(
    application_id: UUID,
    payload: ReviewCommentRequest,
    current_user: CurrentUser,
    db: DbSession,
):
    _require_reviewer(current_user)
    review = (
        await db.execute(select(Review).where(Review.application_id == application_id).order_by(Review.created_at.desc()).limit(1))
    ).scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No review record yet for this application")

    comment = ReviewComment(review_id=review.id, user_id=current_user.id, comment_text=payload.comment_text)
    db.add(comment)
    await db.flush()
    return {"id": str(comment.id), "comment_text": comment.comment_text}


@router.get("/{application_id}/history", response_model=list[ReviewResponse])
async def review_history(application_id: UUID, current_user: CurrentUser, db: DbSession):
    _require_reviewer(current_user)
    reviews = (
        await db.execute(select(Review).where(Review.application_id == application_id).order_by(Review.created_at.desc()))
    ).scalars().all()
    return list(reviews)
