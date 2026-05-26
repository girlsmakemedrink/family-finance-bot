"""Receipt/screenshot extraction using Tesseract OCR + regex parsing."""

import io
import logging
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import List, Optional

logger = logging.getLogger(__name__)

_TOTAL_KEYWORDS_RE = re.compile(
    r"ИТОГО|ИТОГ|ВСЕГО|СУММА|К\s*ОПЛАТЕ|TOTAL", re.IGNORECASE
)

_PRICE_PATTERN = re.compile(r"(\d[\d\s]*[.,]\d{2})")

_MERCHANT_PATTERNS = [
    re.compile(
        r'(?:ООО|ИП|АО|ЗАО|ПАО)\s*[""«]?(.+?)[""»]?(?:\s|$)',
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:Магазин|Ресторан|Кафе|Аптека)\s*[:]?\s*(.+?)(?:\n|$)",
        re.IGNORECASE,
    ),
]

_DESC_PREFIX_RE = re.compile(r"^[+\-•·*►▸▹→\s]+")
_DESC_SUFFIX_RE = re.compile(r"[.:=\s]+$")


@dataclass
class ExtractedTransaction:
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    transaction_type: str = "expense"
    confidence: float = 0.0


def _clean_amount_str(s: str) -> Optional[Decimal]:
    s = s.replace(" ", "").replace(",", ".")
    try:
        val = Decimal(s)
        if val > 0:
            return val
    except (InvalidOperation, ValueError):
        pass
    return None


def _extract_line_description(line: str, match_start: int) -> Optional[str]:
    """Extract description from the part of the line before the amount."""
    desc = line[:match_start].strip()
    desc = _DESC_PREFIX_RE.sub("", desc)
    desc = _DESC_SUFFIX_RE.sub("", desc).strip()
    if not desc or len(desc) < 2:
        return None
    return desc[:100]


def extract_all_from_text(text: str) -> List[ExtractedTransaction]:
    """Parse OCR text and return all detected amounts with descriptions."""
    if not text or not text.strip():
        return []

    results: List[ExtractedTransaction] = []

    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue

        matches = list(_PRICE_PATTERN.finditer(line))
        if not matches:
            continue

        m = matches[-1]
        amount = _clean_amount_str(m.group(1))
        if not amount or amount < Decimal("1"):
            continue

        description = _extract_line_description(line, m.start())
        is_total = bool(_TOTAL_KEYWORDS_RE.search(line))

        results.append(
            ExtractedTransaction(
                amount=amount,
                description=description,
                transaction_type="expense",
                confidence=0.8 if is_total else 0.5,
            )
        )

    if not results:
        merchant: Optional[str] = None
        for pattern in _MERCHANT_PATTERNS:
            m = pattern.search(text)
            if m:
                merchant = m.group(1).strip()[:100]
                break

        all_prices: List[Decimal] = []
        for m in _PRICE_PATTERN.finditer(text):
            val = _clean_amount_str(m.group(1))
            if val:
                all_prices.append(val)

        if all_prices:
            results.append(
                ExtractedTransaction(
                    amount=max(all_prices),
                    description=merchant,
                    transaction_type="expense",
                    confidence=0.4,
                )
            )

    return results


async def extract_all_from_image(
    image_bytes: bytes,
) -> List[ExtractedTransaction]:
    """Run Tesseract OCR on image bytes and return all detected amounts."""
    try:
        from PIL import Image
        import pytesseract
    except ImportError:
        logger.error(
            "pytesseract or Pillow not installed. "
            "Run: pip install pytesseract Pillow"
        )
        return []

    try:
        image = Image.open(io.BytesIO(image_bytes))
        ocr_text = pytesseract.image_to_string(image, lang="rus+eng")
        logger.info(f"OCR text ({len(ocr_text)} chars): {ocr_text[:200]}")

        if not ocr_text.strip():
            return []

        return extract_all_from_text(ocr_text)

    except Exception as e:
        logger.error(f"OCR extraction failed: {e}")
        return []


async def match_category(session, family_id: int, suggestion: Optional[str]):
    if not suggestion:
        return None

    from bot.database.crud import get_family_categories
    from bot.database.models import CategoryTypeEnum

    categories = await get_family_categories(
        session, family_id, category_type=CategoryTypeEnum.EXPENSE
    )

    suggestion_lower = suggestion.lower().strip()
    for cat in categories:
        if cat.name.lower().strip() == suggestion_lower:
            return cat

    return None
