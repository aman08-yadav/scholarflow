# Verification Providers & DigiLocker Partner Onboarding Checklist

## Current Providers
1. **`mock_provider` (`MockVerificationProvider`):** Active for demonstration. Always returns `is_simulated=True` and `"SIMULATED – not a real verification"`.
2. **`qr_verifier` (`QRSignatureVerifier`):** Validates cryptographic HMAC-SHA256 signed test QR codes (`SFQR1.<payload>.<sig>`). External government/board QR codes require issuer public keys.
3. **`digilocker` (`DigiLockerProvider`):** Returns `SOURCE_UNAVAILABLE` until government partner credentials are configured.

## Step-by-Step Checklist for Human Owner: Applying for DigiLocker Partner Access
Only a registered legal entity / government scholarship body can complete DigiLocker partner onboarding:
- [ ] **1. Entity Registration:** Obtain official organisation registration documents (Trust/Society/Govt Dept/Institution letter, PAN, GST/CIN if applicable) and an official `.gov.in` / `.edu.in` / `.org` domain.
- [ ] **2. Register on API Setu / DigiLocker Partners Portal:** Visit **https://partners.digitallocker.gov.in/** (or **https://apisetu.gov.in/**) and submit a Requester (Pull/Verify) application.
- [ ] **3. Define Use Case & DPDP Consent Flow:** Document the scholarship verification purpose, data minimisation (masked Aadhaar), and explicit user consent screen.
- [ ] **4. Complete Security Audit (CERT-In):** Government production APIs typically require a CERT-In empanelled security audit certificate before production credentials are issued.
- [ ] **5. Sandbox Testing & Production Keys:** Once approved, set `DIGILOCKER_CLIENT_ID`, `DIGILOCKER_CLIENT_SECRET`, and `DIGILOCKER_REDIRECT_URI` in Render environment variables and switch `VERIFICATION_PROVIDER=digilocker`.
