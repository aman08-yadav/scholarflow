# Privacy & DPDP Act 2023 Compliance

1. **Explicit Consent:** Registration and data processing require explicit, versioned consent stored in `consents` (`v1.0-dpdp-2023`, timestamp, IP address).
2. **Data Minimisation & Aadhaar Rules (UIDAI):** Full 12-digit Aadhaar numbers are never stored or displayed. Only `XXXX-XXXX-<last4>` and a salted HMAC-SHA256 hash are retained.
3. **Right to Access & Erasure:**
   - `GET /api/v1/privacy/my-data` exports all personal data, applications, and documents for the user.
   - `POST /api/v1/privacy/deletion-request` logs a formal erasure request tracked in `data_deletion_requests`.
4. **Soft Delete & Retention:** Core tables use `deleted_at` soft-delete timestamps to support retention policies without breaking audit chain references.
