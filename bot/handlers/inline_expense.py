"""Inline query handler for quick expense/income entry.

Users type @BotName 500 кофе in any chat; the bot shows a result card
that, when tapped, inserts a confirmation message and saves the transaction.
"""

import json
import logging
from decimal import Decimal, InvalidOperation
from typing import Optional

from telegram import InlineQueryResultArticle, InlineQueryResultsButton, InputTextMessageContent
from telegram import Update
from telegram.ext import ChosenInlineResultHandler, ContextTypes, InlineQueryHandler

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum
from bot.utils.constants import (
    CATEGORY_KEYWORDS,
    INCOME_CATEGORY_KEYWORDS,
    MSG_INLINE_DESCRIPTION,
    MSG_INLINE_EXPENSE_BODY,
    MSG_INLINE_EXPENSE_BODY_NO_DESC,
    MSG_INLINE_EXPENSE_TITLE,
    MSG_INLINE_EXPENSE_TITLE_NO_DESC,
    MSG_INLINE_INCOME_BODY,
    MSG_INLINE_INCOME_BODY_NO_DESC,
    MSG_INLINE_INCOME_TITLE,
    MSG_INLINE_INCOME_TITLE_NO_DESC,
    MSG_INLINE_NO_PARSE,
    MSG_INLINE_NOT_REGISTERED,
)
from bot.utils.formatters import format_amount
from bot.utils.text_parser import (
    ParsedTransaction,
    match_category_by_keywords,
    parse_transaction_text,
)

from bot.utils.analytics import track_event, EVENT_INLINE_EXPENSE

logger = logging.getLogger(__name__)

_DESC_MAX_LEN = 20
_RESULT_ID_MAX_LEN = 64


