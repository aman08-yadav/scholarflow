#!/usr/bin/env python3
"""
ScholarFlow — Synthetic Test Document Generator
Generates fake marksheets, ID cards, and income certificates with varying
quality levels (clean, noisy, rotated, blurred) for OCR testing.

Usage: python scripts/generate-test-docs.py [--output-dir DIR] [--count N]
"""

import argparse
import os
import random
import string
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except ImportError:
    print("[ERROR] Pillow is required: pip install Pillow")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "backend" / "tests" / "fixtures" / "documents"

FONT_SIZE = 20
TITLE_FONT_SIZE = 28
PAGE_WIDTH = 800
PAGE_HEIGHT = 1100
MARGIN = 50

# Indian-flavored fake data
FIRST_NAMES = [
    "Priya", "Rahul", "Anita", "Vikram", "Sunita", "Amit", "Deepa",
    "Rajesh", "Meena", "Suresh", "Kavita", "Ramesh", "Pooja", "Manoj",
    "Neha", "Arun", "Sita", "Gopal", "Lakshmi", "Bharat",
]
LAST_NAMES = [
    "Sharma", "Patel", "Singh", "Kumar", "Gupta", "Verma", "Joshi",
    "Reddy", "Nair", "Das", "Pillai", "Rao", "Mishra", "Thakur",
    "Chauhan", "Yadav", "Pandey", "Dubey", "Tiwari", "Saxena",
]
SCHOOLS = [
    "Govt. Senior Secondary School, Jaipur",
    "Kendriya Vidyalaya, Lucknow",
    "DAV Public School, Chandigarh",
    "St. Xavier's High School, Mumbai",
    "Delhi Public School, New Delhi",
    "Army Public School, Pune",
]
BOARDS = [
    "Central Board of Secondary Education (CBSE)",
    "Council for the Indian School Certificate Examinations (CISCE)",
    "Board of School Education, Haryana (BSEH)",
    "UP Board of High School & Intermediate Education",
    "Rajasthan Board of Secondary Education (RBSE)",
]
SUBJECTS_10 = ["Hindi", "English", "Mathematics", "Science", "Social Science"]
SUBJECTS_12 = ["Hindi", "English", "Physics", "Chemistry", "Mathematics"]
STATES = [
    "Rajasthan", "Uttar Pradesh", "Delhi", "Haryana", "Punjab",
    "Maharashtra", "Karnataka", "Tamil Nadu", "Gujarat", "Bihar",
]

