"""
Consistency Check Service.
Cross-document and intra-document validation checks.
NOTE: Consistency does NOT prove authenticity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from rapidfuzz import fuzz


class CheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"


class CheckType(str, Enum):
    NAME_MATCH = "NAME_MATCH"
    DOB_MATCH = "DOB_MATCH"
    GUARDIAN_MATCH = "GUARDIAN_MATCH"
    ADDRESS_MATCH = "ADDRESS_MATCH"
    DATE_SANITY = "DATE_SANITY"
    ARITHMETIC = "ARITHMETIC"
    FORMAT = "FORMAT"
    CROSS_DOC = "CROSS_DOC"


DISCLAIMER = "Consistency checks verify internal coherence of extracted data. They do NOT prove document authenticity or that the data is truthful. Only verification against an authorised source can establish authenticity."


@dataclass
class ConsistencyCheckResult:
    check_type: CheckType
    status: CheckStatus
    field_a_doc: str | None
    field_a_name: str
    field_a_value: str
    field_b_doc: str | None
    field_b_name: str
    field_b_value: str
    similarity_score: float | None
    reason: str
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict:
        return {
            "check_type": self.check_type.value,
            "status": self.status.value,
            "field_a": {"document": self.field_a_doc, "field": self.field_a_name, "value": self.field_a_value},
            "field_b": {"document": self.field_b_doc, "field": self.field_b_name, "value": self.field_b_value},
            "similarity_score": self.similarity_score,
            "reason": self.reason,
            "disclaimer": DISCLAIMER,
        }


class FuzzyNameMatcher:
    """Fuzzy name matching supporting transliteration variations, initials, and reordering."""

    THRESHOLD_PASS = 85
    THRESHOLD_INCONCLUSIVE = 60

    @staticmethod
    def normalize_name(name: str) -> str:
        name = name.lower().strip()
        name = re.sub(r"[^\w\s]", "", name)
        name = re.sub(r"\s+", " ", name)
        # Remove common prefixes/suffixes
        for prefix in ["shri", "smt", "mr", "mrs", "ms", "dr", "prof", "sri", "श्री", "श्रीमती"]:
            name = re.sub(rf"^{prefix}\s+", "", name)
        return name.strip()

    @classmethod
    def compare(cls, name_a: str, name_b: str) -> tuple[CheckStatus, float, str]:
        norm_a = cls.normalize_name(name_a)
        norm_b = cls.normalize_name(name_b)

        if not norm_a or not norm_b:
            return CheckStatus.INCONCLUSIVE, 0.0, "One or both names are empty"

        # Direct ratio
        ratio = fuzz.ratio(norm_a, norm_b)

        # Token sort ratio (handles reordered names)
        token_sort = fuzz.token_sort_ratio(norm_a, norm_b)

        # Token set ratio (handles subsets like initials)
        token_set = fuzz.token_set_ratio(norm_a, norm_b)

        # Partial ratio
        partial = fuzz.partial_ratio(norm_a, norm_b)

        best_score = max(ratio, token_sort, token_set, partial)
        method = {ratio: "direct", token_sort: "token_sort", token_set: "token_set", partial: "partial"}

        # Check for initial matching (e.g., "R. Kumar" vs "Rajesh Kumar")
        parts_a = norm_a.split()
        parts_b = norm_b.split()
        initial_match = cls._check_initials(parts_a, parts_b)
        if initial_match:
            best_score = max(best_score, 80)

        if best_score >= cls.THRESHOLD_PASS:
            status = CheckStatus.PASS
            reason = f"Names match (score: {best_score}%, method: {method.get(best_score, 'combined')})"
        elif best_score >= cls.THRESHOLD_INCONCLUSIVE:
            status = CheckStatus.INCONCLUSIVE
            reason = f"Names partially match (score: {best_score}%). Manual review recommended."
        else:
            status = CheckStatus.FAIL
            reason = f"Names do not match (score: {best_score}%)"

        return status, best_score / 100.0, reason

    @staticmethod
    def _check_initials(parts_a: list[str], parts_b: list[str]) -> bool:
        """Check if one name uses initials matching the other."""
        if len(parts_a) != len(parts_b):
            return False
        for a, b in zip(parts_a, parts_b):
            if len(a) == 1 and b.startswith(a):
                continue
            if len(b) == 1 and a.startswith(b):
                continue
            if a != b:
                return False
        return True


class DateValidator:
    """Date parsing and sanity checks."""

    DATE_FORMATS = [
        "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
        "%Y-%m-%d", "%Y/%m/%d",
        "%d/%m/%y", "%d-%m-%y",
        "%B %d, %Y", "%d %B %Y", "%b %d, %Y",
    ]

    @classmethod
    def parse_date(cls, date_str: str) -> datetime | None:
        date_str = date_str.strip()
        for fmt in cls.DATE_FORMATS:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        return None

    @classmethod
    def check_date_sanity(cls, date_str: str, context: str = "general") -> tuple[CheckStatus, str]:
        dt = cls.parse_date(date_str)
        if dt is None:
            return CheckStatus.INCONCLUSIVE, f"Could not parse date: {date_str}"

        now = datetime.now()

        if dt > now:
            if context in ("issue_date", "date_of_birth"):
                return CheckStatus.FAIL, f"Date {date_str} is in the future"

        if context == "date_of_birth":
            age = (now - dt).days / 365.25
            if age < 5 or age > 120:
                return CheckStatus.FAIL, f"Implausible age ({age:.0f} years) from DOB {date_str}"
            if age < 14:
                return CheckStatus.INCONCLUSIVE, f"Very young applicant ({age:.0f} years) — verify"

        if context == "issue_date":
            if dt.year < 1990:
                return CheckStatus.INCONCLUSIVE, f"Issue date {date_str} is very old"

        return CheckStatus.PASS, f"Date {date_str} is valid"

    @classmethod
    def compare_dates(cls, date_a: str, date_b: str) -> tuple[CheckStatus, str]:
        dt_a = cls.parse_date(date_a)
        dt_b = cls.parse_date(date_b)

        if dt_a is None or dt_b is None:
            return CheckStatus.INCONCLUSIVE, f"Could not parse one or both dates: {date_a}, {date_b}"

        if dt_a == dt_b:
            return CheckStatus.PASS, f"Dates match: {date_a}"

        diff = abs((dt_a - dt_b).days)
        if diff <= 1:
            return CheckStatus.PASS, f"Dates match within 1 day: {date_a} vs {date_b}"

        return CheckStatus.FAIL, f"Dates do not match: {date_a} vs {date_b} (difference: {diff} days)"


class FormatValidator:
    """Document ID format validation."""

    @staticmethod
    def validate_aadhaar(number: str) -> tuple[CheckStatus, str]:
        """Validate Aadhaar using Verhoeff algorithm."""
        clean = re.sub(r"[\s\-X]", "", number)

        # If masked, check last 4 digits are numeric
        if "XXXX" in number:
            last4 = number.replace("-", "").replace("X", "")[-4:]
            if last4.isdigit():
                return CheckStatus.PASS, "Masked Aadhaar format is valid"
            return CheckStatus.FAIL, "Invalid masked Aadhaar format"

        if len(clean) != 12 or not clean.isdigit():
            return CheckStatus.FAIL, f"Aadhaar must be 12 digits, got {len(clean)}"

        if clean[0] == "0" or clean[0] == "1":
            return CheckStatus.FAIL, "Aadhaar cannot start with 0 or 1"

        # Verhoeff checksum
        verhoeff_table_d = [
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
            [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
            [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
            [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
            [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
            [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
            [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
            [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
            [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
            [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
        ]
        verhoeff_table_p = [
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
            [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
            [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
            [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
            [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
            [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
            [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
            [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
        ]
        verhoeff_table_inv = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]

        c = 0
        for i, digit in enumerate(reversed(clean)):
            c = verhoeff_table_d[c][verhoeff_table_p[i % 8][int(digit)]]

        if c == 0:
            return CheckStatus.PASS, "Aadhaar checksum valid (Verhoeff)"
        return CheckStatus.FAIL, "Aadhaar checksum failed (Verhoeff)"

    @staticmethod
    def validate_pan(pan: str) -> tuple[CheckStatus, str]:
        clean = pan.strip().upper()
        pattern = r"^[A-Z]{5}\d{4}[A-Z]$"
        if re.match(pattern, clean):
            # 4th character indicates holder type
            type_char = clean[3]
            type_map = {"P": "Person", "C": "Company", "H": "HUF", "F": "Firm", "A": "AOP", "T": "Trust"}
            holder_type = type_map.get(type_char, "Unknown")
            return CheckStatus.PASS, f"Valid PAN format (holder type: {holder_type})"
        return CheckStatus.FAIL, f"Invalid PAN format: {pan}"


class ArithmeticChecker:
    """Verify arithmetic in marksheets."""

    @staticmethod
    def check_marks_total(subjects_data: list[dict], claimed_total: float | None) -> tuple[CheckStatus, str]:
        if not subjects_data:
            return CheckStatus.INCONCLUSIVE, "No subject data to verify"

        try:
            computed_total = sum(float(s.get("marks_obtained", 0)) for s in subjects_data)
        except (ValueError, TypeError):
            return CheckStatus.INCONCLUSIVE, "Could not parse subject marks as numbers"

        if claimed_total is None:
            return CheckStatus.INCONCLUSIVE, f"No claimed total to compare (computed: {computed_total})"

        if abs(computed_total - claimed_total) < 0.5:
            return CheckStatus.PASS, f"Total marks match: computed {computed_total} = claimed {claimed_total}"

        return CheckStatus.FAIL, f"Total marks mismatch: computed {computed_total} ≠ claimed {claimed_total}"

    @staticmethod
    def check_percentage(total: float, max_total: float, claimed_pct: float | None) -> tuple[CheckStatus, str]:
        if max_total <= 0:
            return CheckStatus.INCONCLUSIVE, "Max total marks is zero or unknown"

        computed_pct = round((total / max_total) * 100, 2)

        if claimed_pct is None:
            return CheckStatus.INCONCLUSIVE, f"No claimed percentage (computed: {computed_pct}%)"

        if abs(computed_pct - claimed_pct) < 1.0:
            return CheckStatus.PASS, f"Percentage matches: computed {computed_pct}% ≈ claimed {claimed_pct}%"

        return CheckStatus.FAIL, f"Percentage mismatch: computed {computed_pct}% ≠ claimed {claimed_pct}%"


class ConsistencyCheckService:
    """Run all consistency checks across documents in an application."""

    def __init__(self):
        self.name_matcher = FuzzyNameMatcher()
        self.date_validator = DateValidator()
        self.format_validator = FormatValidator()
        self.arithmetic_checker = ArithmeticChecker()

    def run_all_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        """
        Run all applicable checks.
        Each document dict should have:
            - id, type, fields: dict[field_name -> value]
        """
        results: list[ConsistencyCheckResult] = []

        # 1. Cross-document name matching
        results.extend(self._cross_document_name_checks(documents))

        # 2. Cross-document DOB matching
        results.extend(self._cross_document_dob_checks(documents))

        # 3. Cross-document guardian name matching
        results.extend(self._cross_document_guardian_checks(documents))

        # 4. Format checks (Aadhaar, PAN)
        results.extend(self._format_checks(documents))

        # 5. Date sanity checks
        results.extend(self._date_sanity_checks(documents))

        # 6. Arithmetic checks (marksheets)
        results.extend(self._arithmetic_checks(documents))

        return results

    def _get_name_field(self, doc: dict) -> str | None:
        fields = doc.get("fields", {})
        for key in ["student_name", "name", "holder_name"]:
            if key in fields and fields[key]:
                return fields[key]
        return None

    def _cross_document_name_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        results = []
        name_docs = [(doc, self._get_name_field(doc)) for doc in documents if self._get_name_field(doc)]

        for i in range(len(name_docs)):
            for j in range(i + 1, len(name_docs)):
                doc_a, name_a = name_docs[i]
                doc_b, name_b = name_docs[j]
                status, score, reason = self.name_matcher.compare(name_a, name_b)
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.NAME_MATCH,
                    status=status,
                    field_a_doc=doc_a.get("id"),
                    field_a_name="name",
                    field_a_value=name_a,
                    field_b_doc=doc_b.get("id"),
                    field_b_name="name",
                    field_b_value=name_b,
                    similarity_score=score,
                    reason=reason,
                ))
        return results

    def _cross_document_dob_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        results = []
        dob_docs = []
        for doc in documents:
            dob = doc.get("fields", {}).get("date_of_birth")
            if dob:
                dob_docs.append((doc, dob))

        for i in range(len(dob_docs)):
            for j in range(i + 1, len(dob_docs)):
                doc_a, dob_a = dob_docs[i]
                doc_b, dob_b = dob_docs[j]
                status, reason = self.date_validator.compare_dates(dob_a, dob_b)
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.DOB_MATCH,
                    status=status,
                    field_a_doc=doc_a.get("id"),
                    field_a_name="date_of_birth",
                    field_a_value=dob_a,
                    field_b_doc=doc_b.get("id"),
                    field_b_name="date_of_birth",
                    field_b_value=dob_b,
                    similarity_score=1.0 if status == CheckStatus.PASS else 0.0,
                    reason=reason,
                ))
        return results

    def _cross_document_guardian_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        results = []
        guardian_docs = []
        for doc in documents:
            fields = doc.get("fields", {})
            for key in ["father_guardian_name", "guardian_name", "father_name"]:
                if key in fields and fields[key]:
                    guardian_docs.append((doc, fields[key]))
                    break

        for i in range(len(guardian_docs)):
            for j in range(i + 1, len(guardian_docs)):
                doc_a, name_a = guardian_docs[i]
                doc_b, name_b = guardian_docs[j]
                status, score, reason = self.name_matcher.compare(name_a, name_b)
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.GUARDIAN_MATCH,
                    status=status,
                    field_a_doc=doc_a.get("id"),
                    field_a_name="guardian_name",
                    field_a_value=name_a,
                    field_b_doc=doc_b.get("id"),
                    field_b_name="guardian_name",
                    field_b_value=name_b,
                    similarity_score=score,
                    reason=reason,
                ))
        return results

    def _format_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        results = []
        for doc in documents:
            fields = doc.get("fields", {})
            doc_type = doc.get("type", "")

            if doc_type == "AADHAAR" and "aadhaar_number_masked" in fields:
                status, reason = self.format_validator.validate_aadhaar(fields["aadhaar_number_masked"])
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.FORMAT,
                    status=status,
                    field_a_doc=doc.get("id"),
                    field_a_name="aadhaar_number",
                    field_a_value=fields["aadhaar_number_masked"],
                    field_b_doc=None,
                    field_b_name="format_rule",
                    field_b_value="Verhoeff checksum / format",
                    similarity_score=None,
                    reason=reason,
                ))

            if doc_type == "PAN" and "pan_number" in fields:
                status, reason = self.format_validator.validate_pan(fields["pan_number"])
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.FORMAT,
                    status=status,
                    field_a_doc=doc.get("id"),
                    field_a_name="pan_number",
                    field_a_value=fields["pan_number"],
                    field_b_doc=None,
                    field_b_name="format_rule",
                    field_b_value="PAN format [A-Z]{5}[0-9]{4}[A-Z]",
                    similarity_score=None,
                    reason=reason,
                ))
        return results

    def _date_sanity_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        results = []
        for doc in documents:
            fields = doc.get("fields", {})

            if "date_of_birth" in fields:
                status, reason = self.date_validator.check_date_sanity(fields["date_of_birth"], "date_of_birth")
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.DATE_SANITY,
                    status=status,
                    field_a_doc=doc.get("id"),
                    field_a_name="date_of_birth",
                    field_a_value=fields["date_of_birth"],
                    field_b_doc=None,
                    field_b_name="sanity_rule",
                    field_b_value="DOB must be valid and plausible",
                    similarity_score=None,
                    reason=reason,
                ))

            if "issue_date" in fields:
                status, reason = self.date_validator.check_date_sanity(fields["issue_date"], "issue_date")
                results.append(ConsistencyCheckResult(
                    check_type=CheckType.DATE_SANITY,
                    status=status,
                    field_a_doc=doc.get("id"),
                    field_a_name="issue_date",
                    field_a_value=fields["issue_date"],
                    field_b_doc=None,
                    field_b_name="sanity_rule",
                    field_b_value="Issue date must be valid and not in the future",
                    similarity_score=None,
                    reason=reason,
                ))
        return results

    def _arithmetic_checks(self, documents: list[dict]) -> list[ConsistencyCheckResult]:
        results = []
        for doc in documents:
            if doc.get("type") != "MARKSHEET":
                continue
            fields = doc.get("fields", {})

            subjects_raw = fields.get("subjects")
            total_raw = fields.get("total_marks")

            if subjects_raw and total_raw:
                try:
                    import ast
                    subjects = ast.literal_eval(subjects_raw) if isinstance(subjects_raw, str) else subjects_raw
                    total = float(total_raw)
                    status, reason = self.arithmetic_checker.check_marks_total(subjects, total)
                    results.append(ConsistencyCheckResult(
                        check_type=CheckType.ARITHMETIC,
                        status=status,
                        field_a_doc=doc.get("id"),
                        field_a_name="subjects_marks_sum",
                        field_a_value=str(sum(float(s.get("marks_obtained", 0)) for s in subjects)),
                        field_b_doc=doc.get("id"),
                        field_b_name="total_marks",
                        field_b_value=str(total),
                        similarity_score=None,
                        reason=reason,
                    ))
                except (ValueError, SyntaxError):
                    pass

        return results
