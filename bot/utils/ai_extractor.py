"""AI-powered receipt/screenshot extraction using Claude API."""

import json
import logging
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM_PROMPT = (  # noqa: E501
    "You are a financial receipt data extractor. "
    "You analyze images of receipts, bank app screenshots, "
    "and payment confirmations.\n\n"
    "Extract the following data and return ONLY a JSON object "
    "(no markdown, no explanation):\n"
    "{\n"
    '    "amount": "numeric string, e.g. \'1500.00\'",\n'
    '    "currency": "3-letter code or symbol, e.g. \'RUB\'",\n'
    '    "description": "merchant name or payment description",\n'
    '    "category_suggestion": "one of: Продукты, Транспорт, '
    "Развлечения, Здоровье, Одежда, Дом, "
    'Кафе и рестораны, Связь, Подписки, Образование, Подарки, Прочее",\n'
    '    "transaction_type": "expense or income",\n'
    '    "confidence": 0.0 to 1.0\n'
    "}\n\n"
    "Rules:\n"
    "- amount MUST be a plain number string without currency "
    "symbols or spaces\n"
    "- If you cannot determine a field, omit it from the JSON\n"
    "- If you cannot determine the amount at all, "
    'return {"confidence": 0.0}\n'
    "- For Russian receipts, extract the total "
    "(ИТОГО/ИТОГ/ВСЕГО) amount\n"
    "- confidence reflects how certain you are about the "
    "extraction overall"
)


@dataclass
class ExtractedTransaction:
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    description: Optional[str] = None
    category_suggestion: Optional[str] = None
    transaction_type: str = "expense"
    confidence: float = 0.0


def parse_extraction_response(raw_text: str) -> Optional[ExtractedTransaction]:
    try:
        data = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        logger.warning("Failed to parse extraction response as JSON")
        return None

    amount_str = data.get("amount")
    if not amount_str:
        return None

    try:
        amount = Decimal(str(amount_str).replace(",", ".").replace(" ", ""))
        if amount <= 0:
            return None
    except (InvalidOperation, ValueError):
        return None

    return ExtractedTransaction(
        amount=amount,
        currency=data.get("currency"),
        description=data.get("description"),
        category_suggestion=data.get("category_suggestion"),
        transaction_type=data.get("transaction_type", "expense"),
        confidence=float(data.get("confidence", 0.0)),
    )


async def extract_from_image(
    image_bytes: bytes, api_key: str
) -> Optional[ExtractedTransaction]:
    import anthropic

    if not api_key:
        logger.error("ANTHROPIC_API_KEY is not set")
        return None

    try:
        client = anthropic.AsyncAnthropic(api_key=api_key)

        import base64

        image_b64 = base64.b64encode(image_bytes).decode("utf-8")

        message = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            system=EXTRACTION_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": image_b64,
                            },
                        },
                        {
                            "type": "text",
                            "text": "Извлеки данные из этого чека/скриншота.",
                        },
                    ],
                }
            ],
        )

        raw_text = message.content[0].text
        logger.info(f"Claude extraction response: {raw_text[:200]}")
        return parse_extraction_response(raw_text)

    except Exception as e:
        logger.error(f"Claude API extraction failed: {e}")
        return None


async def match_category(session, family_id: int, suggestion: Optional[str]):
    """Match an AI-suggested category name to an existing category.

    Args:
        session: Database session
        family_id: Family ID to look up categories for
        suggestion: Category name suggested by AI extraction

    Returns:
        Matching Category object or None
    """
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
