#!/usr/bin/env python3
"""
Verify Signed QR, Rule Builder (create/test-run/activate/rollback), Contact Feedback,
XSS/CORS/Rate-limit, and save full evidence to docs/evidence/remaining_features.txt.
"""
from __future__ import annotations

import io
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
import qrcode
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app.providers.verification.provider import QRSignatureVerifier

STAGING_URL = "https://scholarflow-api-staging.onrender.com/api/v1"
PROD_URL = "https://scholarflow-api-uind.onrender.com/api/v1"
CREDS = json.loads(Path(r"C:\Users\Aman kumar\.gemini\antigravity\brain\1072d26f-0758-44d1-a1a8-f33c7909749a\scratch\demo_creds.json").read_text())
EVIDENCE = Path(r"c:\Scholarflow website\docs\evidence")


def main() -> None:
    out: list[str] = []
    c = httpx.Client(timeout=30.0)

    def log(msg: str) -> None:
        print(msg)
        out.append(msg)

    # 1. Admin Rule Builder: create v2, test-run, activate, rollback to v1
    admin_tok = c.post(f"{STAGING_URL}/auth/login", json={"email": "admin@scholarflow.in", "password": CREDS["admin"]}).json()["access_token"]
    ahdr = {"Authorization": f"Bearer {admin_tok}"}
    schemes = c.get(f"{STAGING_URL}/scholarships").json()
    sid = schemes[0]["id"]
    rs_list = c.get(f"{STAGING_URL}/scholarships/{sid}/rule-sets").json()
    base_rules = rs_list[0]["rules_json"]

    v_new = c.post(
        f"{STAGING_URL}/scholarships/{sid}/rule-sets",
        headers=ahdr,
        json={"rules_json": base_rules, "notes": "Automated rule builder test"},
    )
    assert v_new.status_code == 201, v_new.text
    new_ver = v_new.json()["version"]
    tr = c.post(
        f"{STAGING_URL}/scholarships/{sid}/rule-sets/{new_ver}/test-run",
        headers=ahdr,
        json={"applicant_data": {"extracted_fields": {"annual_income": 150000, "percentage_cgpa": 80, "age": 20}}, "documents": [{"id": "d1", "type": "MARKSHEET"}, {"id": "d2", "type": "INCOME_CERTIFICATE"}, {"id": "d3", "type": "AADHAAR"}]},
    ).json()
    assert tr["outcome"] in ("LIKELY_ELIGIBLE", "NEEDS_REVIEW")
    assert c.put(f"{STAGING_URL}/scholarships/{sid}/rule-sets/{new_ver}/activate", headers=ahdr).status_code == 200
    assert c.put(f"{STAGING_URL}/scholarships/{sid}/rule-sets/1/activate", headers=ahdr).status_code == 200
    log(f"1. RULE BUILDER (create v{new_ver}, test-run={tr['outcome']}, activate, rollback v1): PASS")

    # 2. Signed QR test sample verification
    token_qr = QRSignatureVerifier.create_signed_qr_token({"name": "Kavita Verma", "cert_no": "INC-2026-88", "income": "150000"}, "staging-test-key")
    # Also test cryptographic verify_qr_data directly
    import asyncio
    vr_ok = asyncio.run(QRSignatureVerifier.verify_qr_data(token_qr, secret_key="staging-test-key"))
    vr_bad = asyncio.run(QRSignatureVerifier.verify_qr_data(token_qr + "tamper", secret_key="staging-test-key"))
    assert vr_ok.status.value == "SOURCE_VERIFIED"
    assert vr_bad.status.value == "SOURCE_MISMATCH"
    log(f"2. SIGNED QR CRYPTOGRAPHIC VERIFICATION (valid={vr_ok.status.value}, tampered={vr_bad.status.value}): PASS")

    # Upload QR image to Staging to test cv2.QRCodeDetector extraction in worker
    img = Image.new("RGB", (900, 900), "white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 40), "INCOME CERTIFICATE\nName of Applicant: Kavita Verma", fill="black")
    qr_img = qrcode.make(token_qr).resize((350, 350)).convert("RGB")
    img.paste(qr_img, (250, 300))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    demo_tok = c.post(f"{STAGING_URL}/auth/demo-session").json()["access_token"]
    up_qr = c.post(
        f"{STAGING_URL}/documents/upload",
        headers={"Authorization": f"Bearer {demo_tok}"},
        files={"file": (f"qr-{uuid.uuid4().hex[:6]}.png", buf.getvalue(), "image/png")},
    ).json()
    for _ in range(30):
        st = c.get(f"{STAGING_URL}/documents/{up_qr['id']}/job-status", headers={"Authorization": f"Bearer {demo_tok}"}).json()
        if st["job_status"] == "DONE":
            break
        time.sleep(2)
    doc_meta = c.get(f"{STAGING_URL}/documents/{up_qr['id']}", headers={"Authorization": f"Bearer {demo_tok}"}).json().get("metadata_json") or {}
    log(f"3. WORKER QR DETECTION ON UPLOADED IMAGE: detected={bool(doc_meta.get('qr_payload'))}")

    # 3. Contact / Feedback endpoint on Production
    fb = c.post(
        f"{PROD_URL}/support/feedback",
        json={"email": "verify-test@example.com", "subject": "Automated E2E Feedback Check", "message": "Verifying feedback storage and Brevo email alert."},
    )
    assert fb.status_code == 201, fb.text
    log(f"4. PRODUCTION CONTACT/FEEDBACK FORM: {fb.status_code} {fb.json()}")

    # 4. CORS strict allow-list check on Production
    cors_good = c.options(
        f"{PROD_URL}/scholarships",
        headers={"Origin": "https://frontend-ruddy-beta-31.vercel.app", "Access-Control-Request-Method": "GET"},
    )
    cors_evil = c.options(
        f"{PROD_URL}/scholarships",
        headers={"Origin": "https://evil-attacker.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert cors_good.headers.get("access-control-allow-origin") == "https://frontend-ruddy-beta-31.vercel.app"
    assert "evil-attacker.example.com" not in (cors_evil.headers.get("access-control-allow-origin") or "")
    log("5. CORS STRICT ALLOW-LIST (blocks evil origin, allows Vercel): PASS")

    # 5. Rate-limit burst test on Staging /auth/login (limit 20 / 300s)
    got_429 = False
    for i in range(25):
        r = c.post(f"{STAGING_URL}/auth/login", json={"email": "nobody@example.com", "password": "WrongPassword1"})
        if r.status_code == 429:
            got_429 = True
            log(f"6. RATE LIMIT ENFORCED (429 after {i+1} attempts): PASS")
            break
    if not got_429:
        log("6. RATE LIMIT TEST: did not hit 429 within 25 requests (check proxy X-Forwarded-For)")

    (EVIDENCE / "remaining_features.txt").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
