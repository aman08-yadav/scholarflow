"""
Field Extraction Service.
Template/regex-based extraction per document type with confidence scoring.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.classification_service import DocumentType


@dataclass
class ExtractedFieldResult:
    field_name: str
    value: str | None
    confidence: float
    bbox: dict | None = None
    source_page: int = 0
    extraction_method: str = "regex"
    raw_match: str | None = None


@dataclass
class ExtractionOutput:
    document_type: DocumentType
    fields: list[ExtractedFieldResult]
    raw_text: str
    warnings: list[str] = field(default_factory=list)

    def get_field(self, name: str) -> ExtractedFieldResult | None:
        for f in self.fields:
            if f.field_name == name:
                return f
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_type": self.document_type.value,
            "fields": [
                {
                    "field_name": f.field_name,
                    "value": f.value,
                    "confidence": f.confidence,
                    "bbox": f.bbox,
                    "source_page": f.source_page,
                    "extraction_method": f.extraction_method,
                }
                for f in self.fields
            ],
            "warnings": self.warnings,
        }


class BaseFieldExtractor:
    """Base class for per-document-type field extractors."""

    def extract(self, text: str, page_number: int = 0) -> list[ExtractedFieldResult]:
        raise NotImplementedError

    def _search(self, text: str, pattern: str, field_name: str, page: int = 0, confidence: float = 0.8) -> ExtractedFieldResult | None:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            value = match.group(1).strip() if match.lastindex else match.group(0).strip()
            return ExtractedFieldResult(
                field_name=field_name, value=value, confidence=confidence,
                source_page=page, extraction_method="regex", raw_match=match.group(0),
            )
        return None

    def _search_all(self, text: str, patterns: list[str], field_name: str, page: int = 0) -> ExtractedFieldResult | None:
        for i, pattern in enumerate(patterns):
            result = self._search(text, pattern, field_name, page, confidence=0.9 - i * 0.1)
            if result:
                return result
        return None


class MarksheetExtractor(BaseFieldExtractor):
    def extract(self, text: str, page_number: int = 0) -> list[ExtractedFieldResult]:
        fields: list[ExtractedFieldResult] = []

        # Student name
        name = self._search_all(text, [
            r"(?:name\s*(?:of\s*(?:the\s*)?)?(?:student|candidate))\s*[:\-]?\s*([A-Za-z \t\.]+)",
            r"(?:student\s*name|candidate\s*name)\s*[:\-]?\s*([A-Za-z \t\.]+)",
            r"(?:नाम|विद्यार्थी\s*का\s*नाम)\s*[:\-]?\s*(.+)",
        ], "student_name", page_number)
        if name:
            fields.append(name)

        # Roll number
        roll = self._search_all(text, [
            r"(?:roll\s*(?:no|number|#))\s*[:\-.]?\s*(\w+)",
            r"(?:रोल\s*(?:नं|नंबर))\s*[:\-.]?\s*(\w+)",
            r"(?:enrollment\s*(?:no|number))\s*[:\-.]?\s*(\w+)",
        ], "roll_number", page_number)
        if roll:
            fields.append(roll)

        # Board/University
        board = self._search_all(text, [
            r"((?:board|university)\s+of\s+[A-Za-z\s]+)",
            r"((?:central\s+board|cbse|icse|cisce|state\s+board)[A-Za-z\s]*)",
            r"((?:विश्वविद्यालय|बोर्ड)\s*.+)",
        ], "board_university", page_number)
        if board:
            fields.append(board)

        # Exam name
        exam = self._search_all(text, [
            r"(?:examination|exam)\s*[:\-]?\s*([A-Za-z\s\d]+(?:semester|annual|supplementary)?)",
            r"((?:class|standard)\s*(?:x|xii?|10|12)(?:th)?)",
            r"((?:b\.?(?:tech|sc|a|com)|m\.?(?:tech|sc|a|com)|(?:intermediate|matriculation|higher\s+secondary)))",
        ], "examination", page_number)
        if exam:
            fields.append(exam)

        # Year
        year = self._search_all(text, [
            r"(?:year|session|academic\s*year)\s*[:\-]?\s*(\d{4}(?:\s*[-–]\s*\d{2,4})?)",
            r"(?:वर्ष|सत्र)\s*[:\-]?\s*(\d{4})",
        ], "year", page_number)
        if year:
            fields.append(year)

        # Total marks
        total = self._search_all(text, [
            r"(?:total|grand\s*total|aggregate)\s*(?:marks?)?\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:/\s*\d+)?",
            r"(?:कुल\s*अंक)\s*[:\-]?\s*(\d+(?:\.\d+)?)",
        ], "total_marks", page_number)
        if total:
            fields.append(total)

        # Percentage/CGPA
        pct = self._search_all(text, [
            r"(?:percentage|percent|marks\s*%)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*%?",
            r"(?:cgpa|gpa|grade\s*point)\s*[:\-]?\s*(\d+(?:\.\d+)?)",
            r"(?:aggregate|overall|score)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*%",
            r"(?:प्रतिशत)\s*[:\-]?\s*(\d+(?:\.\d+)?)",
        ], "percentage_cgpa", page_number)
        if pct:
            fields.append(pct)

        # Result
        result = self._search_all(text, [
            r"(?:result|status)\s*[:\-]?\s*(pass(?:ed)?|fail(?:ed)?|compartment|absent|distinction|first\s*division|second\s*division|third\s*division)",
            r"(उत्तीर्ण|अनुत्तीर्ण|प्रथम\s*श्रेणी)",
        ], "result", page_number)
        if result:
            fields.append(result)

        # Subject-marks table (simplified extraction)
        subject_pattern = r"([A-Za-z\s]+(?:studies|science|mathematics|english|hindi|physics|chemistry|biology|computer|economics|history|geography))\s+(\d+)\s+(\d+)"
        subjects_found = re.findall(subject_pattern, text, re.IGNORECASE)
        if subjects_found:
            subjects_data = [{"subject": s[0].strip(), "marks_obtained": s[1], "max_marks": s[2]} for s in subjects_found[:15]]
            fields.append(ExtractedFieldResult(
                field_name="subjects",
                value=str(subjects_data),
                confidence=0.7,
                source_page=page_number,
                extraction_method="regex_table",
            ))

        return fields


class AadhaarExtractor(BaseFieldExtractor):
    def extract(self, text: str, page_number: int = 0) -> list[ExtractedFieldResult]:
        fields: list[ExtractedFieldResult] = []

        # Name
        name = self._search_all(text, [
            r"(?:name)\s*[:\-]?\s*([A-Za-z \t\.]+)",
            r"(?:नाम)\s*[:\-]?\s*(.+)",
        ], "name", page_number)
        if name:
            fields.append(name)

        # DOB
        dob = self._search_all(text, [
            r"(?:d\.?o\.?b\.?|date\s*of\s*birth|birth\s*date|जन्म\s*तिथि)\s*[:\-]?\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"(?:year\s*of\s*birth)\s*[:\-]?\s*(\d{4})",
        ], "date_of_birth", page_number)
        if dob:
            fields.append(dob)

        # Aadhaar number (we extract but will mask before storage)
        aadhaar = self._search(text, r"(\d{4}[ \t]*\d{4}[ \t]*\d{4})", "aadhaar_number_raw", page_number, 0.85)
        if aadhaar:
            # Mask immediately: keep only last 4 digits
            raw_num = re.sub(r"\s", "", aadhaar.value or "")
            if len(raw_num) == 12:
                masked = f"XXXX-XXXX-{raw_num[-4:]}"
                aadhaar.value = masked
                aadhaar.field_name = "aadhaar_number_masked"
                fields.append(aadhaar)

        # Gender
        gender = self._search_all(text, [
            r"(?:gender|sex|लिंग)\s*[:\-]?\s*(male|female|transgender|पुरुष|महिला|अन्य)",
        ], "gender", page_number)
        if gender:
            fields.append(gender)

        # Address
        addr = self._search_all(text, [
            r"(?:address|पता)\s*[:\-]?\s*(.{10,200}?)(?:\d{6})",
        ], "address", page_number)
        if addr:
            fields.append(addr)

        # Father/Guardian name
        father = self._search_all(text, [
            r"(?:(?:s/o|d/o|w/o|c/o|father|guardian))\s*[:\-]?\s*([A-Za-z\s\.]+)",
            r"(?:पिता|अभिभावक)\s*[:\-]?\s*(.+)",
        ], "father_guardian_name", page_number)
        if father:
            fields.append(father)

        return fields


class PanExtractor(BaseFieldExtractor):
    def extract(self, text: str, page_number: int = 0) -> list[ExtractedFieldResult]:
        fields: list[ExtractedFieldResult] = []

        name = self._search_all(text, [
            r"(?:name)\s*[:\-]?\s*([A-Z \t\.]+)",
        ], "name", page_number)
        if name:
            fields.append(name)

        father = self._search_all(text, [
            r"(?:father'?s?\s*name)\s*[:\-]?\s*([A-Z \t\.]+)",
        ], "father_name", page_number)
        if father:
            fields.append(father)

        dob = self._search_all(text, [
            r"(?:date\s*of\s*birth)\s*[:\-]?\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
        ], "date_of_birth", page_number)
        if dob:
            fields.append(dob)

        pan_no = self._search(text, r"([A-Z]{5}\d{4}[A-Z])", "pan_number", page_number, 0.9)
        if pan_no:
            fields.append(pan_no)

        return fields


class IncomeCertificateExtractor(BaseFieldExtractor):
    def extract(self, text: str, page_number: int = 0) -> list[ExtractedFieldResult]:
        fields: list[ExtractedFieldResult] = []

        name = self._search_all(text, [
            r"(?:name\s*(?:of\s*(?:the\s*)?)?(?:applicant|holder|person))\s*[:\-]?\s*([A-Za-z \t\.]+)",
            r"(?:certified\s+that)\s+(?:shri|smt|ms\.?|mr\.?)\s+([A-Za-z \t\.]+)",
            r"(?:नाम|आवेदक\s*का\s*नाम)\s*[:\-]?\s*(.+)",
        ], "holder_name", page_number)
        if name:
            fields.append(name)

        guardian = self._search_all(text, [
            r"(?:(?:s/o|d/o|w/o|father|guardian|parent)\s*(?:name)?)\s*[:\-]?\s*([A-Za-z\s\.]+)",
            r"(?:पिता|अभिभावक)\s*[:\-]?\s*(.+)",
        ], "guardian_name", page_number)
        if guardian:
            fields.append(guardian)

        # Income (handle both numerals and common words)
        income = self._search_all(text, [
            r"(?:annual\s*(?:family\s*)?income|income\s*per\s*annum|yearly\s*income)\s*[:\-]?\s*(?:rs\.?|₹|inr)?\s*(\d[\d,\.]+)",
            r"(?:वार्षिक\s*आय|आय)\s*[:\-]?\s*(?:रु\.?|₹)?\s*(\d[\d,\.]+)",
            r"(?:income)\s*[:\-]?\s*(?:rs\.?|₹)?\s*(\d[\d,\.]+)",
        ], "annual_income", page_number)
        if income:
            # Normalize: remove commas
            if income.value:
                income.value = income.value.replace(",", "").strip()
            fields.append(income)

        cert_no = self._search_all(text, [
            r"(?:certificate\s*(?:no|number|#))\s*[:\-]?\s*([A-Za-z0-9\-/]+)",
            r"(?:प्रमाण\s*पत्र\s*(?:संख्या|क्रमांक))\s*[:\-]?\s*([A-Za-z0-9\-/]+)",
        ], "certificate_number", page_number)
        if cert_no:
            fields.append(cert_no)

        authority = self._search_all(text, [
            r"(?:issuing\s*authority|issued\s*by|authority)\s*[:\-]?\s*([A-Za-z\s\.]+)",
            r"(?:tehsildar|sub\s*divisional\s*magistrate|sdm|block\s*development\s*officer|bdo)\s*[,\s]*([A-Za-z\s]+)?",
            r"(?:जारीकर्ता|तहसीलदार)\s*[:\-]?\s*(.+)",
        ], "issuing_authority", page_number)
        if authority:
            fields.append(authority)

        issue_date = self._search_all(text, [
            r"(?:date\s*of\s*issue|issue\s*date|dated)\s*[:\-]?\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
            r"(?:दिनांक|जारी\s*दिनांक)\s*[:\-]?\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
        ], "issue_date", page_number)
        if issue_date:
            fields.append(issue_date)

        validity = self._search_all(text, [
            r"(?:valid\s*(?:till|until|upto)|validity)\s*[:\-]?\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}|\d+\s*(?:month|year)s?)",
        ], "validity", page_number)
        if validity:
            fields.append(validity)

        return fields


class IdentityDocExtractor(BaseFieldExtractor):
    """Generic identity document extractor for voter ID, passport, driving licence."""

    def extract(self, text: str, page_number: int = 0) -> list[ExtractedFieldResult]:
        fields: list[ExtractedFieldResult] = []

        name = self._search_all(text, [
            r"(?:name)\s*[:\-]?\s*([A-Za-z\s\.]+)",
        ], "name", page_number)
        if name:
            fields.append(name)

        dob = self._search_all(text, [
            r"(?:d\.?o\.?b\.?|date\s*of\s*birth)\s*[:\-]?\s*(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})",
        ], "date_of_birth", page_number)
        if dob:
            fields.append(dob)

        id_no = self._search_all(text, [
            r"(?:(?:epic|dl|passport|licence)\s*(?:no|number|#))\s*[:\-]?\s*([A-Z0-9\-/]+)",
        ], "id_number", page_number)
        if id_no:
            fields.append(id_no)

        gender = self._search_all(text, [
            r"(?:gender|sex)\s*[:\-]?\s*(male|female|transgender)",
        ], "gender", page_number)
        if gender:
            fields.append(gender)

        address = self._search_all(text, [
            r"(?:address)\s*[:\-]?\s*(.{10,200}?)(?:\d{6}|$)",
        ], "address", page_number)
        if address:
            fields.append(address)

        father = self._search_all(text, [
            r"(?:(?:s/o|d/o|w/o|father|guardian))\s*[:\-]?\s*([A-Za-z\s\.]+)",
        ], "father_guardian_name", page_number)
        if father:
            fields.append(father)

        return fields


# Extractor registry
EXTRACTORS: dict[DocumentType, BaseFieldExtractor] = {
    DocumentType.MARKSHEET: MarksheetExtractor(),
    DocumentType.AADHAAR: AadhaarExtractor(),
    DocumentType.PAN: PanExtractor(),
    DocumentType.INCOME_CERTIFICATE: IncomeCertificateExtractor(),
    DocumentType.VOTER_ID: IdentityDocExtractor(),
    DocumentType.PASSPORT: IdentityDocExtractor(),
    DocumentType.DRIVING_LICENCE: IdentityDocExtractor(),
}


class FieldExtractionService:
    """Extract structured fields from OCR text based on document type."""

    def extract(self, text: str, document_type: DocumentType, page_number: int = 0) -> ExtractionOutput:
        extractor = EXTRACTORS.get(document_type)
        warnings: list[str] = []

        if extractor is None:
            warnings.append(f"No specific extractor for document type {document_type.value}; using generic identity extractor")
            extractor = IdentityDocExtractor()

        fields = extractor.extract(text, page_number)

        if not fields:
            warnings.append("No fields could be extracted from the document text")

        low_confidence_fields = [f for f in fields if f.confidence < 0.6]
        if low_confidence_fields:
            names = ", ".join(f.field_name for f in low_confidence_fields)
            warnings.append(f"Low confidence on fields: {names}")

        return ExtractionOutput(
            document_type=document_type,
            fields=fields,
            raw_text=text,
            warnings=warnings,
        )
