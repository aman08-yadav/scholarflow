# Known Limitations

1. **Government & Issuer APIs Are Simulated:** Real DigiLocker, CBSE/State Board, and e-District income certificate APIs require institutional onboarding and legal agreements. In this build, `MockVerificationProvider` is used by default and explicitly labelled `SIMULATED`.
2. **QR / PDF Digital Signature Verification:** Requires issuer-specific public keys and trusted government CA certificates; currently returns `SOURCE_UNAVAILABLE` until keys are provisioned.
3. **OCR Accuracy on Low-Quality / Handwritten / Indic Documents:** Local Tesseract/PaddleOCR accuracy degrades on heavy blur, skew, or handwritten entries. Low-confidence fields (<70%) are flagged for human correction.
4. **Email / SMS Delivery:** Uses console-logging mock adapters (`EMAIL_PROVIDER=console`, `SMS_PROVIDER=console`) until SendGrid/Resend/Twilio keys are configured.
5. **Legal & DPDP Sign-Off:** Production deployment with real applicant PII requires formal DPO/legal review of retention periods, consent text, and grievance redressal workflows.
