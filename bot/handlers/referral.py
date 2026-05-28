"""Referral sharing: surfaces each user's personal ref_ deep link."""

import logging

from telegram import Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from bot.database import crud, get_db
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_SHARE_REFERRAL,
    REFERRAL_BONUS_TRANSACTIONS,
)
from bot.utils.helpers import answer_query_safely, build_referral_link
from bot.utils.keyboards import get_back_button, get_home_button

logger = logging.getLogger(__name__)


async def _build_referral_text(context, telegram_id: int) -> str:
    """Resolve the user's internal id and render their referral invite message."""
    user = None
    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
    if user is None:
        return ""
    bot_info = await context.bot.get_me()
    referral_link = build_referral_link(bot_info.username, user.id)
    return MSG_SHARE_REFERRAL.format(
        bonus=REFERRAL_BONUS_TRANSACTIONS, referral_link=referral_link
    )


async def share_referral_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Render the personal referral link from the 'More...' menu button."""
    if not update.callback_query or not update.effective_user:
        return
    await answer_query_safely(update.callback_query)

    text = await _build_referral_text(context, update.effective_user.id)
    if not text:
        await update.callback_query.edit_message_text(
            "❌ Не удалось получить ссылку. Попробуй позже.",
            reply_markup=get_home_button(),
        )
        return

    await update.callback_query.edit_message_text(
        text, parse_mode=HTML_PARSE_MODE, reply_markup=get_back_button("more_menu")
    )


async def referral_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/invite — render the user's personal referral link."""
    if not update.message or not update.effective_user:
        return

    text = await _build_referral_text(context, update.effective_user.id)
    if not text:
        await update.message.reply_text(
            "❌ Не удалось получить ссылку. Попробуй позже.",
            reply_markup=get_home_button(),
        )
        return

    await update.message.reply_text(
        text, parse_mode=HTML_PARSE_MODE, reply_markup=get_back_button("more_menu")
    )


referral_command_handler = CommandHandler("invite", referral_command)
share_referral_handler = CallbackQueryHandler(
    share_referral_callback, pattern="^share_referral$"
)
