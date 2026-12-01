"""
Scholarship Rules Engine.
Configurable, versioned rule sets stored as JSON DSL.
Supports: income ceiling, min percentage, category, age, course, required docs,
AND/OR/NOT groups, UNKNOWN handling, priority/weights.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class RuleResult(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class EvaluationOutcome(str, Enum):
    LIKELY_ELIGIBLE = "LIKELY_ELIGIBLE"
    LIKELY_INELIGIBLE = "LIKELY_INELIGIBLE"
    NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class RuleEvaluation:
    """Result of evaluating a single rule."""
    rule_name: str
    rule_description: str
    threshold: str
    applicant_value: str
    source_document: str | None
    field_confidence: float | None
    verification_status: str | None
    result: RuleResult
    reason: str
    weight: float = 1.0

    def to_dict(self) -> dict:
        return {
            "rule_name": self.rule_name,
            "rule_description": self.rule_description,
            "threshold": self.threshold,
            "applicant_value": self.applicant_value,
            "source_document": self.source_document,
            "field_confidence": self.field_confidence,
            "verification_status": self.verification_status,
            "result": self.result.value,
            "reason": self.reason,
            "weight": self.weight,
        }


@dataclass
class EvaluationResult:
    """Full evaluation result with explainability."""
    outcome: EvaluationOutcome
    rule_results: list[RuleEvaluation]
    summary: str
    what_would_change: list[str]
    unresolved_verifications: list[str]
    rule_set_version: int | None = None
    evaluated_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "outcome": self.outcome.value,
            "rule_results": [r.to_dict() for r in self.rule_results],
            "summary": self.summary,
            "what_would_change": self.what_would_change,
            "unresolved_verifications": self.unresolved_verifications,
            "rule_set_version": self.rule_set_version,
            "evaluated_at": self.evaluated_at.isoformat(),
        }


# --- Rule DSL Schema ---
# Example rule set JSON:
# {
#   "version": 1,
#   "name": "Post-Matric Scholarship SC/ST 2024-25",
#   "rules": [
#     {"name": "income_ceiling", "type": "max_value", "field": "annual_income", "threshold": 250000, "description": "Family income ≤ ₹2,50,000", "weight": 1.0},
#     {"name": "min_percentage", "type": "min_value", "field": "percentage_cgpa", "threshold": 40, "description": "Minimum 40% marks", "weight": 1.0},
#     {"name": "age_range", "type": "range", "field": "age", "min": 16, "max": 35, "description": "Age between 16 and 35", "weight": 0.8},
#     {"name": "required_docs", "type": "required_documents", "documents": ["MARKSHEET", "INCOME_CERTIFICATE", "AADHAAR"], "description": "Required documents uploaded"},
#     {"name": "category", "type": "in_list", "field": "category", "values": ["SC", "ST"], "description": "Category must be SC or ST", "weight": 1.0},
#     {"name": "course_level", "type": "in_list", "field": "course_level", "values": ["POST_MATRIC", "UNDERGRADUATE", "POSTGRADUATE"], "description": "Post-matric level course"},
#     {"name": "document_validity", "type": "document_validity", "max_age_months": 12, "document_type": "INCOME_CERTIFICATE", "description": "Income certificate issued within 12 months"},
#     {"name": "composite_check", "type": "group", "operator": "AND", "rules": [...], "description": "All basic criteria must be met"}
#   ]
# }


class RuleEvaluator:
    """Evaluate a single rule against applicant data."""

    def evaluate(self, rule: dict, applicant_data: dict, documents: list[dict]) -> RuleEvaluation:
        rule_type = rule.get("type", "")
        rule_name = rule.get("name", "unnamed")
        description = rule.get("description", "")
        weight = rule.get("weight", 1.0)

        try:
            if rule_type == "max_value":
                return self._eval_max_value(rule, applicant_data, rule_name, description, weight)
            elif rule_type == "min_value":
                return self._eval_min_value(rule, applicant_data, rule_name, description, weight)
            elif rule_type == "range":
                return self._eval_range(rule, applicant_data, rule_name, description, weight)
            elif rule_type == "in_list":
                return self._eval_in_list(rule, applicant_data, rule_name, description, weight)
            elif rule_type == "required_documents":
                return self._eval_required_docs(rule, documents, rule_name, description, weight)
            elif rule_type == "document_validity":
                return self._eval_doc_validity(rule, documents, rule_name, description, weight)
            elif rule_type == "not_empty":
                return self._eval_not_empty(rule, applicant_data, rule_name, description, weight)
            elif rule_type == "regex_match":
                return self._eval_regex(rule, applicant_data, rule_name, description, weight)
            elif rule_type == "group":
                return self._eval_group(rule, applicant_data, documents, rule_name, description, weight)
            else:
                return RuleEvaluation(
                    rule_name=rule_name, rule_description=description,
                    threshold="N/A", applicant_value="N/A",
                    source_document=None, field_confidence=None, verification_status=None,
                    result=RuleResult.UNKNOWN,
                    reason=f"Unknown rule type: {rule_type}",
                    weight=weight,
                )
        except Exception as e:
            return RuleEvaluation(
                rule_name=rule_name, rule_description=description,
                threshold="N/A", applicant_value="N/A",
                source_document=None, field_confidence=None, verification_status=None,
                result=RuleResult.UNKNOWN,
                reason=f"Error evaluating rule: {str(e)}",
                weight=weight,
            )

    def _get_field_value(self, applicant_data: dict, field_name: str) -> tuple[Any, str | None, float | None, str | None]:
        """Get field value, source doc, confidence, and verification status."""
        fields = applicant_data.get("extracted_fields", {})
        field_data = fields.get(field_name)

        if field_data is None:
            return None, None, None, None

        if isinstance(field_data, dict):
            return (
                field_data.get("value"),
                field_data.get("source_document"),
                field_data.get("confidence"),
                field_data.get("verification_status"),
            )
        return field_data, None, None, None

    def _eval_max_value(self, rule: dict, data: dict, name: str, desc: str, weight: float) -> RuleEvaluation:
        field_name = rule["field"]
        threshold = rule["threshold"]
        value, src_doc, confidence, ver_status = self._get_field_value(data, field_name)

        if value is None:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"≤ {threshold}", applicant_value="NOT PROVIDED",
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN,
                reason=f"Field '{field_name}' not found in applicant data",
                weight=weight,
            )

        try:
            numeric_value = float(str(value).replace(",", "").replace("₹", "").strip())
        except (ValueError, TypeError):
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"≤ {threshold}", applicant_value=str(value),
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN,
                reason=f"Cannot parse '{value}' as a number",
                weight=weight,
            )

        if numeric_value <= threshold:
            result = RuleResult.PASS
            reason = f"{field_name} = {numeric_value} is within the maximum of {threshold}"
        else:
            result = RuleResult.FAIL
            reason = f"{field_name} = {numeric_value} exceeds the maximum of {threshold}"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"≤ {threshold}", applicant_value=str(numeric_value),
            source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
            result=result, reason=reason, weight=weight,
        )

    def _eval_min_value(self, rule: dict, data: dict, name: str, desc: str, weight: float) -> RuleEvaluation:
        field_name = rule["field"]
        threshold = rule["threshold"]
        value, src_doc, confidence, ver_status = self._get_field_value(data, field_name)

        if value is None:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"≥ {threshold}", applicant_value="NOT PROVIDED",
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN,
                reason=f"Field '{field_name}' not found in applicant data",
                weight=weight,
            )

        try:
            numeric_value = float(str(value).replace(",", "").replace("%", "").strip())
        except (ValueError, TypeError):
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"≥ {threshold}", applicant_value=str(value),
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN,
                reason=f"Cannot parse '{value}' as a number",
                weight=weight,
            )

        if numeric_value >= threshold:
            result = RuleResult.PASS
            reason = f"{field_name} = {numeric_value} meets the minimum of {threshold}"
        else:
            result = RuleResult.FAIL
            reason = f"{field_name} = {numeric_value} is below the minimum of {threshold}"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"≥ {threshold}", applicant_value=str(numeric_value),
            source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
            result=result, reason=reason, weight=weight,
        )

    def _eval_range(self, rule: dict, data: dict, name: str, desc: str, weight: float) -> RuleEvaluation:
        field_name = rule["field"]
        min_val = rule.get("min", float("-inf"))
        max_val = rule.get("max", float("inf"))
        value, src_doc, confidence, ver_status = self._get_field_value(data, field_name)

        if value is None:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"{min_val} – {max_val}", applicant_value="NOT PROVIDED",
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN,
                reason=f"Field '{field_name}' not found",
                weight=weight,
            )

        try:
            numeric_value = float(str(value).replace(",", "").strip())
        except (ValueError, TypeError):
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"{min_val} – {max_val}", applicant_value=str(value),
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN,
                reason=f"Cannot parse '{value}' as a number",
                weight=weight,
            )

        if min_val <= numeric_value <= max_val:
            result = RuleResult.PASS
            reason = f"{field_name} = {numeric_value} is within range [{min_val}, {max_val}]"
        else:
            result = RuleResult.FAIL
            reason = f"{field_name} = {numeric_value} is outside range [{min_val}, {max_val}]"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"{min_val} – {max_val}", applicant_value=str(numeric_value),
            source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
            result=result, reason=reason, weight=weight,
        )

    def _eval_in_list(self, rule: dict, data: dict, name: str, desc: str, weight: float) -> RuleEvaluation:
        field_name = rule["field"]
        allowed = rule.get("values", [])
        value, src_doc, confidence, ver_status = self._get_field_value(data, field_name)

        if value is None:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"one of {allowed}", applicant_value="NOT PROVIDED",
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN, reason=f"Field '{field_name}' not found",
                weight=weight,
            )

        str_value = str(value).strip().upper()
        allowed_upper = [str(v).strip().upper() for v in allowed]

        if str_value in allowed_upper:
            result = RuleResult.PASS
            reason = f"{field_name} = '{value}' is in the allowed list"
        else:
            result = RuleResult.FAIL
            reason = f"{field_name} = '{value}' is not in {allowed}"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"one of {allowed}", applicant_value=str(value),
            source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
            result=result, reason=reason, weight=weight,
        )

    def _eval_required_docs(self, rule: dict, documents: list[dict], name: str, desc: str, weight: float) -> RuleEvaluation:
        required = rule.get("documents", [])
        present_types = {doc.get("type", "").upper() for doc in documents}
        missing = [r for r in required if r.upper() not in present_types]

        if not missing:
            result = RuleResult.PASS
            reason = "All required documents are present"
            applicant_value = f"All {len(required)} documents uploaded"
        else:
            result = RuleResult.FAIL
            reason = f"Missing documents: {', '.join(missing)}"
            applicant_value = f"Missing: {', '.join(missing)}"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"Required: {', '.join(required)}", applicant_value=applicant_value,
            source_document=None, field_confidence=None, verification_status=None,
            result=result, reason=reason, weight=weight,
        )

    def _eval_doc_validity(self, rule: dict, documents: list[dict], name: str, desc: str, weight: float) -> RuleEvaluation:
        max_age_months = rule.get("max_age_months", 12)
        doc_type = rule.get("document_type", "").upper()

        matching_docs = [d for d in documents if d.get("type", "").upper() == doc_type]
        if not matching_docs:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"Issued within {max_age_months} months", applicant_value="Document not found",
                source_document=None, field_confidence=None, verification_status=None,
                result=RuleResult.UNKNOWN, reason=f"No {doc_type} document found",
                weight=weight,
            )

        doc = matching_docs[0]
        issue_date_str = doc.get("fields", {}).get("issue_date")
        if not issue_date_str:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"Issued within {max_age_months} months", applicant_value="Issue date not extracted",
                source_document=doc.get("id"), field_confidence=None, verification_status=None,
                result=RuleResult.UNKNOWN, reason="Issue date could not be extracted from document",
                weight=weight,
            )

        from app.services.consistency_service import DateValidator
        issue_date = DateValidator.parse_date(issue_date_str)
        if not issue_date:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"Issued within {max_age_months} months", applicant_value=issue_date_str,
                source_document=doc.get("id"), field_confidence=None, verification_status=None,
                result=RuleResult.UNKNOWN, reason=f"Could not parse issue date: {issue_date_str}",
                weight=weight,
            )

        age_days = (datetime.utcnow() - issue_date).days
        age_months = age_days / 30.44

        if age_months <= max_age_months:
            result = RuleResult.PASS
            reason = f"Document issued {age_months:.0f} months ago (within {max_age_months} month limit)"
        else:
            result = RuleResult.FAIL
            reason = f"Document issued {age_months:.0f} months ago (exceeds {max_age_months} month limit)"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"Issued within {max_age_months} months",
            applicant_value=f"Issued: {issue_date_str} ({age_months:.0f} months ago)",
            source_document=doc.get("id"), field_confidence=None, verification_status=None,
            result=result, reason=reason, weight=weight,
        )

    def _eval_not_empty(self, rule: dict, data: dict, name: str, desc: str, weight: float) -> RuleEvaluation:
        field_name = rule["field"]
        value, src_doc, confidence, ver_status = self._get_field_value(data, field_name)

        if value and str(value).strip():
            result = RuleResult.PASS
            reason = f"Field '{field_name}' has a value"
        else:
            result = RuleResult.FAIL
            reason = f"Field '{field_name}' is empty or missing"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold="Must not be empty", applicant_value=str(value) if value else "EMPTY",
            source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
            result=result, reason=reason, weight=weight,
        )

    def _eval_regex(self, rule: dict, data: dict, name: str, desc: str, weight: float) -> RuleEvaluation:
        import re
        field_name = rule["field"]
        pattern = rule.get("pattern", "")
        value, src_doc, confidence, ver_status = self._get_field_value(data, field_name)

        if value is None:
            return RuleEvaluation(
                rule_name=name, rule_description=desc,
                threshold=f"Matches {pattern}", applicant_value="NOT PROVIDED",
                source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
                result=RuleResult.UNKNOWN, reason=f"Field '{field_name}' not found",
                weight=weight,
            )

        if re.match(pattern, str(value)):
            result = RuleResult.PASS
            reason = f"Value matches pattern"
        else:
            result = RuleResult.FAIL
            reason = f"Value does not match expected pattern"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"Matches {pattern}", applicant_value=str(value),
            source_document=src_doc, field_confidence=confidence, verification_status=ver_status,
            result=result, reason=reason, weight=weight,
        )

    def _eval_group(self, rule: dict, data: dict, documents: list[dict], name: str, desc: str, weight: float) -> RuleEvaluation:
        operator = rule.get("operator", "AND").upper()
        sub_rules = rule.get("rules", [])

        sub_results = []
        for sub_rule in sub_rules:
            sub_result = self.evaluate(sub_rule, data, documents)
            sub_results.append(sub_result)

        results_enum = [r.result for r in sub_results]

        if operator == "AND":
            if all(r == RuleResult.PASS for r in results_enum):
                result = RuleResult.PASS
                reason = "All sub-rules passed"
            elif any(r == RuleResult.FAIL for r in results_enum):
                failed = [sr.rule_name for sr in sub_results if sr.result == RuleResult.FAIL]
                result = RuleResult.FAIL
                reason = f"Sub-rules failed: {', '.join(failed)}"
            else:
                result = RuleResult.UNKNOWN
                reason = "Some sub-rules could not be evaluated"
        elif operator == "OR":
            if any(r == RuleResult.PASS for r in results_enum):
                result = RuleResult.PASS
                reason = "At least one sub-rule passed"
            elif all(r == RuleResult.FAIL for r in results_enum):
                result = RuleResult.FAIL
                reason = "All sub-rules failed"
            else:
                result = RuleResult.UNKNOWN
                reason = "No sub-rule passed; some could not be evaluated"
        elif operator == "NOT":
            if len(results_enum) == 1:
                if results_enum[0] == RuleResult.PASS:
                    result = RuleResult.FAIL
                    reason = "NOT condition: sub-rule passed (which means this fails)"
                elif results_enum[0] == RuleResult.FAIL:
                    result = RuleResult.PASS
                    reason = "NOT condition: sub-rule failed (which means this passes)"
                else:
                    result = RuleResult.UNKNOWN
                    reason = "NOT condition: sub-rule is unknown"
            else:
                result = RuleResult.UNKNOWN
                reason = "NOT operator expects exactly one sub-rule"
        else:
            result = RuleResult.UNKNOWN
            reason = f"Unknown group operator: {operator}"

        return RuleEvaluation(
            rule_name=name, rule_description=desc,
            threshold=f"{operator} group ({len(sub_rules)} rules)",
            applicant_value=f"{sum(1 for r in results_enum if r == RuleResult.PASS)}/{len(results_enum)} passed",
            source_document=None, field_confidence=None, verification_status=None,
            result=result, reason=reason, weight=weight,
        )


class ScholarshipRulesEngine:
    """Evaluate an applicant against a scholarship rule set with full explainability."""

    def __init__(self):
        self.evaluator = RuleEvaluator()

    def evaluate(
        self,
        rule_set: dict,
        applicant_data: dict,
        documents: list[dict],
    ) -> EvaluationResult:
        rules = rule_set.get("rules", [])
        version = rule_set.get("version")

        rule_results: list[RuleEvaluation] = []
        for rule in rules:
            result = self.evaluator.evaluate(rule, applicant_data, documents)
            rule_results.append(result)

        # Determine outcome
        outcome = self._determine_outcome(rule_results)

        # Generate summary
        summary = self._generate_summary(outcome, rule_results, rule_set.get("name", ""))

        # What would change the outcome
        what_would_change = self._what_would_change(outcome, rule_results)

        # Unresolved verifications
        unresolved = self._unresolved_verifications(rule_results)

        return EvaluationResult(
            outcome=outcome,
            rule_results=rule_results,
            summary=summary,
            what_would_change=what_would_change,
            unresolved_verifications=unresolved,
            rule_set_version=version,
        )

    def _determine_outcome(self, results: list[RuleEvaluation]) -> EvaluationOutcome:
        if not results:
            return EvaluationOutcome.NEEDS_REVIEW

        pass_count = sum(1 for r in results if r.result == RuleResult.PASS)
        fail_count = sum(1 for r in results if r.result == RuleResult.FAIL)
        unknown_count = sum(1 for r in results if r.result == RuleResult.UNKNOWN)

        # Weight-adjusted scoring
        total_weight = sum(r.weight for r in results)
        pass_weight = sum(r.weight for r in results if r.result == RuleResult.PASS)
        fail_weight = sum(r.weight for r in results if r.result == RuleResult.FAIL)

        if total_weight == 0:
            return EvaluationOutcome.NEEDS_REVIEW

        pass_ratio = pass_weight / total_weight

        # Any critical failure (weight >= 1.0 and FAIL) → LIKELY_INELIGIBLE
        critical_failures = [r for r in results if r.result == RuleResult.FAIL and r.weight >= 1.0]
        if critical_failures:
            return EvaluationOutcome.LIKELY_INELIGIBLE

        # Too many unknowns → NEEDS_REVIEW
        if unknown_count > 0 and unknown_count >= len(results) * 0.3:
            return EvaluationOutcome.NEEDS_REVIEW

        # All pass → LIKELY_ELIGIBLE
        if fail_count == 0 and unknown_count == 0:
            return EvaluationOutcome.LIKELY_ELIGIBLE

        # High pass ratio with no critical failures
        if pass_ratio >= 0.8 and fail_count == 0:
            return EvaluationOutcome.LIKELY_ELIGIBLE

        # Some failures but no critical ones
        if fail_count > 0:
            return EvaluationOutcome.LIKELY_INELIGIBLE

        return EvaluationOutcome.NEEDS_REVIEW

    def _generate_summary(self, outcome: EvaluationOutcome, results: list[RuleEvaluation], scheme_name: str) -> str:
        pass_count = sum(1 for r in results if r.result == RuleResult.PASS)
        fail_count = sum(1 for r in results if r.result == RuleResult.FAIL)
        unknown_count = sum(1 for r in results if r.result == RuleResult.UNKNOWN)

        lines = [f"Evaluation for scheme: {scheme_name}"]
        lines.append(f"Result: {outcome.value}")
        lines.append(f"Rules evaluated: {len(results)} (Passed: {pass_count}, Failed: {fail_count}, Unknown: {unknown_count})")
        lines.append("")

        if outcome == EvaluationOutcome.LIKELY_ELIGIBLE:
            lines.append("The applicant appears to meet all evaluated eligibility criteria.")
        elif outcome == EvaluationOutcome.LIKELY_INELIGIBLE:
            failed_names = [r.rule_description for r in results if r.result == RuleResult.FAIL]
            lines.append(f"The applicant does not meet the following criteria: {'; '.join(failed_names)}.")
        else:
            lines.append("Some criteria could not be fully evaluated. Human review is required.")
            unknown_names = [r.rule_description for r in results if r.result == RuleResult.UNKNOWN]
            if unknown_names:
                lines.append(f"Pending evaluation: {'; '.join(unknown_names)}.")

        lines.append("")
        lines.append("NOTE: This is an automated recommendation. A human reviewer must make the final decision.")
        lines.append("Document verification status should be checked before finalising any decision.")

        return "\n".join(lines)

    def _what_would_change(self, outcome: EvaluationOutcome, results: list[RuleEvaluation]) -> list[str]:
        changes = []

        if outcome == EvaluationOutcome.LIKELY_INELIGIBLE:
            for r in results:
                if r.result == RuleResult.FAIL:
                    changes.append(f"If '{r.rule_name}' were satisfied ({r.rule_description}), the outcome might change.")

        if outcome == EvaluationOutcome.NEEDS_REVIEW:
            for r in results:
                if r.result == RuleResult.UNKNOWN:
                    changes.append(f"Resolving '{r.rule_name}' ({r.reason}) would reduce uncertainty.")

        if outcome == EvaluationOutcome.LIKELY_ELIGIBLE:
            for r in results:
                if r.result == RuleResult.PASS and r.field_confidence and r.field_confidence < 0.7:
                    changes.append(f"Low confidence ({r.field_confidence:.0%}) on '{r.rule_name}' — verify source data.")

        return changes

    def _unresolved_verifications(self, results: list[RuleEvaluation]) -> list[str]:
        unresolved = []
        for r in results:
            if r.verification_status in (None, "EXTRACTED", "SOURCE_UNAVAILABLE"):
                if r.source_document:
                    unresolved.append(
                        f"Field '{r.rule_name}' from document {r.source_document}: "
                        f"verification status = {r.verification_status or 'NOT CHECKED'}"
                    )
        return unresolved


# Sample rule set for seeding
SAMPLE_RULE_SET = {
    "version": 1,
    "name": "Post-Matric Scholarship for SC/ST (Sample)",
    "description": "Sample scholarship scheme for demonstration. Modelled after central government post-matric scholarship.",
    "rules": [
        {
            "name": "income_ceiling",
            "type": "max_value",
            "field": "annual_income",
            "threshold": 250000,
            "description": "Annual family income must not exceed ₹2,50,000",
            "weight": 1.0,
        },
        {
            "name": "min_percentage",
            "type": "min_value",
            "field": "percentage_cgpa",
            "threshold": 40,
            "description": "Minimum 40% marks or equivalent CGPA in qualifying exam",
            "weight": 1.0,
        },
        {
            "name": "age_range",
            "type": "range",
            "field": "age",
            "min": 16,
            "max": 35,
            "description": "Applicant age between 16 and 35 years",
            "weight": 0.8,
        },
        {
            "name": "required_documents",
            "type": "required_documents",
            "documents": ["MARKSHEET", "INCOME_CERTIFICATE", "AADHAAR"],
            "description": "Marksheet, income certificate, and Aadhaar card must be uploaded",
            "weight": 1.0,
        },
        {
            "name": "income_cert_validity",
            "type": "document_validity",
            "document_type": "INCOME_CERTIFICATE",
            "max_age_months": 12,
            "description": "Income certificate must be issued within the last 12 months",
            "weight": 0.9,
        },
    ],
}
