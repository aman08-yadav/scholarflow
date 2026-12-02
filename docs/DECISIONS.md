# Architecture & Design Decisions

## D001–D010: Initial Design
See initial decisions (Monorepo, Local OCR, Mock Adapters, Hash-Chained Audit Log, Aadhaar Masking, Status Taxonomy, Recommendation Outcomes, Fernet Encryption).

## D011: Migration from Railway + Celery/Redis to Permanent ₹0 Free-Tier Stack
**Date:** 2026-12-01  
**Decision:** Moved from Railway ($5 expiring trial) + Celery/Redis to **Render Free Web Service (Docker)** + **Neon Free Postgres (Prod & Staging branches)** + **PostgreSQL `jobs` Queue (`SELECT ... FOR UPDATE SKIP LOCKED`)** + **Supabase Storage (Free S3)**.  
**Alternatives Considered & Why Rejected:**
- **Hugging Face Spaces Docker:** API returned `402 Payment Required` requiring a PRO subscription for new Docker Spaces.
- **Cloudflare R2:** Required a credit card on file even for $0 free tier (violates zero-card policy).
- **Koyeb Free:** Required a credit card with $29 pre-authorization hold.
- **Railway Post-Trial Free:** Caps at 3 services and $1/mo credit; keeping Celery + Redis + Postgres + MinIO + API would exceed 3 services and 0.5 GB RAM.

## D012: In-Container PostgreSQL Job Queue & Tesseract-Only OCR
**Date:** 2026-12-01  
**Decision:** Implemented durable `jobs` table (`QUEUED`, `PROCESSING`, `DONE`, `FAILED`, `RETRY`) with `SELECT ... FOR UPDATE SKIP LOCKED`, exponential backoff, stuck-job recovery (>180s), and `max_workers=1` Tesseract (`eng+hin+pan`) + OpenCV + Poppler inside the 512 MB Render container.  
**Rationale:** Fits comfortably inside Render's 512 MB RAM ceiling without needing a separate paid worker or Redis broker. PaddleOCR (~1.5 GB model weights) would OOM on 512 MB RAM.

## D013: Open Self-Signup + Isolated Sandbox Mode + Invitation-Only Staff
**Date:** 2026-12-01  
**Decision:** Removed all public demo credentials from UI/docs. Added self-signup with Cloudflare Turnstile + Brevo email verification, an isolated resettable synthetic "Try Demo Mode", and invitation-only onboarding (`staff_invitations`) for Reviewer/Admin/Auditor roles.
