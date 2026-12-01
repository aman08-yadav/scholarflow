# Architecture & Design Decisions

## Decision Log

### D001: Monorepo Structure
**Date:** 2026-11-30  
**Decision:** Single repo with `backend/` (FastAPI) and `frontend/` (Next.js) directories.  
**Rationale:** Simplifies CI/CD, atomic commits across stack, easier local dev. At this scale, separate repos add friction without benefit.

### D002: Local OCR as Default
**Date:** 2026-11-30  
**Decision:** PaddleOCR + Tesseract as default OCR engines, with cloud OCR (Google Document AI, AWS Textract) as optional adapters enabled by env var.  
**Rationale:** No external API keys needed to start. PaddleOCR provides good accuracy for Indic scripts. Cloud adapters available for production upgrade.

### D003: Mock Adapters for External Services
**Date:** 2026-11-30  
**Decision:** All external services (DigiLocker, email, SMS, board APIs) have mock adapters that are clearly labelled "SIMULATED" in the UI.  
**Rationale:** System must work end-to-end without real government API credentials. Real adapters can be swapped in via env vars without code changes.

### D004: Hash-Chained Audit Log
**Date:** 2026-11-30  
**Decision:** Append-only audit log with SHA-256 hash chain (each entry includes hash of previous entry).  
**Rationale:** Provides tamper evidence. Integrity can be verified by recomputing chain. Combined with DB triggers to prevent UPDATE/DELETE.

### D005: Aadhaar Handling
**Date:** 2026-11-30  
**Decision:** Never store full Aadhaar number. Store only masked last 4 digits + salted HMAC-SHA256 hash for dedup. Never display full number in UI or logs.  
**Rationale:** UIDAI regulations and DPDP Act 2023 compliance. Hash allows dedup without exposing PII.

### D006: Document Status Taxonomy
**Date:** 2026-11-30  
**Decision:** Use explicit statuses: `EXTRACTED`, `CONSISTENT`, `INCONSISTENT`, `SOURCE_VERIFIED`, `SOURCE_MISMATCH`, `SOURCE_UNAVAILABLE`, `NEEDS_HUMAN_REVIEW`. Never use "genuine" or "verified" based on OCR alone.  
**Rationale:** OCR and consistency checks are NOT proof of authenticity. Only authorised source verification yields `SOURCE_VERIFIED`.

### D007: Recommendation Outcomes
**Date:** 2026-11-30  
**Decision:** Machine outputs are `LIKELY_ELIGIBLE`, `LIKELY_INELIGIBLE`, `NEEDS_REVIEW` — never "approved" or "rejected".  
**Rationale:** Human-in-the-loop principle. System recommends; human reviewer decides.

### D008: Application-Level Encryption
**Date:** 2026-11-30  
**Decision:** Sensitive columns (ID numbers, income values) encrypted at application level using Fernet (AES-128-CBC) with key from env var.  
**Rationale:** Defense in depth beyond TLS and disk encryption. Key rotation supported.

### D009: Celery + Redis for Async Jobs
**Date:** 2026-11-30  
**Decision:** Celery with Redis broker for async OCR/processing pipeline.  
**Rationale:** Mature, well-supported, good monitoring (Flower), retry/backoff built-in. RQ considered but Celery has better production tooling.

### D010: MinIO for Local S3-Compatible Storage
**Date:** 2026-11-30  
**Decision:** MinIO in Docker for local development, real S3/R2 in production via same interface.  
**Rationale:** Same S3 API, no code changes needed for production. Free, runs locally.
