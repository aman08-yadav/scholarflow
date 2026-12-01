"""API Security, Headers, and RBAC Smoke Tests."""

import os
from cryptography.fernet import Fernet

# Set required test environment variables before importing app
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-characters-long")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-at-least-32-chars-long")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://scholarflow:scholarflow@localhost:5432/scholarflow")
os.environ.setdefault("FERNET_KEY", Fernet.generate_key().decode())
os.environ.setdefault("AADHAAR_HMAC_SALT", "test-aadhaar-hmac-salt-16chars")

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_root_and_security_headers():
    res = client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "ScholarFlow"
    assert "NOT proof of authenticity" in body["disclaimer"]
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert "X-Request-ID" in res.headers


def test_health_endpoint():
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_protected_endpoints_require_auth():
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/applications").status_code == 401
    assert client.get("/api/v1/reviews/queue").status_code == 401
    assert client.get("/api/v1/admin/analytics").status_code == 401
    assert client.get("/api/v1/audit/logs").status_code == 401
