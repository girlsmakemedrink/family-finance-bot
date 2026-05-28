"""Receipt/screenshot extraction using Tesseract OCR + regex parsing."""

import io
import logging
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import List, Optional

logger = logging.getLogger(__name__)

# --- Receipt patterns (store receipts with item lists) ---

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

# --- Banking app patterns (transaction history screenshots) ---

_AMOUNT_CURRENCY_RE = re.compile(
    r"([+\-—−–])?\s*(\d[\d\s]*(?:[.,]\d{1,2})?)\s*[PР₽р]"
)

_TRANSFER_RE = re.compile(
    r"между\s+(?:счетами|своими)|Me2Me|банкомат|операции\s+с\s+наличными",
    re.IGNORECASE,
)

_MONTH_NAMES = (
    r"янв|фев|мар|апр|мая|мае|июн|июл|авг|сен|окт|ноя|дек"
)

_DATE_HEADER_RE = re.compile(
    rf"^(?:вчера|сегодня|позавчера|\d{{1,2}}\s*(?:{_MONTH_NAMES}))",
    re.IGNORECASE,
)

_CASHBACK_LINE_RE = re.compile(r"^\+?\d{1,3}\s*[©®]\s*$")

_NOISE_RE = re.compile(
    r"^(?:история|кешбэк$|\d{1,2}:\d{2}|[=\s$©®]+$)", re.IGNORECASE
)

# --- Common patterns ---

_DESC_PREFIX_RE = re.compile(r"^[+\-—−–•·*►▸▹→\s]+")
_DESC_SUFFIX_RE = re.compile(r"[.:=\s]+$")

_MINUS_SIGNS = frozenset("-—−–")


@dataclass
class ExtractedTransaction:
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    transaction_type: str = "expense"
    confidence: float = 0.0


def _clean_amount_str(s: str) -> Optional[Decimal]:
    s = s.replace(" ", "").replace(" ", "").replace(",", ".")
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


def _extract_banking_transactions(text: str) -> List[ExtractedTransaction]:
    """Extract expense transactions from banking app screenshot."""
    lines = text.strip().splitlines()
    results: List[ExtractedTransaction] = []

    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue

        if _CASHBACK_LINE_RE.match(line):
            continue

        if _NOISE_RE.match(line):
            continue

        match = _AMOUNT_CURRENCY_RE.search(line)
        if not match:
            continue

        sign = match.group(1)
        amount_str = match.group(2)

        if sign == "+":
            continue

        amount = _clean_amount_str(amount_str)
        if not amount or amount < Decimal("1"):
            continue

        if _DATE_HEADER_RE.match(line):
            continue

        desc = _extract_line_description(line, match.start())

        context_lines = [line]
        found = 0
        for j in range(i + 1, min(len(lines), i + 5)):
            stripped = lines[j].strip()
            if stripped:
                context_lines.append(stripped)
                found += 1
                if found >= 2:
                    break
        context = " ".join(context_lines)
        if _TRANSFER_RE.search(context):
            continue

        if not desc and sign not in _MINUS_SIGNS:
            continue

        results.append(
            ExtractedTransaction(
                amount=amount,
                description=desc,
                transaction_type="expense",
                confidence=0.6 if desc else 0.4,
            )
        )

    return results


def _extract_receipt_transactions(text: str) -> List[ExtractedTransaction]:
    """Extract amounts from receipt/check."""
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
            merchant_match = pattern.search(text)
            if merchant_match:
                merchant = merchant_match.group(1).strip()[:100]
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


def extract_all_from_text(text: str) -> List[ExtractedTransaction]:
    """Parse OCR text and return all detected amounts with descriptions.

    Tries banking app extraction first (amounts with currency symbols),
    then falls back to receipt extraction (amounts with decimals).
    """
    if not text or not text.strip():
        return []

    banking = _extract_banking_transactions(text)
    if banking:
        return banking

    return _extract_receipt_transactions(text)


def _preprocess_image(image):
    """Preprocess image for better OCR on dark-mode screenshots."""
    from PIL import ImageEnhance, ImageFilter, ImageOps

    gray = image.convert("L")

    pixels = list(gray.getdata())
    avg_brightness = sum(pixels) / len(pixels)

    if avg_brightness < 128:
        gray = ImageOps.invert(gray)

    enhancer = ImageEnhance.Contrast(gray)
    gray = enhancer.enhance(1.5)

    gray = gray.filter(ImageFilter.SHARPEN)

    return gray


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

        preprocessed = _preprocess_image(image)
        ocr_text = pytesseract.image_to_string(
            preprocessed, lang="rus+eng"
        )
        logger.info(
            "OCR text (preprocessed, %d chars): %s",
            len(ocr_text),
            ocr_text[:300],
        )

        if not ocr_text.strip():
            return []

        results = extract_all_from_text(ocr_text)

        if not results:
            ocr_raw = pytesseract.image_to_string(image, lang="rus+eng")
            logger.info(
                "OCR text (raw, %d chars): %s",
                len(ocr_raw),
                ocr_raw[:300],
            )
            if ocr_raw.strip():
                results = extract_all_from_text(ocr_raw)

        return results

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
