"""
ScholarFlow OCR Provider Interface and Implementations.
Pluggable OCR with local (PaddleOCR/Tesseract) and cloud adapters.
"""

from __future__ import annotations

import abc
import io
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


class OcrProviderType(str, Enum):
    LOCAL = "local"
    GOOGLE_DOCAI = "google_docai"
    AWS_TEXTRACT = "aws_textract"
    AZURE_FORM_RECOGNIZER = "azure_formrecognizer"


@dataclass
class BoundingBox:
    x: float
    y: float
    width: float
    height: float
    page: int = 0

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height, "page": self.page}


@dataclass
class OcrWord:
    text: str
    confidence: float
    bbox: BoundingBox


@dataclass
class OcrLine:
    text: str
    confidence: float
    bbox: BoundingBox
    words: list[OcrWord] = field(default_factory=list)


@dataclass
class OcrPage:
    page_number: int
    width: int
    height: int
    lines: list[OcrLine] = field(default_factory=list)
    full_text: str = ""
    language: str = "en"
    confidence: float = 0.0


@dataclass
class OcrResult:
    pages: list[OcrPage] = field(default_factory=list)
    provider: str = ""
    duration_ms: int = 0
    raw_response: dict[str, Any] | None = None
    error: str | None = None

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.full_text for p in self.pages)

    @property
    def average_confidence(self) -> float:
        if not self.pages:
            return 0.0
        return sum(p.confidence for p in self.pages) / len(self.pages)

    @property
    def is_success(self) -> bool:
        return self.error is None and len(self.pages) > 0


