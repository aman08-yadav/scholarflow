#!/usr/bin/env python3
"""
ScholarFlow — Seed Data Script
Seeds the database with demo users, scholarship schemes, and consent records.
Usage: python scripts/seed-data.py
"""

import hashlib
import os
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add backend to path
backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

import sqlalchemy as sa
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATABASE_URL = os.environ.get(
    "DATABASE_URL_SYNC",
    os.environ.get("DATABASE_URL", "postgresql://scholarflow:scholarflow@localhost:5432/scholarflow"),
)
# Normalise async URL to sync
DATABASE_URL = DATABASE_URL.replace("+asyncpg", "").replace("+aiopg", "")

engine = create_engine(DATABASE_URL, echo=False)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_password(password: str) -> str:
    """Simple bcrypt-style hash placeholder. In production the app uses passlib/bcrypt."""
    try:
        from passlib.context import CryptContext

        ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
        return ctx.hash(password)
    except ImportError:
        # Fallback: SHA-256 (not for production — just lets seeding work without passlib)
        return "sha256:" + hashlib.sha256(password.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Seed data definitions
# ---------------------------------------------------------------------------
USERS = [
    {
        "id": _uuid(),
        "email": "admin@scholarflow.in",
        "full_name": "Admin User",
        "password": os.environ.get("DEMO_ADMIN_PASSWORD") or secrets.token_urlsafe(16),
        "role": "admin",
        "is_active": True,
        "is_verified": True,
        "phone": "+919800000001",
    },
    {
        "id": _uuid(),
        "email": "reviewer@scholarflow.in",
        "full_name": "Reviewer User",
        "password": os.environ.get("DEMO_REVIEWER_PASSWORD") or secrets.token_urlsafe(16),
        "role": "reviewer",
        "is_active": True,
        "is_verified": True,
        "phone": "+919800000002",
    },
    {
        "id": _uuid(),
        "email": "auditor@scholarflow.in",
        "full_name": "Auditor User",
        "password": os.environ.get("DEMO_AUDITOR_PASSWORD") or secrets.token_urlsafe(16),
        "role": "auditor",
        "is_active": True,
        "is_verified": True,
        "phone": "+919800000003",
    },
    {
        "id": _uuid(),
        "email": "applicant1@example.com",
        "full_name": "Priya Sharma",
        "password": os.environ.get("DEMO_APPLICANT_PASSWORD") or secrets.token_urlsafe(16),
        "role": "applicant",
        "is_active": True,
        "is_verified": True,
        "phone": "+919800000004",
    },
    {
        "id": _uuid(),
        "email": "applicant2@example.com",
        "full_name": "Rahul Patel",
        "password": os.environ.get("DEMO_APPLICANT_PASSWORD") or secrets.token_urlsafe(16),
        "role": "applicant",
        "is_active": True,
        "is_verified": True,
        "phone": "+919800000005",
    },
    {
        "id": _uuid(),
        "email": "applicant3@example.com",
        "full_name": "Anita Singh",
        "password": os.environ.get("DEMO_APPLICANT_PASSWORD") or secrets.token_urlsafe(16),
        "role": "applicant",
        "is_active": True,
        "is_verified": True,
        "phone": "+919800000006",
    },
]

SCHEME_ID = _uuid()
RULE_SET_ID = _uuid()

SCHOLARSHIP_SCHEME = {
    "id": SCHEME_ID,
    "name": "National Merit Scholarship Programme",
    "description": (
        "Scholarship for meritorious students from economically weaker sections. "
        "Provides financial assistance of up to ₹50,000 per annum for undergraduate studies."
    ),
    "academic_year": "2026-2027",
    "status": "active",
    "open_date": _now().isoformat(),
    "close_date": (_now() + timedelta(days=90)).isoformat(),
    "max_applications": 10000,
    "amount_min": 10000,
    "amount_max": 50000,
    "required_documents": [
        "marksheet_10th",
        "marksheet_12th",
        "income_certificate",
        "identity_proof",
        "bank_passbook",
    ],
}

RULE_SET = {
    "id": RULE_SET_ID,
    "scheme_id": SCHEME_ID,
    "name": "Default Eligibility Rules",
    "version": 1,
    "is_active": True,
    "rules": {
        "min_percentage_10th": 60.0,
        "min_percentage_12th": 60.0,
        "max_family_income": 800000,
        "eligible_categories": ["general", "obc", "sc", "st"],
        "min_age": 16,
        "max_age": 25,
        "eligible_states": [
            "andhra_pradesh", "bihar", "chhattisgarh", "delhi", "goa",
            "gujarat", "haryana", "himachal_pradesh", "jharkhand",
            "karnataka", "kerala", "madhya_pradesh", "maharashtra",
            "odisha", "punjab", "rajasthan", "tamil_nadu", "telangana",
            "uttar_pradesh", "uttarakhand", "west_bengal",
        ],
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def table_exists(conn: sa.Connection, table_name: str) -> bool:
    result = conn.execute(
        text(
            "SELECT EXISTS ("
            "  SELECT FROM information_schema.tables "
            "  WHERE table_schema = 'public' AND table_name = :t"
            ")"
        ),
        {"t": table_name},
    )
    return result.scalar() or False


def row_exists(conn: sa.Connection, table: str, column: str, value: str) -> bool:
    result = conn.execute(text(f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {column} = :v)"), {"v": value})
    return result.scalar() or False


# ---------------------------------------------------------------------------
# Seed functions
# ---------------------------------------------------------------------------
def seed_users(conn: sa.Connection) -> dict[str, str]:
    """Insert users and return email->id mapping."""
    if not table_exists(conn, "users"):
        print("  [SKIP] 'users' table does not exist yet. Run migrations first.")
        return {}

    email_to_id: dict[str, str] = {}
    for user in USERS:
        if row_exists(conn, "users", "email", user["email"]):
            print(f"  [SKIP] User {user['email']} already exists.")
            result = conn.execute(text("SELECT id FROM users WHERE email = :e"), {"e": user["email"]})
            email_to_id[user["email"]] = str(result.scalar())
            continue

        hashed = _hash_password(user["password"])
        now = _now()
        conn.execute(
            text(
                "INSERT INTO users (id, email, full_name, hashed_password, role, is_active, is_verified, phone, created_at, updated_at) "
                "VALUES (:id, :email, :full_name, :hashed_password, :role, :is_active, :is_verified, :phone, :created_at, :updated_at)"
            ),
            {
                "id": user["id"],
                "email": user["email"],
                "full_name": user["full_name"],
                "hashed_password": hashed,
                "role": user["role"],
                "is_active": user["is_active"],
                "is_verified": user["is_verified"],
                "phone": user["phone"],
                "created_at": now,
                "updated_at": now,
            },
        )
        email_to_id[user["email"]] = user["id"]
        print(f"  [OK]   Created user: {user['email']} ({user['role']})")

    return email_to_id


def seed_scheme(conn: sa.Connection) -> None:
    if not table_exists(conn, "scholarship_schemes"):
        print("  [SKIP] 'scholarship_schemes' table does not exist yet.")
        return

    if row_exists(conn, "scholarship_schemes", "name", SCHOLARSHIP_SCHEME["name"]):
        print(f"  [SKIP] Scheme '{SCHOLARSHIP_SCHEME['name']}' already exists.")
        return

    now = _now()
    conn.execute(
        text(
            "INSERT INTO scholarship_schemes "
            "(id, name, description, academic_year, status, open_date, close_date, "
            " max_applications, amount_min, amount_max, required_documents, created_at, updated_at) "
            "VALUES (:id, :name, :description, :academic_year, :status, :open_date, :close_date, "
            " :max_applications, :amount_min, :amount_max, :required_documents, :created_at, :updated_at)"
        ),
        {
            **SCHOLARSHIP_SCHEME,
            "required_documents": str(SCHOLARSHIP_SCHEME["required_documents"]),
            "created_at": now,
            "updated_at": now,
        },
    )
    print(f"  [OK]   Created scheme: {SCHOLARSHIP_SCHEME['name']}")


def seed_rule_set(conn: sa.Connection) -> None:
    if not table_exists(conn, "rule_sets"):
        print("  [SKIP] 'rule_sets' table does not exist yet.")
        return

    if row_exists(conn, "rule_sets", "id", RULE_SET["id"]):
        print(f"  [SKIP] Rule set '{RULE_SET['name']}' already exists.")
        return

    import json

    now = _now()
    conn.execute(
        text(
            "INSERT INTO rule_sets (id, scheme_id, name, version, is_active, rules, created_at, updated_at) "
            "VALUES (:id, :scheme_id, :name, :version, :is_active, :rules, :created_at, :updated_at)"
        ),
        {
            **{k: v for k, v in RULE_SET.items() if k != "rules"},
            "rules": json.dumps(RULE_SET["rules"]),
            "created_at": now,
            "updated_at": now,
        },
    )
    print(f"  [OK]   Created rule set: {RULE_SET['name']}")


def seed_consents(conn: sa.Connection, email_to_id: dict[str, str]) -> None:
    if not table_exists(conn, "consents"):
        print("  [SKIP] 'consents' table does not exist yet.")
        return

    applicant_emails = [u["email"] for u in USERS if u["role"] == "applicant"]
    now = _now()

    for email in applicant_emails:
        user_id = email_to_id.get(email)
        if not user_id:
            continue
        if row_exists(conn, "consents", "user_id", user_id):
            print(f"  [SKIP] Consent for {email} already exists.")
            continue

        conn.execute(
            text(
                "INSERT INTO consents (id, user_id, consent_type, granted, ip_address, user_agent, granted_at, created_at) "
                "VALUES (:id, :user_id, :consent_type, :granted, :ip_address, :user_agent, :granted_at, :created_at)"
            ),
            {
                "id": _uuid(),
                "user_id": user_id,
                "consent_type": "data_processing",
                "granted": True,
                "ip_address": "127.0.0.1",
                "user_agent": "ScholarFlow-Seed/1.0",
                "granted_at": now,
                "created_at": now,
            },
        )
        print(f"  [OK]   Created consent for: {email}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 60)
    print("  ScholarFlow — Seed Data")
    print("=" * 60)
    print()

    with engine.begin() as conn:
        print("[1/4] Seeding users...")
        email_to_id = seed_users(conn)

        print("\n[2/4] Seeding scholarship scheme...")
        seed_scheme(conn)

        print("\n[3/4] Seeding rule set...")
        seed_rule_set(conn)

        print("\n[4/4] Seeding consent records...")
        seed_consents(conn, email_to_id)

    print()
    print("=" * 60)
    print("  Seed complete!")
    print("=" * 60)
    print()
    print("Demo accounts:")
    print("  admin@scholarflow.in    / Admin@123456   (admin)")
    print("  reviewer@scholarflow.in / Reviewer@123   (reviewer)")
    print("  auditor@scholarflow.in  / Auditor@123    (auditor)")
    print("  applicant1@example.com  / Applicant@123  (applicant)")
    print("  applicant2@example.com  / Applicant@123  (applicant)")
    print("  applicant3@example.com  / Applicant@123  (applicant)")


if __name__ == "__main__":
    main()