QUALITY_LEVELS = ["clean", "noisy", "rotated", "blurred"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def random_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def random_roll() -> str:
    return "".join(random.choices(string.digits, k=10))


def random_aadhaar_masked() -> str:
    return f"XXXX-XXXX-{random.randint(1000, 9999)}"


def random_income() -> int:
    return random.choice([120000, 180000, 250000, 350000, 480000, 600000, 750000])


def get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Try to load a TrueType font; fall back to default."""
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ]
    for fp in font_paths:
        if os.path.exists(fp):
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def draw_text_line(draw: ImageDraw.Draw, x: int, y: int, label: str, value: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont) -> int:
    draw.text((x, y), f"{label}: {value}", fill="black", font=font)
    return y + int(FONT_SIZE * 1.6)


# ---------------------------------------------------------------------------
# Document generators
# ---------------------------------------------------------------------------
def generate_marksheet(name: str, is_12th: bool = False) -> Image.Image:
    img = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), "white")
    draw = ImageDraw.Draw(img)
    font = get_font(FONT_SIZE)
    title_font = get_font(TITLE_FONT_SIZE)

    board = random.choice(BOARDS)
    school = random.choice(SCHOOLS)
    exam = "XII" if is_12th else "X"
    year = random.choice(["2023", "2024", "2025"])
    subjects = SUBJECTS_12 if is_12th else SUBJECTS_10

    # Header
    y = MARGIN
    draw.text((PAGE_WIDTH // 2 - 200, y), board, fill="black", font=title_font)
    y += 50
    draw.text((PAGE_WIDTH // 2 - 150, y), f"MARKSHEET — CLASS {exam}", fill="darkblue", font=title_font)
    y += 50
    draw.line([(MARGIN, y), (PAGE_WIDTH - MARGIN, y)], fill="black", width=2)
    y += 20

    # Student info
    y = draw_text_line(draw, MARGIN, y, "Student Name", name, font)
    y = draw_text_line(draw, MARGIN, y, "Roll Number", random_roll(), font)
    y = draw_text_line(draw, MARGIN, y, "Father's Name", random_name(), font)
    y = draw_text_line(draw, MARGIN, y, "Mother's Name", random_name(), font)
    y = draw_text_line(draw, MARGIN, y, "School", school, font)
    y = draw_text_line(draw, MARGIN, y, "Examination Year", year, font)
    y += 20

    # Marks table header
    draw.line([(MARGIN, y), (PAGE_WIDTH - MARGIN, y)], fill="black", width=1)
    y += 5
    draw.text((MARGIN, y), "Subject", fill="black", font=font)
    draw.text((400, y), "Max Marks", fill="black", font=font)
    draw.text((550, y), "Obtained", fill="black", font=font)
    draw.text((680, y), "Grade", fill="black", font=font)
    y += 30
    draw.line([(MARGIN, y), (PAGE_WIDTH - MARGIN, y)], fill="black", width=1)
    y += 5

    total_obtained = 0
    total_max = 0
    grades = ["A1", "A2", "B1", "B2", "C1", "C2"]

    for subject in subjects:
        max_marks = 100
        obtained = random.randint(45, 99)
        grade = random.choice(grades)
        total_obtained += obtained
        total_max += max_marks

        draw.text((MARGIN, y), subject, fill="black", font=font)
        draw.text((400, y), str(max_marks), fill="black", font=font)
        draw.text((550, y), str(obtained), fill="black", font=font)
        draw.text((680, y), grade, fill="black", font=font)
        y += 30

    # Total
    y += 5
    draw.line([(MARGIN, y), (PAGE_WIDTH - MARGIN, y)], fill="black", width=1)
    y += 10
    percentage = round((total_obtained / total_max) * 100, 2)
    y = draw_text_line(draw, MARGIN, y, "Total Marks", f"{total_obtained}/{total_max}", font)
    y = draw_text_line(draw, MARGIN, y, "Percentage", f"{percentage}%", font)
    y = draw_text_line(draw, MARGIN, y, "Result", "PASS" if percentage >= 33 else "FAIL", font)

    # Footer
    y += 60
    draw.text((MARGIN, y), "Controller of Examinations", fill="black", font=font)
    draw.text((PAGE_WIDTH - 250, y), "Principal", fill="black", font=font)
    y += 30
    draw.text((MARGIN, y), "(Signature & Seal)", fill="gray", font=get_font(14))
    draw.text((PAGE_WIDTH - 250, y), "(Signature & Seal)", fill="gray", font=get_font(14))

    return img


def generate_id_card(name: str) -> Image.Image:
    img = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(img)
    font = get_font(FONT_SIZE)
    title_font = get_font(TITLE_FONT_SIZE)

    # Border
    draw.rectangle([(5, 5), (595, 395)], outline="darkblue", width=3)

    # Header
    draw.rectangle([(5, 5), (595, 60)], fill="darkblue")
    draw.text((200, 15), "IDENTITY CARD", fill="white", font=title_font)

    # Photo placeholder
    draw.rectangle([(30, 80), (160, 240)], outline="gray", width=2)
    draw.text((60, 150), "PHOTO", fill="gray", font=font)

    # Details
    x = 190
    y = 80
    y = draw_text_line(draw, x, y, "Name", name, font)
    y = draw_text_line(draw, x, y, "DOB", f"{random.randint(1, 28):02d}/{random.randint(1, 12):02d}/{random.randint(1998, 2008)}", font)
    y = draw_text_line(draw, x, y, "Gender", random.choice(["Male", "Female"]), font)
    y = draw_text_line(draw, x, y, "Aadhaar", random_aadhaar_masked(), font)
    y = draw_text_line(draw, x, y, "State", random.choice(STATES), font)

    # Footer
    draw.text((30, 350), "Issued by: Govt. of India", fill="gray", font=get_font(14))

    return img


def generate_income_certificate(name: str) -> Image.Image:
    img = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), "white")
    draw = ImageDraw.Draw(img)
    font = get_font(FONT_SIZE)
    title_font = get_font(TITLE_FONT_SIZE)

    state = random.choice(STATES)
    district = f"{random.choice(['North', 'South', 'East', 'West', 'Central'])} District"
    income = random_income()
    cert_no = f"IC/{random.randint(2024, 2026)}/{random.randint(100000, 999999)}"

    # Header
    y = MARGIN
    draw.text((PAGE_WIDTH // 2 - 200, y), f"Government of {state}", fill="black", font=title_font)
    y += 40
    draw.text((PAGE_WIDTH // 2 - 150, y), "INCOME CERTIFICATE", fill="darkred", font=title_font)
    y += 40
    draw.line([(MARGIN, y), (PAGE_WIDTH - MARGIN, y)], fill="black", width=2)
    y += 30

    y = draw_text_line(draw, MARGIN, y, "Certificate No", cert_no, font)
    y += 20
    y = draw_text_line(draw, MARGIN, y, "Name", name, font)
    y = draw_text_line(draw, MARGIN, y, "Father/Guardian", random_name(), font)
    y = draw_text_line(draw, MARGIN, y, "Address", f"Village/Town, {district}, {state}", font)
    y += 20

    # Income details
    draw.text((MARGIN, y), "This is to certify that the annual family income of the", fill="black", font=font)
    y += 30
    draw.text((MARGIN, y), f"above-named person from all sources is Rs. {income:,}/- per annum.", fill="black", font=font)
    y += 30
    draw.text((MARGIN, y), f"(Rupees {_number_to_words(income)} only)", fill="black", font=font)
    y += 50

    y = draw_text_line(draw, MARGIN, y, "Income Category", "BPL" if income < 200000 else "EWS" if income < 800000 else "General", font)
    y = draw_text_line(draw, MARGIN, y, "Purpose", "Scholarship Application", font)
    y = draw_text_line(draw, MARGIN, y, "Valid Until", "31/03/2027", font)
    y += 60

    draw.text((MARGIN, y), "Issuing Authority", fill="black", font=font)
    draw.text((PAGE_WIDTH - 300, y), "Tehsildar / SDM", fill="black", font=font)
    y += 25
    draw.text((MARGIN, y), "(Signature & Seal)", fill="gray", font=get_font(14))
    draw.text((PAGE_WIDTH - 300, y), "(Signature & Seal)", fill="gray", font=get_font(14))

    return img


def _number_to_words(n: int) -> str:
    """Very simple Indian-style number to words."""
    if n <= 0:
        return "zero"

    ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]

    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")
    if n < 1000:
        return ones[n // 100] + " hundred" + (" and " + _number_to_words(n % 100) if n % 100 else "")
    if n < 100000:
        return _number_to_words(n // 1000) + " thousand" + (" " + _number_to_words(n % 1000) if n % 1000 else "")
    if n < 10000000:
        return _number_to_words(n // 100000) + " lakh" + (" " + _number_to_words(n % 100000) if n % 100000 else "")
    return _number_to_words(n // 10000000) + " crore" + (" " + _number_to_words(n % 10000000) if n % 10000000 else "")


# ---------------------------------------------------------------------------
# Quality degradation
# ---------------------------------------------------------------------------
def apply_quality(img: Image.Image, quality: str) -> Image.Image:
    if quality == "clean":
        return img

    if quality == "noisy":
        # Add salt-and-pepper noise
        import numpy as np
        arr = np.array(img)
        noise_mask = np.random.random(arr.shape[:2])
        arr[noise_mask < 0.02] = 0       # salt
        arr[noise_mask > 0.98] = 255     # pepper
        return Image.fromarray(arr)

    if quality == "rotated":
        angle = random.uniform(-8, 8)
        return img.rotate(angle, expand=True, fillcolor="white")

    if quality == "blurred":
        radius = random.uniform(1.5, 3.0)
        return img.filter(ImageFilter.GaussianBlur(radius=radius))

    return img


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic test documents for ScholarFlow OCR testing.")
    parser.add_argument("--output-dir", "-o", type=str, default=str(DEFAULT_OUTPUT_DIR), help="Output directory for generated documents.")
    parser.add_argument("--count", "-n", type=int, default=3, help="Number of document sets to generate (each set = marksheet + ID + income cert).")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("  ScholarFlow — Test Document Generator")
    print("=" * 60)
    print(f"  Output: {output_dir}")
    print(f"  Sets:   {args.count}")
    print()

    generated = 0
    for i in range(args.count):
        name = random_name()
        print(f"[Set {i + 1}] Generating documents for: {name}")

        docs = {
            f"marksheet_10th_{i + 1}": generate_marksheet(name, is_12th=False),
            f"marksheet_12th_{i + 1}": generate_marksheet(name, is_12th=True),
            f"id_card_{i + 1}": generate_id_card(name),
            f"income_cert_{i + 1}": generate_income_certificate(name),
        }

        for doc_name, img in docs.items():
            for quality in QUALITY_LEVELS:
                degraded = apply_quality(img.copy(), quality)
                filename = f"{doc_name}_{quality}.png"
                filepath = output_dir / filename
                degraded.save(str(filepath), "PNG")
                generated += 1
                print(f"  [OK] {filename}")

    print()
    print(f"Generated {generated} document images in {output_dir}")
    print("Quality levels: clean, noisy, rotated, blurred")


if __name__ == "__main__":
    main()
