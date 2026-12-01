"""Pydantic schemas package."""

from app.schemas.application import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    ConsistencyCheckResponse,
)
from app.schemas.document import (
    ClassificationOverrideRequest,
    ClassificationResponse,
    DocumentResponse,
    ExtractedFieldResponse,
    FieldCorrectionRequest,
    PreviewUrlResponse,
)
from app.schemas.review import (
    AuditLogResponse,
    ConsentRequest,
    DataDeletionCreate,
    ReviewCommentRequest,
    ReviewDecisionRequest,
    ReviewResponse,
)
from app.schemas.scholarship import (
    EvaluationResponse,
    EvaluationRuleResultResponse,
    RuleSetCreate,
    RuleSetResponse,
    RuleTestRunRequest,
    ScholarshipSchemeCreate,
    ScholarshipSchemeResponse,
)
from app.schemas.user import (
    OtpSendRequest,
    OtpVerifyRequest,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
    UserRoleUpdate,
)

__all__ = [
    "UserCreate",
    "UserLogin",
    "UserResponse",
    "UserRoleUpdate",
    "TokenResponse",
    "RefreshRequest",
    "OtpSendRequest",
    "OtpVerifyRequest",
    "DocumentResponse",
    "ExtractedFieldResponse",
    "FieldCorrectionRequest",
    "ClassificationResponse",
    "ClassificationOverrideRequest",
    "PreviewUrlResponse",
    "ApplicationCreate",
    "ApplicationUpdate",
    "ApplicationResponse",
    "ConsistencyCheckResponse",
    "ScholarshipSchemeCreate",
    "ScholarshipSchemeResponse",
    "RuleSetCreate",
    "RuleSetResponse",
    "RuleTestRunRequest",
    "EvaluationResponse",
    "EvaluationRuleResultResponse",
    "ReviewDecisionRequest",
    "ReviewCommentRequest",
    "ReviewResponse",
    "AuditLogResponse",
    "ConsentRequest",
    "DataDeletionCreate",
]
