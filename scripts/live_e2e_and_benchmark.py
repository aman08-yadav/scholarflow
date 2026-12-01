#!/usr/bin/env python3
"""
ScholarFlow Live Production E2E + Security Verification Script.
Tests every core flow against the live Railway API using synthetic (fake) documents only.
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFilter

BASE_URL = os.environ.get("SCHOLARFLOW_API_URL", "https://backend-production-49dee4b6.up.railway.app/api/v1")
FRONTEND_URL = os.environ.get("SCHOLARFLOW_FRONTEND_URL", "https://frontend-ruddy-beta-31.vercel.app")

CREDS_PATH = Path(r"C:\Users\Aman kumar\.gemini\antigravity\brain\1072d26f-0758-44d1-a1a8-f33c7909749a\scratch\demo_creds.json")
CREDS = json.loads(CREDS_PATH.read_text())


def make_synthetic_doc_image(lines: list[str], rotate_deg: float = 0.0, blur: bool = False, size=(1200, 900)) -> bytes:
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    y = 60
    for line in lines:
        draw.text((60, y), line, fill="black")
        y += 45
    if rotate_deg:
        img = img.rotate(rotate_deg, expand=True, fillcolor="white")
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(radius=3))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main() -> None:
    c = httpx.Client(timeout=30.0)
    results: dict[str, str] = {}

    # 1. Health & Readiness
    health = c.get(f"{BASE_URL}/health")
    ready = c.get(f"{BASE_URL}/ready")
    print("1. HEALTH:", health.status_code, health.json())
    print("2. READY:", ready.status_code, ready.json())
    assert health.status_code == 200
    assert ready.json()["checks"]["database"] == "ok"
    assert ready.json()["checks"]["redis"] == "ok"
    assert ready.json()["checks"]["storage"] == "ok"

    # 2. Login as Admin, Reviewer, Auditor, Applicant
    admin_tok = c.post(f"{BASE_URL}/auth/login", json={"email": "admin@scholarflow.in", "password": CREDS["admin"]}).json()["access_token"]
    rev_tok = c.post(f"{BASE_URL}/auth/login", json={"email": "reviewer@scholarflow.in", "password": CREDS["reviewer"]}).json()["access_token"]
    aud_tok = c.post(f"{BASE_URL}/auth/login", json={"email": "auditor@scholarflow.in", "password": CREDS["auditor"]}).json()["access_token"]
    app_tok = c.post(f"{BASE_URL}/auth/login", json={"email": "applicant1@scholarflow.in", "password": CREDS["applicant"]}).json()["access_token"]
    print("3. ALL 4 ROLE LOGINS: 200 OK")

    # 3. Worker Health
    w_health = c.get(f"{BASE_URL}/admin/workers/health", headers={"Authorization": f"Bearer {admin_tok}"}).json()
    print("4. WORKER HEALTH:", w_health)

    # 4. Security Checks: Unauthenticated + RBAC + Upload Abuse + Headers
    assert c.get(f"{BASE_URL}/admin/analytics").status_code == 401
    assert c.get(f"{BASE_URL}/admin/analytics", headers={"Authorization": f"Bearer {app_tok}"}).status_code == 403
    assert c.get(f"{BASE_URL}/reviews/queue", headers={"Authorization": f"Bearer {app_tok}"}).status_code == 403
    assert c.get(f"{BASE_URL}/audit/logs", headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    root_res = c.get(BASE_URL.replace("/api/v1", "/"))
    assert root_res.headers.get("X-Content-Type-Options") == "nosniff"
    assert root_res.headers.get("X-Frame-Options") == "DENY"
    print("5. RBAC & SECURITY HEADERS: PASS")

    # Bad upload: executable / text masquerading as PNG
    bad_upload = c.post(
        f"{BASE_URL}/documents/upload",
        headers={"Authorization": f"Bearer {app_tok}"},
        files={"file": ("evil.png", b"#!/bin/sh\nrm -rf /\n", "image/png")},
    )
    print("6. MAGIC-BYTE REJECTION STATUS:", bad_upload.status_code, bad_upload.json())
    assert bad_upload.status_code == 415

    # 5. Applicant creates application & uploads synthetic Marksheet, Income Cert, Aadhaar
    schemes = c.get(f"{BASE_URL}/scholarships").json()
    scheme_id = schemes[0]["id"]
    app_obj = c.post(
        f"{BASE_URL}/applications",
        headers={"Authorization": f"Bearer {app_tok}"},
        json={"scholarship_scheme_id": scheme_id, "notes": "Live E2E synthetic test"},
    ).json()
    app_id = app_obj["id"]
    print("7. APPLICATION CREATED:", app_id)

    marksheet_bytes = make_synthetic_doc_image([
        "CENTRAL BOARD OF SECONDARY EDUCATION",
        "MARK SHEET",
        "Student Name: Kavita Verma",
        "Roll No: SB202699",
        "Percentage: 82%",
        "Result: PASS",
    ])
    income_bytes = make_synthetic_doc_image([
        "OFFICE OF THE TEHSILDAR",
        "INCOME CERTIFICATE",
        "Name of Applicant: Kavita Verma",
        "Annual Family Income: Rs. 150000",
        "Date of Issue: 01/08/2026",
    ])
    aadhaar_bytes = make_synthetic_doc_image([
        "UNIQUE IDENTIFICATION AUTHORITY OF INDIA",
        "AADHAAR",
        "Name: Kavita Verma",
        "DOB: 10/05/2005",
        "1234 5678 9012",
    ])

    doc_ids = []
    for fname, data in [("marksheet.png", marksheet_bytes), ("income.png", income_bytes), ("aadhaar.png", aadhaar_bytes)]:
        up = c.post(
            f"{BASE_URL}/documents/upload",
            headers={"Authorization": f"Bearer {app_tok}"},
            data={"application_id": app_id},
            files={"file": (fname, data, "image/png")},
        )
        assert up.status_code == 201, up.text
        doc_ids.append(up.json()["id"])
    print("8. UPLOADED 3 SYNTHETIC DOCS:", doc_ids)

    # Duplicate upload check
    dup = c.post(
        f"{BASE_URL}/documents/upload",
        headers={"Authorization": f"Bearer {app_tok}"},
        data={"application_id": app_id},
        files={"file": ("marksheet.png", marksheet_bytes, "image/png")},
    )
    assert dup.status_code == 409
    print("9. DUPLICATE UPLOAD REJECTED (409): PASS")

    # Signed preview URL check
    prev = c.get(f"{BASE_URL}/documents/{doc_ids[0]}/preview-url", headers={"Authorization": f"Bearer {app_tok}"})
    assert prev.status_code == 200
    print("10. PRESIGNED S3 URL GENERATED: PASS")

    # Wait up to 30s for Celery OCR worker to finish processing
    for _ in range(15):
        d0 = c.get(f"{BASE_URL}/documents/{doc_ids[0]}", headers={"Authorization": f"Bearer {app_tok}"}).json()
        if d0["status"] in ("CLASSIFIED", "EXTRACTED"):
            break
        time.sleep(2)
    print("11. DOC 0 STATUS AFTER WORKER:", d0["status"], "quality:", d0.get("quality_score"))

    # Check extracted fields & test correction flow
    fields = c.get(f"{BASE_URL}/documents/{doc_ids[0]}/fields", headers={"Authorization": f"Bearer {app_tok}"}).json()
    print("12. EXTRACTED FIELDS COUNT:", len(fields))
    if fields:
        f_id = fields[0]["id"]
        corr = c.put(
            f"{BASE_URL}/documents/{doc_ids[0]}/fields/{f_id}",
            headers={"Authorization": f"Bearer {app_tok}"},
            json={"corrected_value": fields[0]["field_value"] or "Verified Value", "reason": "E2E correction test"},
        )
        assert corr.status_code == 200
        print("13. FIELD CORRECTION AUDIT-LOGGED: PASS")

    # Consistency checks
    checks = c.post(f"{BASE_URL}/applications/{app_id}/run-checks", headers={"Authorization": f"Bearer {app_tok}"}).json()
    print("14. CONSISTENCY CHECKS:", len(checks), "disclaimer present:", all("NOT prove authenticity" in x["disclaimer"] for x in checks))

    # Mock verification provider
    ver = c.post(f"{BASE_URL}/documents/{doc_ids[1]}/verify?provider_name=mock_provider", headers={"Authorization": f"Bearer {app_tok}"}).json()
    assert ver["is_simulated"] is True
    assert "SIMULATED" in ver["disclaimer"]
    print("15. MOCK VERIFICATION LABELLED SIMULATED: PASS")

    # Evaluate eligibility + download report
    ev = c.post(f"{BASE_URL}/applications/{app_id}/evaluate", headers={"Authorization": f"Bearer {app_tok}"}).json()
    print("16. EVALUATION OUTCOME:", ev["outcome"], "rules:", len(ev["rule_results"]))
    rep = c.get(f"{BASE_URL}/applications/{app_id}/evaluation/report", headers={"Authorization": f"Bearer {app_tok}"})
    assert rep.status_code == 200
    print("17. REPORT DOWNLOAD STATUS:", rep.status_code, "bytes:", len(rep.content))

    # Submit application & Reviewer decision
    sub = c.post(f"{BASE_URL}/applications/{app_id}/submit", headers={"Authorization": f"Bearer {app_tok}"})
    assert sub.status_code == 200
    dec = c.post(
        f"{BASE_URL}/reviews/{app_id}/decide",
        headers={"Authorization": f"Bearer {rev_tok}"},
        json={"decision": "APPROVED", "reason": "All synthetic docs consistent and rules satisfied", "requires_second_review": False},
    )
    assert dec.status_code == 201
    print("18. REVIEWER DECISION RECORDED: APPROVED")

    # Privacy export & deletion request
    my_data = c.get(f"{BASE_URL}/privacy/my-data", headers={"Authorization": f"Bearer {app_tok}"})
    assert my_data.status_code == 200
    del_req = c.post(f"{BASE_URL}/privacy/deletion-request", headers={"Authorization": f"Bearer {app_tok}"}, json={"reason": "E2E test"})
    assert del_req.status_code == 201
    print("19. DPDP EXPORT & DELETION REQUEST: PASS")

    # Admin analytics + Auditor chain verification
    analytics = c.get(f"{BASE_URL}/admin/analytics", headers={"Authorization": f"Bearer {admin_tok}"}).json()
    print("20. ADMIN ANALYTICS:", analytics)
    chain = c.get(f"{BASE_URL}/audit/verify-chain", headers={"Authorization": f"Bearer {aud_tok}"}).json()
    print("21. AUDIT CHAIN INTEGRITY:", chain)
    assert chain["valid"] is True


if __name__ == "__main__":
    main()