def _encode_result_id(
    family_id: int,
    category_id: int,
    amount: Decimal,
    description: str,
    is_income: bool,
) -> str:
    desc = description[:_DESC_MAX_LEN] if description else ""
    payload = json.dumps(
        {"f": family_id, "c": category_id, "a": str(amount), "d": desc, "i": is_income},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    if len(payload) > _RESULT_ID_MAX_LEN:
        short_desc = desc[: max(0, _DESC_MAX_LEN - (len(payload) - _RESULT_ID_MAX_LEN))]
        payload = json.dumps(
            {"f": family_id, "c": category_id, "a": str(amount), "d": short_desc, "i": is_income},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return payload[:_RESULT_ID_MAX_LEN]


def _decode_result_id(result_id: str) -> Optional[dict]:
    if not result_id:
        return None
    try:
        data = json.loads(result_id)
        return {
            "family_id": int(data["f"]),
            "category_id": int(data["c"]),
            "amount": Decimal(str(data["a"])),
            "description": data.get("d", ""),
            "is_income": bool(data["i"]),
        }
    except (json.JSONDecodeError, KeyError, ValueError, InvalidOperation):
        return None


def _find_category_id(parsed: ParsedTransaction, categories: list) -> Optional[int]:
    keywords_map = INCOME_CATEGORY_KEYWORDS if parsed.is_income else CATEGORY_KEYWORDS
    matched_name = match_category_by_keywords(parsed.description, keywords_map)
    if matched_name is None:
        return None
    for cat in categories:
        if cat.name == matched_name:
            return cat.id
    return None


def _make_result(
    family_id: int,
    category,
    parsed: ParsedTransaction,
) -> InlineQueryResultArticle:
    amount_str = format_amount(parsed.amount)

    if parsed.is_income:
        if parsed.description:
            title = MSG_INLINE_INCOME_TITLE.format(
                amount=amount_str, description=parsed.description
            )
            body = MSG_INLINE_INCOME_BODY.format(
                amount=amount_str, description=parsed.description
            )
        else:
            title = MSG_INLINE_INCOME_TITLE_NO_DESC.format(amount=amount_str)
            body = MSG_INLINE_INCOME_BODY_NO_DESC.format(amount=amount_str)
    else:
        icon = category.icon if category else "📦"
        cat_name = category.name if category else "Прочее"
        if parsed.description:
            title = MSG_INLINE_EXPENSE_TITLE.format(
                amount=amount_str, description=parsed.description
            )
            body = MSG_INLINE_EXPENSE_BODY.format(
                icon=icon, category=cat_name, amount=amount_str, description=parsed.description
            )
        else:
            title = MSG_INLINE_EXPENSE_TITLE_NO_DESC.format(amount=amount_str)
            body = MSG_INLINE_EXPENSE_BODY_NO_DESC.format(
                icon=icon, category=cat_name, amount=amount_str
            )

    result_id = _encode_result_id(
        family_id=family_id,
        category_id=category.id,
        amount=parsed.amount,
        description=parsed.description,
        is_income=parsed.is_income,
    )

    return InlineQueryResultArticle(
        id=result_id,
        title=title,
        description=MSG_INLINE_DESCRIPTION,
        input_message_content=InputTextMessageContent(message_text=body),
    )


def build_inline_results(
    parsed: ParsedTransaction,
    families: list,
    categories: list,
    category_id: Optional[int],
) -> list:
    if len(families) != 1:
        return []

    family = families[0]

    if category_id is not None:
        category = next((c for c in categories if c.id == category_id), None)
        return [_make_result(family.id, category, parsed)]

    return [_make_result(family.id, cat, parsed) for cat in categories]


async def handle_inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.inline_query or not update.effective_user:
        return

    query_text = update.inline_query.query.strip()
    parsed = parse_transaction_text(query_text) if query_text else None

    if parsed is None:
        await update.inline_query.answer(
            results=[],
            is_personal=True,
            cache_time=5,
            button=InlineQueryResultsButton(
                text=MSG_INLINE_NO_PARSE, start_parameter="start"
            ),
        )
        return

    telegram_id = update.effective_user.id

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            await update.inline_query.answer(
                results=[],
                is_personal=True,
                cache_time=5,
                button=InlineQueryResultsButton(
                    text=MSG_INLINE_NOT_REGISTERED, start_parameter="start"
                ),
            )
            return

        families = await crud.get_user_families(session, user.id)
        if not families or len(families) != 1:
            await update.inline_query.answer(
                results=[], is_personal=True, cache_time=5
            )
            return

        family = families[0]
        cat_type = CategoryTypeEnum.INCOME if parsed.is_income else CategoryTypeEnum.EXPENSE
        all_categories = await crud.get_family_categories(session, family.id)
        categories = [c for c in all_categories if c.category_type == cat_type]

        category_id = _find_category_id(parsed, categories)
        results = build_inline_results(parsed, families, categories, category_id)

        await update.inline_query.answer(
            results=results, is_personal=True, cache_time=5
        )


async def handle_chosen_inline_result(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.chosen_inline_result or not update.effective_user:
        return

    result_id = update.chosen_inline_result.result_id
    data = _decode_result_id(result_id)
    if data is None:
        logger.warning(f"Could not decode inline result_id: {result_id!r}")
        return

    telegram_id = update.effective_user.id

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            logger.warning(f"Inline chosen result: user not found (telegram_id={telegram_id})")
            return

        if data["is_income"]:
            await crud.create_income(
                session,
                user_id=user.id,
                family_id=data["family_id"],
                category_id=data["category_id"],
                amount=data["amount"],
                description=data["description"] or None,
            )
            await track_event(session, user_id=user.id, event_type=EVENT_INLINE_EXPENSE, metadata={"amount": str(data["amount"])})
            logger.info(
                f"Inline income saved: user={user.id}, "
                f"amount={data['amount']}, desc='{data['description']}'"
            )
        else:
            await crud.create_expense(
                session,
                user_id=user.id,
                family_id=data["family_id"],
                category_id=data["category_id"],
                amount=data["amount"],
                description=data["description"] or None,
            )
            await track_event(session, user_id=user.id, event_type=EVENT_INLINE_EXPENSE, metadata={"amount": str(data["amount"])})
            logger.info(
                f"Inline expense saved: user={user.id}, "
                f"amount={data['amount']}, desc='{data['description']}'"
            )


inline_query_handler = InlineQueryHandler(handle_inline_query)
chosen_inline_result_handler = ChosenInlineResultHandler(handle_chosen_inline_result)
