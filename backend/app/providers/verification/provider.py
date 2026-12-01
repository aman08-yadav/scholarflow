"""
Verification Provider Interface and Implementations.
Adapter pattern for authorised-source verification.

IMPORTANT: OCR and consistency checks are NOT proof of authenticity.
Only a match against an authorised source yields SOURCE_VERIFIED status.
"""

from __future__ import annotations

import abc
import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class VerificationStatus(str, Enum):
    SOURCE_VERIFIED = "SOURCE_VERIFIED"
    SOURCE_MISMATCH = "SOURCE_MISMATCH"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    NEEDS_HUMAN_REVIEW = "NEEDS_HUMAN_REVIEW"
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"


@dataclass
class VerificationField:
    field_name: str
    submitted_value: str
    source_value: str | None = None
    matches: bool | None = None
    notes: str = ""


@dataclass
class VerificationResponse:
    status: VerificationStatus
    provider_name: str
    provider_reference_id: str | None = None
    matched_fields: list[VerificationField] = field(default_factory=list)
    mismatched_fields: list[VerificationField] = field(default_factory=list)
    is_simulated: bool = False
    verified_at: datetime = field(default_factory=datetime.utcnow)
    error_message: str | None = None
    raw_response_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "provider_name": self.provider_name,
            "provider_reference_id": self.provider_reference_id,
            "matched_fields": [
                {"field": f.field_name, "submitted": f.submitted_value, "source": f.source_value, "matches": f.matches}
                for f in self.matched_fields
            ],
            "mismatched_fields": [
                {"field": f.field_name, "submitted": f.submitted_value, "source": f.source_value, "matches": f.matches, "notes": f.notes}
                for f in self.mismatched_fields
            ],
            "is_simulated": self.is_simulated,
            "verified_at": self.verified_at.isoformat(),
            "error_message": self.error_message,
        }


