"""Handler for free-text expense/income messages.

Registered AFTER all ConversationHandlers so it never intercepts
messages meant for active conversations.
"""

import logging
from decimal import Decimal
from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, ContextTypes, MessageHandler, filters

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_FIRST_EXPENSE_CELEBRATION_TEXT,
    MSG_TEXT_EXPENSE_SAVED,
    MSG_TEXT_EXPENSE_SAVED_NO_DESC,
    MSG_TEXT_EXPENSE_SELECT_CATEGORY,
    MSG_TEXT_EXPENSE_SELECT_FAMILY,
    MSG_TEXT_INCOME_SAVED,
    MSG_TEXT_INCOME_SAVED_NO_DESC,
)
from bot.utils.formatters import format_amount
from bot.utils.helpers import notify_expense_to_family, notify_income_to_family
from bot.utils.text_parser import (
    ParsedTransaction,
    parse_transaction_text,
    resolve_category_id,
)

from bot.utils.analytics import track_event, EVENT_FIRST_EXPENSE, EVENT_TEXT_EXPENSE
from bot.utils.constants import FEEDBACK_TRIGGER_10TH_EXPENSE, MSG_FEEDBACK_10TH_EXPENSE
from bot.utils.feedback import build_feedback_keyboard, should_show_feedback
from bot.handlers.feedback import handle_feedback_comment_text

logger = logging.getLogger(__name__)


