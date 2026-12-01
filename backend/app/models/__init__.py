"""Models package — imports all ORM models so Alembic autogenerate can discover them."""

from app.models.base import Base
from app.models.user import User, UserRole
from app.models.application import Application, ApplicationDocument, ApplicationStatus
from app.models.document import Document, DocumentPage, DocumentStatus
from app.models.ocr import (
    ClassificationResult,
    DocumentType,
    ExtractedField,
    ExtractionMethod,
    OcrProvider,
    OcrRun,
    OcrStatus,
)
from app.models.verification import (
    VerificationRequest,
    VerificationRequestStatus,
    VerificationResult,
    VerificationResultStatus,
)
from app.models.consistency import ConsistencyCheck, ConsistencyCheckStatus, ConsistencyCheckType
from app.models.scholarship import (
    Evaluation,
    EvaluationOutcome,
    EvaluationRuleResult,
    EvalRuleResult,
    RuleSet,
    ScholarshipScheme,
)
from app.models.review import Review, ReviewComment, ReviewDecision
from app.models.audit import AuditLog
from app.models.consent import Consent, ConsentType, DataDeletionRequest, DeletionRequestStatus
from app.models.job import FeedbackMessage, Job, JobStatus, StaffInvitation
from app.models.notification import Notification, NotificationStatus, NotificationType

__all__ = [
    "Base",
    "User",
    "UserRole",
    "Application",
    "ApplicationDocument",
    "ApplicationStatus",
    "Document",
    "DocumentPage",
    "DocumentStatus",
    "OcrRun",
    "OcrProvider",
    "OcrStatus",
    "ExtractedField",
    "ExtractionMethod",
    "ClassificationResult",
    "DocumentType",
    "VerificationRequest",
    "VerificationRequestStatus",
    "VerificationResult",
    "VerificationResultStatus",
    "ConsistencyCheck",
    "ConsistencyCheckType",
    "ConsistencyCheckStatus",
    "ScholarshipScheme",
    "RuleSet",
    "Evaluation",
    "EvaluationOutcome",
    "EvaluationRuleResult",
    "EvalRuleResult",
    "Review",
    "ReviewComment",
    "ReviewDecision",
    "AuditLog",
    "Consent",
    "ConsentType",
    "DataDeletionRequest",
    "DeletionRequestStatus",
    "Notification",
    "NotificationType",
    "NotificationStatus",
    "Job",
    "JobStatus",
    "StaffInvitation",
    "FeedbackMessage",
]
