"""Unit tests for Classification, Field Extraction, Consistency Checks, Rules Engine, and Audit Chain."""

import pytest

from app.services.audit_service import InMemoryAuditService
from app.services.classification_service import DocumentClassifier, DocumentType
from app.services.consistency_service import (
    ArithmeticChecker,
    CheckStatus,
    ConsistencyCheckService,
    DateValidator,
    FormatValidator,
    FuzzyNameMatcher,
)
from app.services.extraction_service import FieldExtractionService
from app.services.rules_engine import (
    EvaluationOutcome,
    RuleResult,
    SAMPLE_RULE_SET,
    ScholarshipRulesEngine,
)


def test_classification_marksheet():
    classifier = DocumentClassifier()
    text = "CENTRAL BOARD OF SECONDARY EDUCATION\nMARK SHEET\nRoll No: 1234567\nTotal Marks: 450\nPercentage: 90%"
    out = classifier.classify(text)
    assert out.primary.document_type == DocumentType.MARKSHEET
    assert out.primary.confidence >= 0.7


def test_classification_aadhaar_and_masking():
    classifier = DocumentClassifier()
    extractor = FieldExtractionService()
    text = "Unique Identification Authority of India\nAadhaar\nName: Rajesh Kumar\nDOB: 15/08/2004\n1234 5678 9012"
    cls = classifier.classify(text)
    assert cls.primary.document_type == DocumentType.AADHAAR

    ext = extractor.extract(text, DocumentType.AADHAAR)
    aadhaar_field = ext.get_field("aadhaar_number_masked")
    assert aadhaar_field is not None
    assert aadhaar_field.value == "XXXX-XXXX-9012"
    assert "1234" not in aadhaar_field.value


def test_classification_income_certificate():
    classifier = DocumentClassifier()
    extractor = FieldExtractionService()
    text = (
        "OFFICE OF THE TEHSILDAR\nINCOME CERTIFICATE\nCertificate Number: INC/2026/0042\n"
        "Name of Applicant: Priya Sharma\nAnnual Family Income: Rs. 1,80,000\nDate of Issue: 10/05/2026"
    )
    cls = classifier.classify(text)
    assert cls.primary.document_type == DocumentType.INCOME_CERTIFICATE

    ext = extractor.extract(text, DocumentType.INCOME_CERTIFICATE)
    income = ext.get_field("annual_income")
    assert income is not None
    assert income.value == "180000"


def test_fuzzy_name_matching():
    status, score, _ = FuzzyNameMatcher.compare("Rajesh Kumar Sharma", "Sharma Rajesh Kumar")
    assert status == CheckStatus.PASS
    assert score >= 0.85

    status_init, _, _ = FuzzyNameMatcher.compare("R. Kumar", "Rajesh Kumar")
    assert status_init in (CheckStatus.PASS, CheckStatus.INCONCLUSIVE)

    status_fail, _, _ = FuzzyNameMatcher.compare("Rajesh Kumar", "Sunita Devi")
    assert status_fail == CheckStatus.FAIL


def test_format_validators():
    # PAN validation
    pan_ok, _ = FormatValidator.validate_pan("ABCDE1234F")
    assert pan_ok == CheckStatus.PASS
    pan_bad, _ = FormatValidator.validate_pan("12345")
    assert pan_bad == CheckStatus.FAIL

    # Aadhaar Verhoeff: 234123412346 is valid Verhoeff (or test invalid starting digit 0/1)
    aadhaar_bad, _ = FormatValidator.validate_aadhaar("012345678901")
    assert aadhaar_bad == CheckStatus.FAIL


def test_arithmetic_checker():
    subjects = [{"marks_obtained": 85}, {"marks_obtained": 90}, {"marks_obtained": 75}]
    status, _ = ArithmeticChecker.check_marks_total(subjects, 250)
    assert status == CheckStatus.PASS

    bad_status, _ = ArithmeticChecker.check_marks_total(subjects, 300)
    assert bad_status == CheckStatus.FAIL


