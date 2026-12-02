# Known Limitations & Honest Separation

## (A) What Works For Real Now
- Open self-signup with Cloudflare Turnstile bot protection, Brevo email verification, password reset, and isolated sandbox "Try Demo Mode".
- Real file uploads to private **Supabase S3** bucket (`scholarflow-documents`) with magic-byte sniffing, 5 MB / 10-page caps, decompression bomb protection, per-user quotas (15/day, 50 MB), and 5-minute signed preview URLs.
- Real durable **PostgreSQL job queue** (`SELECT ... FOR UPDATE SKIP LOCKED`, exponential backoff retries, stuck-job recovery) processed by an in-container worker running **OpenCV preprocessing + Tesseract OCR (`eng+hin+pan`) + Poppler**.
- Hybrid keyword/layout classification, regex field extraction with per-field confidence + bounding boxes, side-by-side correction UI (audit-logged).
- Cross-document consistency checks (fuzzy name matching, DOB/date sanity, Aadhaar Verhoeff checksum, PAN pattern, arithmetic).
- Versioned JSON scholarship rules engine (`PASS`/`FAIL`/`UNKNOWN`) with explainable PDF/HTML report, reviewer queue + mandatory reason + four-eyes option, appeal flow, in-app + email notifications, DPDP-aligned export & real file deletion, and SHA-256 hash-chained audit logs.
- Separate **Staging** environment (Render + Neon `staging` branch), Sentry PII-scrubbed error tracking, UptimeRobot 5-min monitoring + public status page, and daily encrypted `pg_dump` backups.

## (B) What Is Still Simulated
- **Authorised-Source Verification (`MockVerificationProvider`):** Marked **`SIMULATED – not a real verification`** in API responses and UI. No live connection to DigiLocker, CBSE/State Boards, or State e-District portals exists because those require institutional government partner onboarding.
- **SMS Notifications:** Disabled adapter (`SMS_PROVIDER=disabled`), as free SMS requires paid carrier/DLT registration in India.

## (C) Free-Tier Public Launch Limits & User Impact
- **Cold Starts:** Render Free spins down after 15 min inactivity (wakes in ~45–60s; frontend shows an auto-retrying wake banner).
- **RAM / Concurrency:** 512 MB RAM limits OCR worker concurrency to 1 job at a time and caps uploads to 5 MB / 10 PDF pages; PaddleOCR is disabled in favor of lighter Tesseract.
- **No SLA / Ephemeral Local Disk:** No uptime SLA on ₹0 free tiers; files persist in Supabase S3 (1 GB total cap, auto-deleted after 30 days) and database backups run daily to S3.
- **Legal Notice:** Privacy Policy and Terms of Use are drafts pending formal legal/DPDP review.
