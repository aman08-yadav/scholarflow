# Security & Threat Model (OWASP ASVS L2 Mindset)

## Controls Implemented

1. **Authentication & Session Security:**
   - Passwords hashed with `bcrypt` (`passlib`).
   - Short-lived JWT access tokens (30 min) + refresh tokens (7 days) + `httpOnly`, `SameSite=Lax`, `Secure` (in prod) cookies.
   - Account lockout after 5 failed login attempts (15 min cooldown).
   - Role-Based Access Control (`APPLICANT`, `REVIEWER`, `ADMIN`, `AUDITOR`) enforced on every endpoint.
2. **Upload Hardening:**
   - File type verified by magic bytes (`python-magic`), never trusting client `Content-Type`.
   - 20 MB size limit enforced before storage.
   - Optional ClamAV stream scanning before OCR processing.
   - Files stored in private S3/MinIO buckets; accessed only via 5-minute presigned URLs.
3. **Cryptography & PII Protection:**
   - Sensitive values encrypted at rest using Fernet (`FERNET_KEY` env var).
   - Aadhaar numbers are **never** stored in full; only masked last 4 digits (`XXXX-XXXX-1234`) + salted HMAC-SHA256 for dedup.
4. **HTTP Security Headers:**
   - `X-Content-Type-Options: nosniff`
   - `X-Frame-Options: DENY`
   - `Content-Security-Policy: default-src 'self'; frame-ancestors 'none';`
   - `Referrer-Policy: strict-origin-when-cross-origin`
   - `Strict-Transport-Security` in production.
5. **Tamper-Evident Audit Trail:**
   - Every state-changing action and sensitive access is recorded in `audit_logs` with a SHA-256 hash chaining to `prev_hash`.
   - `/api/v1/audit/verify-chain` and `scripts/verify-audit-chain.py` detect any modification or deletion.

## Threat Model Summary

| Threat | Mitigation |
|---|---|
| Malicious file upload (polyglot/RCE) | Magic-byte check, ClamAV scan, non-executable S3 storage, isolated worker |
| IDOR (Applicant A reads Applicant B's docs) | Ownership check (`doc.uploaded_by == user.id`) on every applicant endpoint |
| Aadhaar PII leak | Immediate masking in extractor; salted HMAC-SHA256 only; never logged |
| Audit log tampering | SHA-256 hash chain + auditor verification endpoint |
| Automated fraud via fake OCR docs | Persistent disclaimer; OCR never sets `SOURCE_VERIFIED`; human review mandatory |
