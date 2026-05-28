"""Telegram Stars payment handler for Premium unlock."""

import logging

from telegram import LabeledPrice, Update
from telegram.ext import ContextTypes

from bot.database import crud, get_db
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_PREMIUM_ACTIVATED,
    MSG_PREMIUM_ALREADY_ACTIVE,
    MSG_PREMIUM_UPGRADE,
    PREMIUM_STARS_PRICE,
)
from bot.utils.helpers import get_user_id
from bot.utils.premium import build_upgrade_keyboard

logger = logging.getLogger(__name__)

PREMIUM_PAYLOAD = "premium_unlock"


async def premium_buy_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle the 'Buy Premium' button press — send Telegram Stars invoice."""
    query = update.callback_query
    if not query:
        return
    await query.answer()

    user_id = await get_user_id(update, context)
    if not user_id:
        return

    async for session in get_db():
        user = await crud.get_user_by_id(session, user_id)
        if user and user.is_premium:
            await query.edit_message_text(MSG_PREMIUM_ALREADY_ACTIVE)
            return

    if not update.effective_chat:
        return

    await context.bot.send_invoice(
        chat_id=update.effective_chat.id,
        title="Premium",
        description="Разблокировать все функции Family Finance Bot навсегда",
        payload=PREMIUM_PAYLOAD,
        currency="XTR",
        prices=[LabeledPrice("Premium", PREMIUM_STARS_PRICE)],
    )


async def handle_pre_checkout(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Approve the pre-checkout query."""
    query = update.pre_checkout_query
    if not query:
        return
    if query.invoice_payload == PREMIUM_PAYLOAD:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="Неизвестный платёж.")


async def handle_successful_payment(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Process successful Telegram Stars payment — activate premium."""
    user_id = await get_user_id(update, context)
    if not user_id:
        return

    async for session in get_db():
        user = await crud.get_user_by_id(session, user_id)
        if not user:
            return
        await crud.set_user_premium(session, user.id)

    logger.info(f"Premium activated for user {user_id}")

    if not update.message:
        return

    await update.message.reply_text(
        MSG_PREMIUM_ACTIVATED,
        parse_mode=HTML_PARSE_MODE,
    )
