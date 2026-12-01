#!/usr/bin/env python3
"""
ScholarFlow — Audit Log Hash Chain Verification
Verifies the integrity of the append-only, SHA-256 hash-chained audit log.

Usage: python scripts/verify-audit-chain.py [--verbose] [--limit N]
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

import sqlalchemy as sa
from sqlalchemy import create_engine, text

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATABASE_URL = os.environ.get(
    "DATABASE_URL_SYNC",
    os.environ.get("DATABASE_URL", "postgresql://scholarflow:scholarflow@localhost:5432/scholarflow"),
)
DATABASE_URL = DATABASE_URL.replace("+asyncpg", "").replace("+aiopg", "")

engine = create_engine(DATABASE_URL, echo=False)

# Audit log table name
AUDIT_TABLE = "audit_logs"


# ---------------------------------------------------------------------------
# Hash computation — must match the application logic
# ---------------------------------------------------------------------------
def compute_entry_hash(entry: dict, previous_hash: str) -> str:
    """
    Compute the SHA-256 hash for an audit log entry.
    The hash covers: previous_hash + id + action + entity_type + entity_id + actor_id + timestamp + details
    """
    payload = "|".join(
        [
            previous_hash,
            str(entry.get("id", "")),
            str(entry.get("action", "")),
            str(entry.get("entity_type", "")),
            str(entry.get("entity_id", "")),
            str(entry.get("actor_id", "")),
            str(entry.get("created_at", "")),
            json.dumps(entry.get("details", {}), sort_keys=True, default=str)
            if entry.get("details")
            else "",
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
def verify_chain(verbose: bool = False, limit: int | None = None) -> tuple[int, int, list[int]]:
    """
    Walk the entire audit log in chronological order and verify each hash.
    Returns (total_entries, verified_ok, list_of_broken_sequence_numbers).
    """
    with engine.connect() as conn:
        # Check table exists
        exists = conn.execute(
            text(
                "SELECT EXISTS ("
                "  SELECT FROM information_schema.tables "
                "  WHERE table_schema = 'public' AND table_name = :t"
                ")"
            ),
            {"t": AUDIT_TABLE},
        ).scalar()

        if not exists:
            print(f"[ERROR] Table '{AUDIT_TABLE}' does not exist. Run migrations first.")
            sys.exit(1)

        # Fetch entries ordered by sequence / created_at
        query = f"SELECT * FROM {AUDIT_TABLE} ORDER BY created_at ASC, id ASC"
        if limit:
            query += f" LIMIT {int(limit)}"

        result = conn.execute(text(query))
        columns = list(result.keys())
        rows = [dict(zip(columns, row)) for row in result.fetchall()]

    total = len(rows)
    if total == 0:
        print("[INFO] Audit log is empty — nothing to verify.")
        return 0, 0, []

    verified = 0
    broken: list[int] = []
    previous_hash = "0" * 64  # Genesis hash

    for idx, entry in enumerate(rows):
        stored_hash = entry.get("hash", entry.get("entry_hash", ""))
        expected_hash = compute_entry_hash(entry, previous_hash)

        if stored_hash and stored_hash != expected_hash:
            broken.append(idx)
            if verbose:
                print(f"  [FAIL] Entry #{idx} (id={entry.get('id')})")
                print(f"         Stored:   {stored_hash}")
                print(f"         Expected: {expected_hash}")
        else:
            verified += 1
            if verbose and idx % 1000 == 0:
                print(f"  [OK]   Entry #{idx} verified")

        # Advance the chain: use the STORED hash to continue
        # (even if broken, so subsequent entries are tested against their stored predecessor)
        previous_hash = stored_hash if stored_hash else expected_hash

    return total, verified, broken


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Verify ScholarFlow audit log hash chain integrity.")
    parser.add_argument("--verbose", "-v", action="store_true", help="Print per-entry verification details.")
    parser.add_argument("--limit", "-n", type=int, default=None, help="Only verify the first N entries.")
    args = parser.parse_args()

    print("=" * 60)
    print("  ScholarFlow — Audit Log Hash Chain Verification")
    print("=" * 60)
    print()

    total, verified, broken = verify_chain(verbose=args.verbose, limit=args.limit)

    print()
    print(f"Total entries examined: {total}")
    print(f"Verified OK:           {verified}")
    print(f"Broken / tampered:     {len(broken)}")
    print()

    if broken:
        print("[FAIL] Hash chain integrity VIOLATED at the following entry indices:")
        for idx in broken[:50]:
            print(f"  - Entry #{idx}")
        if len(broken) > 50:
            print(f"  ... and {len(broken) - 50} more")
        print()
        print("ACTION REQUIRED: Investigate the above entries for possible tampering.")
        sys.exit(1)
    else:
        print("[PASS] Audit log hash chain is intact. No tampering detected.")
        sys.exit(0)


if __name__ == "__main__":
    main()