def test_consistency_service_cross_doc():
    service = ConsistencyCheckService()
    docs = [
        {"id": "doc-1", "type": "MARKSHEET", "fields": {"student_name": "Amanpreet Kaur", "date_of_birth": "12/04/2005"}},
        {"id": "doc-2", "type": "AADHAAR", "fields": {"name": "Amanpreet Kaur", "date_of_birth": "12/04/2005", "aadhaar_number_masked": "XXXX-XXXX-4321"}},
    ]
    results = service.run_all_checks(docs)
    assert len(results) >= 2
    assert all(r.status == CheckStatus.PASS for r in results)


def test_rules_engine_eligible_and_ineligible_and_unknown():
    engine = ScholarshipRulesEngine()
    docs = [
        {"id": "d1", "type": "MARKSHEET", "fields": {}},
        {"id": "d2", "type": "INCOME_CERTIFICATE", "fields": {"issue_date": "01/06/2026"}},
        {"id": "d3", "type": "AADHAAR", "fields": {}},
    ]

    # Eligible
    eligible_data = {
        "extracted_fields": {
            "annual_income": {"value": 180000, "source_document": "d2", "confidence": 0.95},
            "percentage_cgpa": {"value": 78.5, "source_document": "d1", "confidence": 0.92},
            "age": {"value": 20, "source_document": "d3", "confidence": 0.9},
        }
    }
    res_ok = engine.evaluate(SAMPLE_RULE_SET, eligible_data, docs)
    assert res_ok.outcome == EvaluationOutcome.LIKELY_ELIGIBLE

    # Ineligible (income too high)
    ineligible_data = {
        "extracted_fields": {
            "annual_income": {"value": 500000, "source_document": "d2", "confidence": 0.95},
            "percentage_cgpa": {"value": 78.5, "source_document": "d1", "confidence": 0.92},
            "age": {"value": 20, "source_document": "d3", "confidence": 0.9},
        }
    }
    res_fail = engine.evaluate(SAMPLE_RULE_SET, ineligible_data, docs)
    assert res_fail.outcome == EvaluationOutcome.LIKELY_INELIGIBLE

    # Unknown propagation -> NEEDS_REVIEW
    unknown_data = {"extracted_fields": {}}
    res_unk = engine.evaluate(SAMPLE_RULE_SET, unknown_data, docs)
    assert res_unk.outcome == EvaluationOutcome.NEEDS_REVIEW
    assert any(r.result == RuleResult.UNKNOWN for r in res_unk.rule_results)


def test_audit_chain_tamper_detection():
    audit = InMemoryAuditService()
    audit.log("USER_LOGIN", "user", "u1", user_id="u1")
    audit.log("DOCUMENT_UPLOADED", "document", "d1", user_id="u1", after={"filename": "marksheet.pdf"})
    audit.log("APPLICATION_EVALUATED", "evaluation", "e1", user_id="u1", after={"outcome": "LIKELY_ELIGIBLE"})

    valid_report = audit.verify_chain()
    assert valid_report["valid"] is True
    assert valid_report["entries_checked"] == 3

    # Tamper with entry 1
    audit._entries[1].after = {"filename": "tampered.pdf"}
    tampered_report = audit.verify_chain()
    assert tampered_report["valid"] is False
    assert len(tampered_report["errors"]) >= 1


def test_marksheet_percentage_variants_and_qr_detection():
    import cv2
    import numpy as np
    import qrcode
    from PIL import Image

    from app.providers.ocr.provider import ImagePreprocessor
    from app.tasks.pg_worker import _extract_qr_payload

    extractor = FieldExtractionService()
    ext = extractor.extract("MARK SHEET\nStudent Name: Asha\nOverall: 82.5%\nResult: PASS", DocumentType.MARKSHEET)
    pct = ext.get_field("percentage_cgpa")
    assert pct is not None and pct.value == "82.5"

    img = Image.new("RGB", (900, 900), "white")
    long_tok = "SFQR1." + ("eyJuYW1lIjoiS2F2aXRhIFZlcm1hIn0." * 3) + "sig123"
    qr_img = qrcode.make(long_tok).resize((350, 350)).convert("RGB")
    img.paste(qr_img, (250, 300))
    nparr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    assert _extract_qr_payload(nparr) == long_tok

    small = np.full((300, 600, 3), 255, dtype=np.uint8)
    small[100:120, 100:200] = 0
    prep = ImagePreprocessor.preprocess(small)
    assert prep.shape[1] >= 1200