class ImagePreprocessor:
    """OpenCV-based image preprocessing for OCR quality improvement."""

    @staticmethod
    def preprocess(image: np.ndarray, deskew: bool = True, denoise: bool = True, binarize: bool = True) -> np.ndarray:
        result = image.copy()

        if len(result.shape) == 3:
            gray = cv2.cvtColor(result, cv2.COLOR_BGR2GRAY)
        else:
            gray = result

        # Keep width within 1100-1400px so small text reads sharply without blowing RAM on 0.1 CPU
        h, w = gray.shape[:2]
        if w > 1400:
            scale = 1400.0 / w
            gray = cv2.resize(gray, (1400, int(h * scale)), interpolation=cv2.INTER_AREA)
        elif 0 < w < 1000:
            scale = min(2.0, 1200.0 / w)
            gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

        if denoise:
            # Skip median blur on sharp digital scans/screenshots so thin 1px strokes remain intact
            if cv2.Laplacian(gray, cv2.CV_64F).var() < 200:
                gray = cv2.medianBlur(gray, 3)

        if deskew:
            gray = ImagePreprocessor._deskew(gray)

        if binarize:
            # Skip harsh adaptive thresholding on already crisp high-contrast documents
            if gray.std() < 45:
                gray = cv2.adaptiveThreshold(
                    gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 4
                )

        return gray

    @staticmethod
    def _deskew(image: np.ndarray) -> np.ndarray:
        coords = np.column_stack(np.where(image > 0))
        if len(coords) < 10:
            return image
        try:
            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle

            if abs(angle) < 0.5:
                return image

            (h, w) = image.shape[:2]
            center = (w // 2, h // 2)
            matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
            rotated = cv2.warpAffine(image, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            return rotated
        except Exception:
            return image

    @staticmethod
    def compute_quality_score(image: np.ndarray) -> dict[str, float]:
        """Compute image quality metrics for OCR suitability."""
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image

        # Blur detection via Laplacian variance
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        blur_score = min(laplacian_var / 500.0, 1.0)

        # Resolution score
        h, w = gray.shape[:2]
        pixel_count = h * w
        resolution_score = min(pixel_count / (2000 * 3000), 1.0)  # 6MP as reference

        # Contrast score
        contrast = gray.std() / 128.0
        contrast_score = min(contrast, 1.0)

        # Overall quality
        overall = (blur_score * 0.4 + resolution_score * 0.3 + contrast_score * 0.3)

        return {
            "blur_score": round(float(blur_score), 3),
            "resolution_score": round(float(resolution_score), 3),
            "contrast_score": round(float(contrast_score), 3),
            "overall_quality": round(float(overall), 3),
            "width": int(w),
            "height": int(h),
            "is_acceptable": bool(overall >= 0.3),
        }


class BaseOcrProvider(abc.ABC):
    """Abstract base class for OCR providers."""

    @abc.abstractmethod
    async def extract_text(self, image_bytes: bytes, languages: list[str] | None = None) -> OcrResult:
        """Extract text from an image."""
        ...

    @abc.abstractmethod
    async def extract_text_from_pdf(self, pdf_bytes: bytes, languages: list[str] | None = None) -> OcrResult:
        """Extract text from a multi-page PDF."""
        ...

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        ...


class LocalOcrProvider(BaseOcrProvider):
    """Local OCR using PaddleOCR + Tesseract as fallback."""

    def __init__(self):
        self._paddle_ocr = None
        self._preprocessor = ImagePreprocessor()

    @property
    def provider_name(self) -> str:
        return "local"

    def _get_paddle_ocr(self, lang: str = "en"):
        try:
            from paddleocr import PaddleOCR
            lang_map = {"en": "en", "hi": "hi", "pa": "pa", "english": "en", "hindi": "hi", "punjabi": "pa"}
            paddle_lang = lang_map.get(lang, "en")
            return PaddleOCR(use_angle_cls=True, lang=paddle_lang, show_log=False)
        except ImportError:
            logger.warning("PaddleOCR not available, will use Tesseract only")
            return None

    def _tesseract_ocr(self, image: np.ndarray, languages: list[str]) -> OcrPage:
        """Fallback to Tesseract OCR."""
        import pytesseract

        lang_map = {"en": "eng", "hi": "hin", "pa": "pan", "english": "eng", "hindi": "hin", "punjabi": "pan"}
        tess_langs = "+".join(lang_map.get(l, "eng") for l in languages)

        data = pytesseract.image_to_data(image, lang=tess_langs, output_type=pytesseract.Output.DICT)
        lines: list[OcrLine] = []
        current_line_words: list[OcrWord] = []
        current_line_num = -1

        for i in range(len(data["text"])):
            text = data["text"][i].strip()
            if not text:
                if current_line_words:
                    line_text = " ".join(w.text for w in current_line_words)
                    line_conf = sum(w.confidence for w in current_line_words) / len(current_line_words)
                    lines.append(OcrLine(
                        text=line_text,
                        confidence=line_conf,
                        bbox=current_line_words[0].bbox,
                        words=current_line_words,
                    ))
                    current_line_words = []
                continue

            conf = float(data["conf"][i]) / 100.0 if data["conf"][i] != -1 else 0.0
            bbox = BoundingBox(
                x=float(data["left"][i]),
                y=float(data["top"][i]),
                width=float(data["width"][i]),
                height=float(data["height"][i]),
            )
            word = OcrWord(text=text, confidence=conf, bbox=bbox)

            line_num = data["line_num"][i]
            if line_num != current_line_num and current_line_words:
                line_text = " ".join(w.text for w in current_line_words)
                line_conf = sum(w.confidence for w in current_line_words) / len(current_line_words)
                lines.append(OcrLine(
                    text=line_text,
                    confidence=line_conf,
                    bbox=current_line_words[0].bbox,
                    words=current_line_words,
                ))
                current_line_words = []

            current_line_num = line_num
            current_line_words.append(word)

        if current_line_words:
            line_text = " ".join(w.text for w in current_line_words)
            line_conf = sum(w.confidence for w in current_line_words) / len(current_line_words)
            lines.append(OcrLine(
                text=line_text,
                confidence=line_conf,
                bbox=current_line_words[0].bbox,
                words=current_line_words,
            ))

        h, w = image.shape[:2]
        full_text = "\n".join(line.text for line in lines)
        avg_conf = sum(l.confidence for l in lines) / len(lines) if lines else 0.0

        return OcrPage(
            page_number=0, width=w, height=h, lines=lines,
            full_text=full_text, confidence=avg_conf,
        )

    async def extract_text(self, image_bytes: bytes, languages: list[str] | None = None) -> OcrResult:
        languages = languages or ["en"]
        start = time.monotonic()

        try:
            nparr = np.frombuffer(image_bytes, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if image is None:
                return OcrResult(error="Failed to decode image", provider=self.provider_name)

            preprocessed = self._preprocessor.preprocess(image)

            # Try PaddleOCR first
            paddle = self._get_paddle_ocr(languages[0])
            if paddle is not None:
                try:
                    result = paddle.ocr(preprocessed, cls=True)
                    page = self._parse_paddle_result(result, image.shape)
                    duration = int((time.monotonic() - start) * 1000)
                    return OcrResult(pages=[page], provider=self.provider_name, duration_ms=duration)
                except Exception as e:
                    logger.warning(f"PaddleOCR failed, falling back to Tesseract: {e}")

            # Fallback to Tesseract
            page = self._tesseract_ocr(preprocessed, languages)
            duration = int((time.monotonic() - start) * 1000)
            return OcrResult(pages=[page], provider=self.provider_name, duration_ms=duration)

        except Exception as e:
            duration = int((time.monotonic() - start) * 1000)
            logger.error(f"OCR failed: {e}")
            return OcrResult(error=str(e), provider=self.provider_name, duration_ms=duration)

    async def extract_text_from_pdf(self, pdf_bytes: bytes, languages: list[str] | None = None) -> OcrResult:
        languages = languages or ["en"]
        start = time.monotonic()

        try:
            from pdf2image import convert_from_bytes
            images = convert_from_bytes(pdf_bytes, dpi=300)

            pages: list[OcrPage] = []
            for i, pil_image in enumerate(images):
                img_byte_arr = io.BytesIO()
                pil_image.save(img_byte_arr, format="PNG")
                page_result = await self.extract_text(img_byte_arr.getvalue(), languages)
                if page_result.pages:
                    page = page_result.pages[0]
                    page.page_number = i
                    pages.append(page)

            duration = int((time.monotonic() - start) * 1000)
            return OcrResult(pages=pages, provider=self.provider_name, duration_ms=duration)

        except Exception as e:
            duration = int((time.monotonic() - start) * 1000)
            return OcrResult(error=str(e), provider=self.provider_name, duration_ms=duration)

    def _parse_paddle_result(self, result: list, image_shape: tuple) -> OcrPage:
        h, w = image_shape[:2]
        lines: list[OcrLine] = []

        if result and result[0]:
            for line_data in result[0]:
                if len(line_data) < 2:
                    continue
                box, (text, confidence) = line_data[0], line_data[1]
                x_min = min(p[0] for p in box)
                y_min = min(p[1] for p in box)
                x_max = max(p[0] for p in box)
                y_max = max(p[1] for p in box)

                bbox = BoundingBox(x=x_min, y=y_min, width=x_max - x_min, height=y_max - y_min)
                word = OcrWord(text=text, confidence=confidence, bbox=bbox)
                lines.append(OcrLine(text=text, confidence=confidence, bbox=bbox, words=[word]))

        full_text = "\n".join(line.text for line in lines)
        avg_conf = sum(l.confidence for l in lines) / len(lines) if lines else 0.0

        return OcrPage(page_number=0, width=w, height=h, lines=lines, full_text=full_text, confidence=avg_conf)


class CloudOcrAdapter(BaseOcrProvider):
    """Placeholder for cloud OCR providers. Enabled by env var."""

    def __init__(self, provider_type: OcrProviderType, **config):
        self._provider_type = provider_type
        self._config = config

    @property
    def provider_name(self) -> str:
        return self._provider_type.value

    async def extract_text(self, image_bytes: bytes, languages: list[str] | None = None) -> OcrResult:
        # Cloud adapters would be implemented here per provider
        return OcrResult(error=f"Cloud OCR provider {self._provider_type} not configured", provider=self.provider_name)

    async def extract_text_from_pdf(self, pdf_bytes: bytes, languages: list[str] | None = None) -> OcrResult:
        return OcrResult(error=f"Cloud OCR provider {self._provider_type} not configured", provider=self.provider_name)


def get_ocr_provider(provider_type: str = "local", **config) -> BaseOcrProvider:
    """Factory function for OCR providers."""
    if provider_type == "local":
        return LocalOcrProvider()
    elif provider_type in ("google_docai", "aws_textract", "azure_formrecognizer"):
        return CloudOcrAdapter(OcrProviderType(provider_type), **config)
    else:
        raise ValueError(f"Unknown OCR provider: {provider_type}")
