# ScholarFlow — OCR-Based Document Verification & Explainable Scholarship Eligibility Platform

ScholarFlow is a production-grade platform that processes marksheets, identity documents, and income certificates through:

**Upload → Malware Scan → OCR → Classification → Field Extraction (with confidence) → Consistency Checks → Authorised-Source Verification → Configurable Scholarship Rules Engine → Explainable Recommendation → Human-in-the-Loop Review → Hash-Chained Audit Trail**

> **IMPORTANT:** OCR extraction and cross-document consistency checks are **NOT** proof of document authenticity. Only a match against an authorised issuing source yields `SOURCE_VERIFIED`. Automated recommendations (`LIKELY_ELIGIBLE`, `LIKELY_INELIGIBLE`, `NEEDS_REVIEW`) are advisory only; a human reviewer makes the final decision.

## Quick Start (Local Docker)

```bash
cp .env.example .env
# Generate encryption keys and set SECRET_KEY, JWT_SECRET_KEY, FERNET_KEY, AADHAAR_HMAC_SALT
docker compose up --build -d
./scripts/init-db.sh
```

- **Frontend:** http://localhost:3000
- **Backend API & OpenAPI Docs:** http://localhost:8000/docs
- **MinIO Console:** http://localhost:9001 (`minioadmin` / `minioadmin`)
- **Celery Flower:** http://localhost:5555

## Demo Accounts

Demo account passwords are provisioned via environment variables (`DEMO_ADMIN_PASSWORD`, `DEMO_REVIEWER_PASSWORD`, `DEMO_AUDITOR_PASSWORD`, `DEMO_APPLICANT_PASSWORD`) and are never stored in source control. Staff accounts (`ADMIN`, `REVIEWER`, `AUDITOR`) are flagged `must_change_password=true` on first login.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Design Decisions](docs/DECISIONS.md)
- [Security & Threat Model](docs/SECURITY.md)
- [Privacy & DPDP Act 2023](docs/PRIVACY.md)
- [Rule DSL Reference](docs/RULE_DSL.md)
- [Verification Providers](docs/VERIFICATION_PROVIDERS.md)
- [Operations Runbook](docs/RUNBOOK.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
