# ScholarFlow Architecture

## High-Level System Diagram

```mermaid
flowchart LR
    U[Applicant / Reviewer / Admin / Auditor] --> FE[Next.js 15 App Router]
    FE -->|HTTPS + JWT / Cookies| API[FastAPI Backend]
    API --> PG[(PostgreSQL 16)]
    API --> S3[(MinIO / S3 Bucket)]
    API --> RD[(Redis Broker & Cache)]
    RD --> CW[Celery Worker]
    CW --> AV[ClamAV Antivirus]
    CW --> OCR[OCR Provider: PaddleOCR / Tesseract / Cloud]
    CW --> S3
    CW --> PG
    API --> VP[Verification Providers: Mock / DigiLocker / QR]
```

## Processing Pipeline

1. **Intake & Upload:** Magic-byte MIME verification (`python-magic`), 20 MB size cap, SHA-256 deduplication, private S3 upload.
2. **Async Worker (Celery):** ClamAV malware scan → OpenCV preprocessing (denoise, deskew, adaptive binarize) → quality scoring → OCR → Keyword/layout classification → Regex/template field extraction.
3. **Consistency Checks:** Fuzzy name matching (`rapidfuzz`), DOB comparison, guardian matching, Aadhaar Verhoeff checksum, PAN format, marksheet arithmetic.
4. **Authorised-Source Verification:** Pluggable `BaseVerificationProvider` (`MockVerificationProvider` clearly marked `SIMULATED`, `DigiLockerProvider`, `QRSignatureVerifier`).
5. **Rules Engine & Explainability:** Versioned JSON DSL evaluated rule-by-rule with `PASS`/`FAIL`/`UNKNOWN` propagation and downloadable PDF/HTML report.
6. **Human-in-the-Loop & Audit:** Reviewer queue with mandatory reasoning, optional four-eyes confirmation, and append-only SHA-256 hash-chained `audit_logs`.