class BaseVerificationProvider(abc.ABC):
    """Abstract base class for verification providers."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        ...

    @abc.abstractmethod
    async def verify_document(
        self,
        document_type: str,
        extracted_fields: dict[str, Any],
        document_id: str | None = None,
    ) -> VerificationResponse:
        ...

    @abc.abstractmethod
    async def check_health(self) -> dict[str, Any]:
        ...


class MockVerificationProvider(BaseVerificationProvider):
    """
    Mock verification provider for demo/testing.
    ALWAYS clearly labelled as SIMULATED in responses and UI.
    Returns plausible verification results based on heuristics.
    """

    @property
    def provider_name(self) -> str:
        return "mock_provider"

    async def verify_document(
        self,
        document_type: str,
        extracted_fields: dict[str, Any],
        document_id: str | None = None,
    ) -> VerificationResponse:
        logger.info(f"[MOCK PROVIDER] Simulating verification for {document_type} (doc: {document_id})")

        # Simulate different outcomes based on document type and content
        ref_id = f"MOCK-{uuid.uuid4().hex[:8].upper()}"

        matched = []
        mismatched = []

        for field_name, value in extracted_fields.items():
            if value is None or str(value).strip() == "":
                continue

            # Simulate: most fields match, some with variations
            vf = VerificationField(
                field_name=field_name,
                submitted_value=str(value),
                source_value=str(value),  # In mock, source equals submitted
                matches=True,
            )
            matched.append(vf)

        return VerificationResponse(
            status=VerificationStatus.SOURCE_VERIFIED,
            provider_name=self.provider_name,
            provider_reference_id=ref_id,
            matched_fields=matched,
            mismatched_fields=mismatched,
            is_simulated=True,
            raw_response_hash=hashlib.sha256(f"mock-{ref_id}".encode()).hexdigest(),
        )

    async def check_health(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "status": "healthy",
            "is_simulated": True,
            "note": "This is a mock provider for demonstration. No real verification is performed.",
        }


class DigiLockerProvider(BaseVerificationProvider):
    """
    DigiLocker verification adapter.
    Requires partner onboarding with MeitY/NHA (government process).
    Without credentials, falls back to SOURCE_UNAVAILABLE.
    """

    def __init__(self, client_id: str | None = None, client_secret: str | None = None, redirect_uri: str | None = None):
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._is_configured = bool(client_id and client_secret)

    @property
    def provider_name(self) -> str:
        return "digilocker"

    async def verify_document(
        self,
        document_type: str,
        extracted_fields: dict[str, Any],
        document_id: str | None = None,
    ) -> VerificationResponse:
        if not self._is_configured:
            return VerificationResponse(
                status=VerificationStatus.SOURCE_UNAVAILABLE,
                provider_name=self.provider_name,
                is_simulated=False,
                error_message="DigiLocker API credentials not configured. Partner onboarding with MeitY/NHA required.",
            )

        # Real implementation would:
        # 1. Obtain user consent via DigiLocker OAuth flow
        # 2. Pull issued document from DigiLocker
        # 3. Compare fields between OCR extraction and DigiLocker data
        # 4. Return SOURCE_VERIFIED / SOURCE_MISMATCH

        return VerificationResponse(
            status=VerificationStatus.SOURCE_UNAVAILABLE,
            provider_name=self.provider_name,
            is_simulated=False,
            error_message="DigiLocker integration requires partner onboarding. Contact MeitY for access.",
        )

    async def check_health(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "status": "configured" if self._is_configured else "not_configured",
            "note": "Requires partner onboarding with MeitY/NHA" if not self._is_configured else "Ready",
        }


class QRSignatureVerifier:
    """
    Verify digital signatures and secure QR codes on documents.
    Supports ScholarFlow signed test QR tokens (`SFQR1.<payload_b64>.<hmac_sha256>`)
    and external issuer QR codes (which require issuer public keys).
    """

    @staticmethod
    def create_signed_qr_token(payload: dict[str, Any], secret_key: str) -> str:
        import base64
        import hmac
        import json

        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        sig = hmac.new(secret_key.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        return f"SFQR1.{b64}.{sig}"

    @staticmethod
    async def verify_qr_data(qr_data: str, secret_key: str | None = None) -> VerificationResponse:
        """Verify data extracted from a secure QR code."""
        if not qr_data:
            return VerificationResponse(
                status=VerificationStatus.SOURCE_UNAVAILABLE,
                provider_name="qr_verifier",
                error_message="No QR code data to verify",
            )

        if qr_data.startswith("SFQR1."):
            import base64
            import hmac
            import json
            from app.core.config import get_settings

            parts = qr_data.split(".")
            if len(parts) != 3:
                return VerificationResponse(
                    status=VerificationStatus.SOURCE_MISMATCH,
                    provider_name="qr_verifier",
                    error_message="Malformed signed QR payload",
                )
            _, b64, sig = parts
            key = secret_key or get_settings().secret_key
            expected = hmac.new(key.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, expected):
                return VerificationResponse(
                    status=VerificationStatus.SOURCE_MISMATCH,
                    provider_name="qr_verifier",
                    error_message="QR HMAC signature verification failed (tampered payload)",
                )
            padded = b64 + "=" * (-len(b64) % 4)
            decoded = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
            matched = [
                VerificationField(field_name=k, submitted_value=str(v), source_value=str(v), matches=True)
                for k, v in decoded.items()
            ]
            return VerificationResponse(
                status=VerificationStatus.SOURCE_VERIFIED,
                provider_name="qr_verifier",
                provider_reference_id=f"QR-{sig[:10].upper()}",
                matched_fields=matched,
                is_simulated=False,
            )

        return VerificationResponse(
            status=VerificationStatus.SOURCE_UNAVAILABLE,
            provider_name="qr_verifier",
            error_message="External issuer QR verification requires issuer-specific public keys. Not yet configured.",
        )

    @staticmethod
    async def verify_pdf_signature(pdf_bytes: bytes) -> VerificationResponse:
        """Verify digital signature on a PDF document."""
        if not pdf_bytes:
            return VerificationResponse(
                status=VerificationStatus.SOURCE_UNAVAILABLE,
                provider_name="pdf_signature_verifier",
                error_message="No PDF data to verify",
            )

        # In production, this would:
        # 1. Extract the digital signature from the PDF
        # 2. Verify the certificate chain
        # 3. Check if the signer is a trusted government CA

        return VerificationResponse(
            status=VerificationStatus.SOURCE_UNAVAILABLE,
            provider_name="pdf_signature_verifier",
            error_message="PDF signature verification requires trusted CA certificates. Not yet configured.",
        )


class VerificationProviderRegistry:
    """Registry of all available verification providers."""

    def __init__(self):
        self._providers: dict[str, BaseVerificationProvider] = {}
        self._qr_verifier = QRSignatureVerifier()

    def register(self, provider: BaseVerificationProvider) -> None:
        self._providers[provider.provider_name] = provider

    def get_provider(self, name: str) -> BaseVerificationProvider | None:
        return self._providers.get(name)

    def get_all_providers(self) -> dict[str, BaseVerificationProvider]:
        return dict(self._providers)

    async def verify_with_all(
        self,
        document_type: str,
        extracted_fields: dict[str, Any],
        document_id: str | None = None,
    ) -> list[VerificationResponse]:
        """Try verification with all registered providers."""
        results = []
        for provider in self._providers.values():
            try:
                result = await provider.verify_document(document_type, extracted_fields, document_id)
                results.append(result)
            except Exception as e:
                results.append(VerificationResponse(
                    status=VerificationStatus.FAILED,
                    provider_name=provider.provider_name,
                    error_message=str(e),
                ))
        return results

    async def health_check_all(self) -> dict[str, Any]:
        health = {}
        for name, provider in self._providers.items():
            try:
                health[name] = await provider.check_health()
            except Exception as e:
                health[name] = {"status": "error", "error": str(e)}
        return health


def create_verification_registry(
    provider_type: str = "mock",
    digilocker_client_id: str | None = None,
    digilocker_client_secret: str | None = None,
    digilocker_redirect_uri: str | None = None,
) -> VerificationProviderRegistry:
    """Factory function to create and configure the verification registry."""
    registry = VerificationProviderRegistry()

    # Always register mock for testing/demo
    registry.register(MockVerificationProvider())

    # Register DigiLocker if credentials available
    digilocker = DigiLockerProvider(
        client_id=digilocker_client_id,
        client_secret=digilocker_client_secret,
        redirect_uri=digilocker_redirect_uri,
    )
    registry.register(digilocker)

    return registry
