"""Integration test for the full verification provider + extraction + consistency + rules pipeline."""

import pytest

from app.providers.verification.provider import (
    VerificationStatus,
    create_verification_registry,
)
from app.services.classification_service import DocumentClassifier, DocumentType
from app.services.consistency_service import CheckStatus, ConsistencyCheckService
from app.services.extraction_service import FieldExtractionService
from app.services.rules_engine import EvaluationOutcome, SAMPLE_RULE_SET, ScholarshipRulesEngine


@pytest.mark.asyncio
async def test_end_to_end_pipeline_with_mock_provider():
    marksheet_text = (
        "STATE BOARD OF EDUCATION\nMARK SHEET\nStudent Name: Kavita Verma\n"
        "Roll No: SB202699\nPercentage: 82%\nResult: PASS"
    )
    income_text = (
        "REVENUE DEPARTMENT\nINCOME CERTIFICATE\nName of Applicant: Kavita Verma\n"
        "Annual Family Income: Rs. 150000\nDate of Issue: 01/08/2026"
    )
    aadhaar_text = (
        "UIDAI\nAadhaar\nName: Kavita Verma\nDOB: 10/05/2005\n1234 5678 9012"
    )

    classifier = DocumentClassifier()
    extractor = FieldExtractionService()

    docs_for_checks = []
    extracted_fields_map = {}

    for idx, raw_text in enumerate([marksheet_text, income_text, aadhaar_text]):
        cls = classifier.classify(raw_text)
        ext = extractor.extract(raw_text, cls.primary.document_type)
        field_dict = {f.field_name: f.value for f in ext.fields}
        doc_id = f"doc-{idx}"
        docs_for_checks.append({"id": doc_id, "type": cls.primary.document_type.value, "fields": field_dict})
        for f in ext.fields:
            extracted_fields_map[f.field_name] = {
                "value": f.value,
                "source_document": doc_id,
                "confidence": f.confidence,
                "verification_status": "EXTRACTED",
            }

    # Add age derived from DOB for rule evaluation
    extracted_fields_map["age"] = {"value": 21, "source_document": "doc-2", "confidence": 0.9, "verification_status": "EXTRACTED"}

    # Consistency checks
    consistency = ConsistencyCheckService()
    checks = consistency.run_all_checks(docs_for_checks)
    name_checks = [c for c in checks if c.check_type.value == "NAME_MATCH"]
    assert len(name_checks) >= 1
    assert all(c.status == CheckStatus.PASS for c in name_checks)

    # Verification provider (Mock + DigiLocker unconfigured)
    registry = create_verification_registry()
    mock = registry.get_provider("mock_provider")
    assert mock is not None
    ver_res = await mock.verify_document(DocumentType.INCOME_CERTIFICATE.value, docs_for_checks[1]["fields"], "doc-1")
    assert ver_res.status == VerificationStatus.SOURCE_VERIFIED
    assert ver_res.is_simulated is True

    digilocker = registry.get_provider("digilocker")
    assert digilocker is not None
    dl_res = await digilocker.verify_document(DocumentType.AADHAAR.value, docs_for_checks[2]["fields"], "doc-2")
    assert dl_res.status == VerificationStatus.SOURCE_UNAVAILABLE

    # Rules evaluation
    engine = ScholarshipRulesEngine()
    eval_res = engine.evaluate(SAMPLE_RULE_SET, {"extracted_fields": extracted_fields_map}, docs_for_checks)
    assert eval_res.outcome == EvaluationOutcome.LIKELY_ELIGIBLE
