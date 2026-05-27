"""Free-text transaction parser.

Extracts amount, description, and income/expense type from messages like:
  500 кофе          → expense 500, "кофе"
  такси 350         → expense 350, "такси"
  +50000 зарплата   → income 50000, "зарплата"
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Dict, Optional

from bot.utils.constants import MAX_AMOUNT_DECIMAL

_CURRENCY_SUFFIX = r"(?:₽|р\.?|руб\.?|\$|€)"

_AMOUNT_WITH_SPACES = re.compile(
    r"(\d{1,3}(?:\s\d{3})+)" r"([.,]\d{1,2})?" r"\s*" + _CURRENCY_SUFFIX + r"?"
)

_AMOUNT_SIMPLE = re.compile(r"(\d+)" r"([.,]\d{1,2})?" r"\s*" + _CURRENCY_SUFFIX + r"?")


@dataclass(frozen=True)
class ParsedTransaction:
    amount: Decimal
    description: str
    is_income: bool


def _try_extract_amount(
    text: str, pattern: re.Pattern
) -> Optional[tuple[Decimal, int, int]]:
    match = pattern.search(text)
    if not match:
        return None

    int_part = match.group(1).replace(" ", "")
    dec_part = (match.group(2) or "").replace(",", ".")
    try:
        amount = Decimal(int_part + dec_part)
    except InvalidOperation:
        return None

    if amount <= 0 or amount > MAX_AMOUNT_DECIMAL:
        return None

    return amount, match.start(), match.end()


def parse_transaction_text(text: str) -> Optional[ParsedTransaction]:
    text = text.strip()
    if not text:
        return None

    # Reject negative amounts
    if text.startswith("-"):
        return None

    is_income = text.startswith("+")
    if is_income:
        text = text[1:].lstrip()

    for pattern in (_AMOUNT_WITH_SPACES, _AMOUNT_SIMPLE):
        result = _try_extract_amount(text, pattern)
        if result is None:
            continue

        amount, start, end = result
        desc = (text[:start] + " " + text[end:]).strip()
        desc = re.sub(r"\s+", " ", desc)

        return ParsedTransaction(amount=amount, description=desc, is_income=is_income)

    return None


def match_category_by_keywords(
    description: str, keywords_map: Dict[str, list[str]]
) -> Optional[str]:
    desc_lower = description.lower()
    for category_name, keywords in keywords_map.items():
        for keyword in keywords:
            if keyword in desc_lower:
                return category_name
    return None


async def resolve_category_id(
    session,
    user_id: int,
    family_id: int,
    parsed: "ParsedTransaction",
    categories: list,
) -> Optional[int]:
    """Resolve category for a text expense: user history first, then keywords."""
    from bot.database.crud import get_category_id_from_history
    from bot.utils.constants import CATEGORY_KEYWORDS, INCOME_CATEGORY_KEYWORDS

    valid_ids = {c.id for c in categories}

    if parsed.description:
        history_id = await get_category_id_from_history(
            session, user_id, family_id, parsed.description, parsed.is_income
        )
        if history_id is not None and history_id in valid_ids:
            return history_id

    keywords_map = INCOME_CATEGORY_KEYWORDS if parsed.is_income else CATEGORY_KEYWORDS
    matched_name = match_category_by_keywords(parsed.description, keywords_map)
    if matched_name is not None:
        for cat in categories:
            if cat.name == matched_name:
                return cat.id
    return None