async def _resolve_user_id(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> Optional[int]:
    user_id = (context.user_data or {}).get("user_id")
    if user_id:
        return user_id
    if not update.effective_user:
        return None
    telegram_id = update.effective_user.id
    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if user and context.user_data is not None:
            context.user_data["user_id"] = user.id
            context.user_data["telegram_id"] = telegram_id
            return user.id
    return None


async def handle_text_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.message or not update.message.text or not update.effective_user:
        return
    if context.user_data is None:
        return

    if context.user_data.get("awaiting_feedback_comment"):
        await handle_feedback_comment_text(update, context)
        return

    parsed = parse_transaction_text(update.message.text)
    if parsed is None:
        return

    user_id = await _resolve_user_id(update, context)
    if not user_id:
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)
        if not families:
            return

        if len(families) == 1:
            family = families[0]
        else:
            context.user_data["text_expense_parsed"] = {
                "amount": str(parsed.amount),
                "description": parsed.description,
                "is_income": parsed.is_income,
            }
            buttons = [
                [
                    InlineKeyboardButton(
                        f"👨‍👩‍👧 {f.name}", callback_data=f"text_family_{f.id}"
                    )
                ]
                for f in families
            ]
            keyboard = InlineKeyboardMarkup(buttons)
            await update.message.reply_text(
                MSG_TEXT_EXPENSE_SELECT_FAMILY.format(
                    amount=format_amount(parsed.amount),
                    description=parsed.description or "—",
                ),
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
            return

        cat_type = (
            CategoryTypeEnum.INCOME if parsed.is_income else CategoryTypeEnum.EXPENSE
        )
        categories = await crud.get_family_categories(session, family.id)
        categories = [c for c in categories if c.category_type == cat_type]

        category_id = await resolve_category_id(
            session, user_id, family.id, parsed, categories
        )

        if category_id is None:
            context.user_data["text_expense_parsed"] = {
                "amount": str(parsed.amount),
                "description": parsed.description,
                "is_income": parsed.is_income,
                "family_id": family.id,
            }
            buttons = [
                [
                    InlineKeyboardButton(
                        f"{c.icon} {c.name}", callback_data=f"text_cat_{c.id}"
                    )
                ]
                for c in categories
            ]
            keyboard = InlineKeyboardMarkup(buttons)
            await update.message.reply_text(
                MSG_TEXT_EXPENSE_SELECT_CATEGORY.format(
                    amount=format_amount(parsed.amount),
                    description=parsed.description or "—",
                ),
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
            return

        await _save_and_reply(
            update,
            context,
            session,
            user_id,
            family.id,
            category_id,
            parsed,
            categories,
        )


async def _save_and_reply(
    update, context, session, user_id, family_id, category_id, parsed, categories
) -> None:
    category = next((c for c in categories if c.id == category_id), None)

    if parsed.is_income:
        income = await crud.create_income(
            session,
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_income_to_family(context.bot, income, family_members)
        if parsed.description:
            msg = MSG_TEXT_INCOME_SAVED.format(
                amount=format_amount(parsed.amount), description=parsed.description
            )
        else:
            msg = MSG_TEXT_INCOME_SAVED_NO_DESC.format(
                amount=format_amount(parsed.amount)
            )
    else:
        expense = await crud.create_expense(
            session,
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_expense_to_family(context.bot, expense, family_members)
        from bot.utils.budget_checker import check_budget_after_expense

        await check_budget_after_expense(context.bot, session, family_id, category_id)
        icon = category.icon if category else "📦"
        cat_name = category.name if category else "Прочее"
        if parsed.description:
            msg = MSG_TEXT_EXPENSE_SAVED.format(
                icon=icon,
                category=cat_name,
                amount=format_amount(parsed.amount),
                description=parsed.description,
            )
        else:
            msg = MSG_TEXT_EXPENSE_SAVED_NO_DESC.format(
                icon=icon, category=cat_name, amount=format_amount(parsed.amount)
            )

    # Check if this is the user's first expense
    feedback_keyboard = None
    if not parsed.is_income:
        expense_count = await crud.get_user_expense_count(session, user_id)
        if expense_count == 1:
            msg = MSG_FIRST_EXPENSE_CELEBRATION_TEXT.format(expense_line=msg)
            await track_event(
                session,
                user_id=user_id,
                event_type=EVENT_FIRST_EXPENSE,
                metadata={"via": "text"},
            )
        elif expense_count == 10:
            if await should_show_feedback(
                session, user_id, FEEDBACK_TRIGGER_10TH_EXPENSE
            ):
                feedback_keyboard = build_feedback_keyboard(
                    FEEDBACK_TRIGGER_10TH_EXPENSE
                )
                msg += MSG_FEEDBACK_10TH_EXPENSE

    await track_event(
        session,
        user_id=user_id,
        event_type=EVENT_TEXT_EXPENSE,
        metadata={"amount": str(parsed.amount)},
    )

    await update.message.reply_text(
        msg, parse_mode=HTML_PARSE_MODE, reply_markup=feedback_keyboard
    )
    kind = "income" if parsed.is_income else "expense"
    logger.info(
        f"Text {kind}: user={user_id}, "
        f"amount={parsed.amount}, desc='{parsed.description}'"
    )


async def text_family_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.callback_query or not update.effective_user:
        return
    if context.user_data is None:
        return
    query = update.callback_query
    await query.answer()
    data = context.user_data.get("text_expense_parsed")
    if not data:
        await query.edit_message_text("❌ Данные устарели, попробуйте снова.")
        return
    if query.data is None:
        return
    family_id = int(query.data.replace("text_family_", ""))
    user_id = context.user_data.get("user_id")
    if user_id is None:
        return
    parsed = ParsedTransaction(
        amount=Decimal(data["amount"]),
        description=data["description"],
        is_income=data["is_income"],
    )
    cat_type = CategoryTypeEnum.INCOME if parsed.is_income else CategoryTypeEnum.EXPENSE

    async for session in get_db():
        categories = await crud.get_family_categories(session, family_id)
        categories = [c for c in categories if c.category_type == cat_type]
        category_id = await resolve_category_id(
            session, user_id, family_id, parsed, categories
        )
        if category_id is None:
            context.user_data["text_expense_parsed"]["family_id"] = family_id
            buttons = [
                [
                    InlineKeyboardButton(
                        f"{c.icon} {c.name}", callback_data=f"text_cat_{c.id}"
                    )
                ]
                for c in categories
            ]
            keyboard = InlineKeyboardMarkup(buttons)
            await query.edit_message_text(
                MSG_TEXT_EXPENSE_SELECT_CATEGORY.format(
                    amount=format_amount(parsed.amount),
                    description=parsed.description or "—",
                ),
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
            return
        await _save_and_reply_callback(
            update,
            context,
            session,
            user_id,
            family_id,
            category_id,
            parsed,
            categories,
        )
    context.user_data.pop("text_expense_parsed", None)


async def text_category_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.callback_query or not update.effective_user:
        return
    if context.user_data is None:
        return
    query = update.callback_query
    await query.answer()
    data = context.user_data.get("text_expense_parsed")
    if not data:
        await query.edit_message_text("❌ Данные устарели, попробуйте снова.")
        return
    if query.data is None:
        return
    category_id = int(query.data.replace("text_cat_", ""))
    family_id = data.get("family_id")
    user_id = context.user_data.get("user_id")
    parsed = ParsedTransaction(
        amount=Decimal(data["amount"]),
        description=data["description"],
        is_income=data["is_income"],
    )

    async for session in get_db():
        categories = await crud.get_family_categories(session, family_id)
        await _save_and_reply_callback(
            update,
            context,
            session,
            user_id,
            family_id,
            category_id,
            parsed,
            categories,
        )
    context.user_data.pop("text_expense_parsed", None)


async def _save_and_reply_callback(
    update, context, session, user_id, family_id, category_id, parsed, categories
) -> None:
    category = next((c for c in categories if c.id == category_id), None)
    if parsed.is_income:
        income = await crud.create_income(
            session,
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_income_to_family(context.bot, income, family_members)
        if parsed.description:
            msg = MSG_TEXT_INCOME_SAVED.format(
                amount=format_amount(parsed.amount), description=parsed.description
            )
        else:
            msg = MSG_TEXT_INCOME_SAVED_NO_DESC.format(
                amount=format_amount(parsed.amount)
            )
    else:
        expense = await crud.create_expense(
            session,
            user_id=user_id,
            family_id=family_id,
            category_id=category_id,
            amount=parsed.amount,
            description=parsed.description or None,
        )
        family_members = await crud.get_family_members(session, family_id)
        await notify_expense_to_family(context.bot, expense, family_members)
        from bot.utils.budget_checker import check_budget_after_expense

        await check_budget_after_expense(context.bot, session, family_id, category_id)
        icon = category.icon if category else "📦"
        cat_name = category.name if category else "Прочее"
        if parsed.description:
            msg = MSG_TEXT_EXPENSE_SAVED.format(
                icon=icon,
                category=cat_name,
                amount=format_amount(parsed.amount),
                description=parsed.description,
            )
        else:
            msg = MSG_TEXT_EXPENSE_SAVED_NO_DESC.format(
                icon=icon, category=cat_name, amount=format_amount(parsed.amount)
            )
    # Check if this is the user's first expense
    feedback_keyboard = None
    if not parsed.is_income:
        expense_count = await crud.get_user_expense_count(session, user_id)
        if expense_count == 1:
            msg = MSG_FIRST_EXPENSE_CELEBRATION_TEXT.format(expense_line=msg)
            await track_event(
                session,
                user_id=user_id,
                event_type=EVENT_FIRST_EXPENSE,
                metadata={"via": "text"},
            )
        elif expense_count == 10:
            if await should_show_feedback(
                session, user_id, FEEDBACK_TRIGGER_10TH_EXPENSE
            ):
                feedback_keyboard = build_feedback_keyboard(
                    FEEDBACK_TRIGGER_10TH_EXPENSE
                )
                msg += MSG_FEEDBACK_10TH_EXPENSE

    await track_event(
        session,
        user_id=user_id,
        event_type=EVENT_TEXT_EXPENSE,
        metadata={"amount": str(parsed.amount)},
    )
    await update.callback_query.edit_message_text(
        msg, parse_mode=HTML_PARSE_MODE, reply_markup=feedback_keyboard
    )


text_expense_handler = MessageHandler(
    filters.TEXT & ~filters.COMMAND, handle_text_message
)
text_family_callback_handler = CallbackQueryHandler(
    text_family_selected, pattern=r"^text_family_\d+$"
)
text_category_callback_handler = CallbackQueryHandler(
    text_category_selected, pattern=r"^text_cat_\d+$"
)
