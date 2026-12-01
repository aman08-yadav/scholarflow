# Verification Providers Guide

All verification providers implement `BaseVerificationProvider` (`backend/app/providers/verification/provider.py`).

## Current Providers
1. **`mock_provider` (`MockVerificationProvider`):** Active by default for local dev & demo. Always sets `is_simulated=True` and returns the `"SIMULATED – not a real verification"` disclaimer.
2. **`digilocker` (`DigiLockerProvider`):** Requires MeitY/NHA partner onboarding (`DIGILOCKER_CLIENT_ID`, `DIGILOCKER_CLIENT_SECRET`, `DIGILOCKER_REDIRECT_URI`). Without credentials, returns `SOURCE_UNAVAILABLE`.
3. **`QRSignatureVerifier`:** Scaffolded for issuer-signed QR codes and PDF digital signatures; requires issuer public keys / trusted CA certificates.

## Plugging Real Credentials
Set environment variables in `.env` and restart the API + Celery worker:
```env
VERIFICATION_PROVIDER=digilocker
DIGILOCKER_CLIENT_ID=...
DIGILOCKER_CLIENT_SECRET=...
DIGILOCKER_REDIRECT_URI=https://your-domain.com/api/v1/auth/digilocker/callback
```
