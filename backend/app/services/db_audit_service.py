"""
Database-backed Hash-Chained Audit Service.
Appends immutable entries to `audit_logs` table with SHA-256 chain verification.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog

logger = logging.getLogger(__name__)


def compute_audit_hash(
    entry_id: str,
    timestamp_iso: str,
    action: str,
    resource_type: str,
    resource_id: str | None,
    user_id: str | None,
    before_json: dict | None,
    after_json: dict | None,
    prev_hash: str,
) -> str:
    """Compute deterministic SHA-256 hash for an audit log entry."""
    payload = json.dumps(
        {
            "id": entry_id,
            "timestamp": timestamp_iso,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "user_id": user_id,
            "before": before_json,
            "after": after_json,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class DbAuditService:
    """Database-backed append-only hash-chained audit service."""

    @staticmethod
    async def log(
        db: AsyncSession,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        user_id: UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        before: dict | None = None,
        after: dict | None = None,
    ) -> AuditLog:
        """Append a new hash-chained audit entry."""
        # Fetch the most recent entry's hash
        stmt = select(AuditLog.hash).order_by(AuditLog.timestamp.desc(), AuditLog.created_at.desc()).limit(1)
        result = await db.execute(stmt)
        prev_hash = result.scalar_one_or_none() or ""

        import uuid
        entry_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        entry_hash = compute_audit_hash(
            entry_id=str(entry_id),
            timestamp_iso=now.isoformat(),
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=str(user_id) if user_id else None,
            before_json=before,
            after_json=after,
            prev_hash=prev_hash,
        )

        entry = AuditLog(
            id=entry_id,
            timestamp=now,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            before_json=before,
            after_json=after,
            prev_hash=prev_hash,
            hash=entry_hash,
        )
        db.add(entry)
        await db.flush()
        logger.info("AUDIT action=%s resource=%s/%s user=%s", action, resource_type, resource_id, user_id)
        return entry

    @staticmethod
    async def verify_chain(db: AsyncSession) -> dict[str, Any]:
        """Verify the entire audit log chain in chronological order."""
        stmt = select(AuditLog).order_by(AuditLog.timestamp.asc(), AuditLog.created_at.asc())
        result = await db.execute(stmt)
        entries = list(result.scalars().all())

        if not entries:
            return {"valid": True, "entries_checked": 0, "errors": [], "warnings": [], "message": "Empty audit chain"}

        errors: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        for i, entry in enumerate(entries):
            expected_hash = compute_audit_hash(
                entry_id=str(entry.id),
                timestamp_iso=entry.timestamp.isoformat(),
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=entry.resource_id,
                user_id=str(entry.user_id) if entry.user_id else None,
                before_json=entry.before_json,
                after_json=entry.after_json,
                prev_hash=entry.prev_hash or "",
            )

            if expected_hash != entry.hash:
                errors.append({
                    "entry_index": i,
                    "entry_id": str(entry.id),
                    "error": "Hash mismatch — entry may have been tampered with",
                    "expected_hash": expected_hash,
                    "stored_hash": entry.hash,
                })

            if i > 0:
                prev_entry_hash = entries[i - 1].hash
                if (entry.prev_hash or "") != prev_entry_hash:
                    errors.append({
                        "entry_index": i,
                        "entry_id": str(entry.id),
                        "error": "Chain break — prev_hash does not match previous entry's hash",
                    })
            elif entry.prev_hash not in ("", None):
                warnings.append({"entry_index": 0, "warning": "Genesis entry has non-empty prev_hash"})

        return {
            "valid": len(errors) == 0,
            "entries_checked": len(entries),
            "errors": errors,
            "warnings": warnings,
            "message": "Chain integrity verified" if not errors else f"Chain integrity FAILED: {len(errors)} error(s)",
        }
