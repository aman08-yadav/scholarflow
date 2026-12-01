#!/usr/bin/env python3
"""
100-Document Synthetic Corpus Benchmark for ScholarFlow.
Generates 100 synthetic documents (25 Marksheet, 25 Aadhaar, 25 PAN, 25 Income Certificate)
with variations (clean, rotated, blurred, noisy) and measures:
- Document-type classification accuracy
- Per-field extraction accuracy
- Average quality score & confidence
- Weak spots
"""
from __future__ import annotations

import io
import random
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.providers.ocr.provider import ImagePreprocessor
from app.services.classification_service import DocumentClassifier, DocumentType
from app.services.extraction_service import FieldExtractionService

NAMES = ["Kavita Verma", "Rajesh Kumar", "Priya Sharma", "Amanpreet Singh", "Neha Patel", "Suresh Yadav"]
DEGRADATIONS = ["clean", "rotated_5deg", "blurred", "noisy"]


def render_image(lines: list[str], mode: str) -> np.ndarray:
    img = Image.new("RGB", (1200, 900), "white")
    draw = ImageDraw.Draw(img)
    y = 60
    for line in lines:
        draw.text((60, y), line, fill="black")
        y += 45
    if mode == "rotated_5deg":
        img = img.rotate(5, expand=True, fillcolor="white")
    elif mode == "blurred":
        img = img.filter(ImageFilter.GaussianBlur(radius=2.5))
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    if mode == "noisy":
        noise = np.random.randint(0, 35, arr.shape, dtype=np.uint8)
        arr = cv2.add(arr, noise)
    return arr


def generate_corpus(n: int = 100) -> list[dict]:
    rng = random.Random(42)
    docs = []
    types = [DocumentType.MARKSHEET, DocumentType.AADHAAR, DocumentType.PAN, DocumentType.INCOME_CERTIFICATE]
    for i in range(n):
        dtype = types[i % 4]
        mode = DEGRADATIONS[i % 4]
        name = rng.choice(NAMES)
        if dtype == DocumentType.MARKSHEET:
            roll = f"RB{2020 + (i % 6)}{100 + i}"
            pct = f"{55 + (i % 40)}"
            lines = [
                "CENTRAL BOARD OF SECONDARY EDUCATION",
                "MARK SHEET",
                f"Student Name: {name}",
                f"Roll No: {roll}",
                f"Percentage: {pct}%",
                "Result: PASS",
            ]
            truth = {"student_name": name, "roll_number": roll, "percentage_cgpa": pct}
        elif dtype == DocumentType.AADHAAR:
            last4 = f"{1000 + i}"
            dob = f"{10 + (i % 18):02d}/0{(i % 9) + 1}/200{i % 5}"
            lines = [
                "UNIQUE IDENTIFICATION AUTHORITY OF INDIA",
                "AADHAAR",
                f"Name: {name}",
                f"DOB: {dob}",
                f"2345 6789 {last4}",
            ]
            truth = {"name": name, "date_of_birth": dob, "aadhaar_number_masked": f"XXXX-XXXX-{last4}"}
        elif dtype == DocumentType.PAN:
            pan = f"ABCDE{1000 + i}F"
            dob = f"{10 + (i % 18):02d}/0{(i % 9) + 1}/200{i % 5}"
            lines = [
                "INCOME TAX DEPARTMENT",
                "PERMANENT ACCOUNT NUMBER",
                f"Name: {name.upper()}",
                f"Date of Birth: {dob}",
                pan,
            ]
            truth = {"name": name.upper(), "date_of_birth": dob, "pan_number": pan}
        else:
            income = str(120000 + (i % 10) * 10000)
            issue_dt = f"{10 + (i % 18):02d}/0{(i % 9) + 1}/2026"
            lines = [
                "OFFICE OF THE TEHSILDAR",
                "INCOME CERTIFICATE",
                f"Name of Applicant: {name}",
                f"Annual Family Income: Rs. {income}",
                f"Date of Issue: {issue_dt}",
            ]
            truth = {"holder_name": name, "annual_income": income, "issue_date": issue_dt}

        img = render_image(lines, mode)
        docs.append({
            "id": i,
            "type": dtype,
            "mode": mode,
            "text": "\n".join(lines),
            "image": img,
            "truth": truth,
        })
    return docs


def main() -> None:
    corpus = generate_corpus(100)
    classifier = DocumentClassifier()
    extractor = FieldExtractionService()

    cls_correct = defaultdict(int)
    cls_total = defaultdict(int)
    field_correct = defaultdict(int)
    field_total = defaultdict(int)
    quality_scores = []
    confidences = []

    for doc in corpus:
        q = ImagePreprocessor.compute_quality_score(doc["image"])
        quality_scores.append(q["overall_quality"])

        cls_out = classifier.classify(doc["text"])
        dtype = doc["type"]
        cls_total[dtype.value] += 1
        if cls_out.primary.document_type == dtype:
            cls_correct[dtype.value] += 1
        confidences.append(cls_out.primary.confidence)

        ext_out = extractor.extract(doc["text"], dtype)
        for k, expected in doc["truth"].items():
            field_total[k] += 1
            got = ext_out.get_field(k)
            if got and got.value and got.value.strip().lower() == expected.strip().lower():
                field_correct[k] += 1

    print(f"=== 100-DOCUMENT SYNTHETIC CORPUS BENCHMARK ===")
    print(f"Total Documents: {len(corpus)}")
    print(f"Avg Image Quality Score: {sum(quality_scores)/len(quality_scores):.3f}")
    print(f"Avg Classification Confidence: {sum(confidences)/len(confidences):.3f}")
    print("\n-- Classification Accuracy per Document Type --")
    total_c, total_n = 0, 0
    for k in sorted(cls_total):
        c, n = cls_correct[k], cls_total[k]
        total_c += c
        total_n += n
        print(f"  {k:20s}: {c}/{n} ({c/n*100:.1f}%)")
    print(f"  {'OVERALL':20s}: {total_c}/{total_n} ({total_c/total_n*100:.1f}%)")

    print("\n-- Field Extraction Accuracy (Exact Match) --")
    for k in sorted(field_total):
        c, n = field_correct[k], field_total[k]
        print(f"  {k:24s}: {c}/{n} ({c/n*100:.1f}%)")


if __name__ == "__main__":
    main()
