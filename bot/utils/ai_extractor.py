"""Receipt/screenshot extraction using Tesseract OCR + regex parsing."""

import io
import logging
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import List, Optional

logger = logging.getLogger(__name__)

# Regex patterns for extracting amounts from Russian receipts
# "ИТОГО", "ИТОГ", "ВСЕГО", "СУММА", "К ОПЛАТЕ" followed by a number
_TOTAL_PATTERNS = [
    re.compile(
        r"(?:ИТОГО|ИТОГ|ВСЕГО|СУММА|К\s*ОПЛАТЕ|TOTAL)"
        r"\s*[=:.]?\s*(\d[\d\s]*[.,]\d{2})",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:ИТОГО|ИТОГ|ВСЕГО|СУММА|К\s*ОПЛАТЕ|TOTAL)" r"\s*[=:.]?\s*(\d[\d\s]+)",
        re.IGNORECASE,
    ),
]

# Fallback: any standalone number that looks like a price (with kopecks)
_PRICE_PATTERN = re.compile(r"(\d[\d\s]*[.,]\d{2})")

# Patterns for merchant/store name extraction
_MERCHANT_PATTERNS = [
    re.compile(r'(?:ООО|ИП|АО|ЗАО|ПАО)\s*[""«]?(.+?)[""»]?(?:\s|$)', re.IGNORECASE),
    re.compile(
        r"(?:Магазин|Ресторан|Кафе|Аптека)\s*[:]?\s*(.+?)(?:\n|$)", re.IGNORECASE
    ),
]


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


def extract_from_text(text: str) -> Optional[ExtractedTransaction]:
    """Parse OCR text to find total amount and merchant."""
    if not text or not text.strip():
        return None

    lines = text.strip().splitlines()

    # 1) Try total-keyword patterns first
    amount: Optional[Decimal] = None
    for pattern in _TOTAL_PATTERNS:
        for line in lines:
            m = pattern.search(line)
            if m:
                val = _clean_amount_str(m.group(1))
                if val and (amount is None or val > amount):
                    amount = val

    # 2) Fallback: largest price-looking number
    confidence = 0.0
    if amount is not None:
        confidence = 0.8
    else:
        all_prices: List[Decimal] = []
        for m in _PRICE_PATTERN.finditer(text):
            val = _clean_amount_str(m.group(1))
            if val:
                all_prices.append(val)
        if all_prices:
            amount = max(all_prices)
            confidence = 0.4

    if amount is None:
        return None

    # 3) Try to extract merchant name
    description: Optional[str] = None
    for pattern in _MERCHANT_PATTERNS:
        m = pattern.search(text)
        if m:
            description = m.group(1).strip()[:100]
            break

    return ExtractedTransaction(
        amount=amount,
        description=description,
        transaction_type="expense",
        confidence=confidence,
    )


async def extract_from_image(
    image_bytes: bytes,
) -> Optional[ExtractedTransaction]:
    """Run Tesseract OCR on image bytes and parse the result."""
    try:
        from PIL import Image
        import pytesseract
    except ImportError:
        logger.error(
            "pytesseract or Pillow not installed. "
            "Run: pip install pytesseract Pillow"
        )
        return None

    try:
        image = Image.open(io.BytesIO(image_bytes))

        ocr_text = pytesseract.image_to_string(image, lang="rus+eng")
        logger.info(f"OCR text ({len(ocr_text)} chars): {ocr_text[:200]}")

        if not ocr_text.strip():
            return None

        return extract_from_text(ocr_text)

    except Exception as e:
        logger.error(f"OCR extraction failed: {e}")
        return None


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
