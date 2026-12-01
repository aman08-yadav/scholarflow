"""
Document Classification Service.
Hybrid approach: layout/keyword rules + confidence scoring.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class DocumentType(str, Enum):
    MARKSHEET = "MARKSHEET"
    AADHAAR = "AADHAAR"
    PAN = "PAN"
    VOTER_ID = "VOTER_ID"
    PASSPORT = "PASSPORT"
    DRIVING_LICENCE = "DRIVING_LICENCE"
    INCOME_CERTIFICATE = "INCOME_CERTIFICATE"
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"


@dataclass
class ClassificationScore:
    document_type: DocumentType
    confidence: float
    method: str
    matched_keywords: list[str]
    reason: str


@dataclass
class ClassificationOutput:
    primary: ClassificationScore
    alternatives: list[ClassificationScore]
    needs_human_review: bool


# Keyword patterns per document type (English + Hindi + Punjabi)
KEYWORD_PATTERNS: dict[DocumentType, list[str]] = {
    DocumentType.MARKSHEET: [
        r"mark\s*sheet", r"marks?\s*statement", r"result\s*card", r"examination",
        r"roll\s*no", r"subject", r"total\s*marks", r"percentage", r"grade\s*point",
        r"cgpa", r"sgpa", r"board\s*of", r"university", r"passed", r"division",
        r"अंक\s*पत्र", r"परीक्षा\s*परिणाम", r"अंक\s*तालिका", r"विश्वविद्यालय",
        r"ਅੰਕ\s*ਪੱਤਰ", r"ਪ੍ਰੀਖਿਆ", r"ਯੂਨੀਵਰਸਿਟੀ",
        r"semester", r"annual", r"supplementary", r"regular",
    ],
    DocumentType.AADHAAR: [
        r"aadhaar", r"आधार", r"uidai", r"unique\s*identification",
        r"\d{4}\s*\d{4}\s*\d{4}", r"government\s*of\s*india",
        r"enrollment\s*no", r"vid\s*:", r"mera\s*aadhaar",
    ],
    DocumentType.PAN: [
        r"permanent\s*account\s*number", r"income\s*tax\s*department",
        r"pan\s*card", r"[A-Z]{5}\d{4}[A-Z]", r"स्थायी\s*खाता\s*संख्या",
        r"आयकर\s*विभाग",
    ],
    DocumentType.VOTER_ID: [
        r"election\s*commission", r"voter\s*id", r"electoral\s*photo",
        r"epic\s*no", r"electors?\s*photo\s*identity\s*card",
        r"निर्वाचन\s*आयोग", r"मतदाता\s*पहचान",
    ],
    DocumentType.PASSPORT: [
        r"passport", r"republic\s*of\s*india", r"type\s*p",
        r"nationality\s*indian", r"पासपोर्ट", r"goi",
        r"date\s*of\s*issue", r"date\s*of\s*expiry", r"place\s*of\s*issue",
    ],
    DocumentType.DRIVING_LICENCE: [
        r"driving\s*licen[cs]e", r"motor\s*vehicle", r"transport\s*department",
        r"dl\s*no", r"class\s*of\s*vehicle", r"valid\s*till",
        r"ड्राइविंग\s*लाइसेंस", r"ਡ੍ਰਾਈਵਿੰਗ\s*ਲਾਇਸੈਂਸ",
    ],
    DocumentType.INCOME_CERTIFICATE: [
        r"income\s*certificate", r"annual\s*income", r"family\s*income",
        r"revenue\s*department", r"tehsildar", r"sub\s*divisional\s*magistrate",
        r"sdm", r"e[-\s]*district", r"certificate\s*number",
        r"आय\s*प्रमाण\s*पत्र", r"वार्षिक\s*आय", r"तहसीलदार",
        r"ਆਮਦਨ\s*ਸਰਟੀਫਿਕੇਟ", r"ਸਾਲਾਨਾ\s*ਆਮਦਨ",
        r"issuing\s*authority", r"block\s*development\s*officer",
    ],
}

# Layout heuristics
LAYOUT_FEATURES: dict[DocumentType, dict[str, float]] = {
    DocumentType.MARKSHEET: {"min_lines": 10, "table_like": True, "numeric_density_min": 0.1},
    DocumentType.AADHAAR: {"min_lines": 3, "compact": True, "has_photo_region": True},
    DocumentType.PAN: {"min_lines": 3, "compact": True, "has_photo_region": True},
    DocumentType.INCOME_CERTIFICATE: {"min_lines": 5, "has_seal": True, "formal_header": True},
}


class DocumentClassifier:
    """Classify documents by type using keyword/pattern matching and layout heuristics."""

    CONFIDENCE_THRESHOLD_AUTO = 0.7
    CONFIDENCE_THRESHOLD_REVIEW = 0.4

    def classify(self, text: str, page_count: int = 1, image_features: dict | None = None) -> ClassificationOutput:
        text_lower = text.lower()
        scores: list[ClassificationScore] = []

        for doc_type, patterns in KEYWORD_PATTERNS.items():
            matched = []
            for pattern in patterns:
                if re.search(pattern, text_lower, re.IGNORECASE):
                    matched.append(pattern)

            if not matched:
                continue

            # Base confidence from keyword match density
            base_confidence = min(len(matched) / max(len(patterns) * 0.3, 1), 1.0)

            # Boost confidence for strong identifiers
            strong_identifiers = {
                DocumentType.AADHAAR: [r"\d{4}\s*\d{4}\s*\d{4}", r"uidai", r"aadhaar"],
                DocumentType.PAN: [r"[A-Z]{5}\d{4}[A-Z]", r"permanent\s*account"],
                DocumentType.PASSPORT: [r"type\s*p", r"republic\s*of\s*india.*passport"],
                DocumentType.MARKSHEET: [r"mark\s*sheet", r"result\s*card", r"cgpa"],
                DocumentType.INCOME_CERTIFICATE: [r"income\s*certificate", r"annual\s*income"],
            }

            if doc_type in strong_identifiers:
                for strong_pattern in strong_identifiers[doc_type]:
                    if re.search(strong_pattern, text_lower, re.IGNORECASE):
                        base_confidence = min(base_confidence + 0.2, 1.0)

            confidence = round(base_confidence, 3)
            reason = f"Matched {len(matched)} keyword patterns for {doc_type.value}"

            scores.append(ClassificationScore(
                document_type=doc_type,
                confidence=confidence,
                method="keyword_rule",
                matched_keywords=matched,
                reason=reason,
            ))

        # Sort by confidence descending
        scores.sort(key=lambda s: s.confidence, reverse=True)

        if not scores:
            primary = ClassificationScore(
                document_type=DocumentType.UNKNOWN,
                confidence=0.0,
                method="no_match",
                matched_keywords=[],
                reason="No keyword patterns matched any known document type",
            )
            return ClassificationOutput(primary=primary, alternatives=[], needs_human_review=True)

        primary = scores[0]
        alternatives = scores[1:4]  # Top 3 alternatives

        needs_review = (
            primary.confidence < self.CONFIDENCE_THRESHOLD_AUTO
            or (len(scores) > 1 and scores[1].confidence > primary.confidence * 0.8)
        )

        return ClassificationOutput(
            primary=primary,
            alternatives=alternatives,
            needs_human_review=needs_review,
        )
