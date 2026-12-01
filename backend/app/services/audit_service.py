"""
Audit Service — Append-only, hash-chained audit log.
Every entry includes SHA-256 hash of previous entry for tamper evidence.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)


class AuditEntry:
    """Represents a single audit log entry."""

    def __init__(
        self,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        user_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        before: dict | None = None,
        after: dict | None = None,
        prev_hash: str = "",
    ):
        self.id = str(uuid4())
        self.timestamp = datetime.now(timezone.utc)
        self.action = action
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.user_id = user_id
        self.ip_address = ip_address
        self.user_agent = user_agent
        self.before = before
        self.after = after
        self.prev_hash = prev_hash
        self.hash = self._compute_hash()

    def _compute_hash(self) -> str:
        """Compute SHA-256 hash of this entry including prev_hash."""
        payload = json.dumps(
            {
                "id": self.id,
                "timestamp": self.timestamp.isoformat(),
                "action": self.action,
                "resource_type": self.resource_type,
                "resource_id": self.resource_id,
                "user_id": self.user_id,
                "before": self.before,
                "after": self.after,
                "prev_hash": self.prev_hash,
            },
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "action": self.action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "user_id": self.user_id,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "before": self.before,
            "after": self.after,
            "prev_hash": self.prev_hash,
            "hash": self.hash,
        }


class AuditChainVerifier:
    """Verify the integrity of the audit log hash chain."""

    @staticmethod
    def verify_chain(entries: list[dict]) -> dict[str, Any]:
        """
        Verify a sequence of audit entries.
        Returns verification result with details.
        """
        if not entries:
            return {"valid": True, "entries_checked": 0, "message": "Empty chain"}

        errors = []
        warnings = []

        for i, entry in enumerate(entries):
            # Recompute hash
            payload = json.dumps(
                {
                    "id": entry["id"],
                    "timestamp": entry["timestamp"],
                    "action": entry["action"],
                    "resource_type": entry["resource_type"],
                    "resource_id": entry.get("resource_id"),
                    "user_id": entry.get("user_id"),
                    "before": entry.get("before"),
                    "after": entry.get("after"),
                    "prev_hash": entry.get("prev_hash", ""),
                },
                sort_keys=True,
                default=str,
            )
            computed_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()

            if computed_hash != entry.get("hash"):
                errors.append({
                    "entry_index": i,
                    "entry_id": entry["id"],
                    "error": "Hash mismatch — entry may have been tampered with",
                    "expected_hash": computed_hash,
                    "stored_hash": entry.get("hash"),
                })

            # Check chain linkage
            if i > 0:
                expected_prev = entries[i - 1].get("hash", "")
                if entry.get("prev_hash") != expected_prev:
                    errors.append({
                        "entry_index": i,
                        "entry_id": entry["id"],
                        "error": "Chain break — prev_hash does not match previous entry's hash",
                        "expected_prev_hash": expected_prev,
                        "stored_prev_hash": entry.get("prev_hash"),
                    })

            # Check first entry
            if i == 0 and entry.get("prev_hash") not in ("", None):
                warnings.append({
                    "entry_index": 0,
                    "warning": "First entry has a non-empty prev_hash (expected empty for genesis entry)",
                })

        return {
            "valid": len(errors) == 0,
            "entries_checked": len(entries),
            "errors": errors,
            "warnings": warnings,
            "message": "Chain integrity verified" if not errors else f"Chain integrity FAILED: {len(errors)} error(s) found",
        }


class InMemoryAuditService:
    """
    In-memory audit service for testing.
    Production uses the database-backed version via SQLAlchemy.
    """

    def __init__(self):
        self._entries: list[AuditEntry] = []
        self._verifier = AuditChainVerifier()

    @property
    def last_hash(self) -> str:
        return self._entries[-1].hash if self._entries else ""

    def log(
        self,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        user_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        before: dict | None = None,
        after: dict | None = None,
    ) -> AuditEntry:
        entry = AuditEntry(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            before=before,
            after=after,
            prev_hash=self.last_hash,
        )
        self._entries.append(entry)
        logger.info(f"Audit: {action} on {resource_type}/{resource_id} by {user_id}")
        return entry

    def get_entries(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return [e.to_dict() for e in self._entries[offset : offset + limit]]

    def verify_chain(self) -> dict[str, Any]:
        entries_dicts = [e.to_dict() for e in self._entries]
        return self._verifier.verify_chain(entries_dicts)

    def count(self) -> int:
        return len(self._entries)
