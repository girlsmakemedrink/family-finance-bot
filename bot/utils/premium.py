"""Premium system: limit checks, gate decorator, upgrade prompts."""

import logging
from functools import wraps
from typing import Callable, Optional, TypeVar, cast

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from bot.database import crud
from bot.database.models import User
from bot.utils.constants import (
    FREE_TIER_MAX_CUSTOM_CATEGORIES,
    FREE_TIER_MAX_FAMILIES,
    FREE_TIER_MAX_TRANSACTIONS,
    HTML_PARSE_MODE,
    MSG_CATEGORY_LIMIT,
    MSG_FAMILY_LIMIT,
    MSG_PREMIUM_REQUIRED,
    MSG_PREMIUM_UPGRADE,
    MSG_TRANSACTION_LIMIT,
    PREMIUM_STARS_PRICE,
    REFERRAL_BONUS_TRANSACTIONS,
)

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable)

PAYMENT_CALLBACK = "premium_buy"


def build_upgrade_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("⭐ Купить Premium", callback_data=PAYMENT_CALLBACK)],
            [InlineKeyboardButton("🏠 Главное меню", callback_data="start")],
        ]
    )


def _upgrade_text(detail: str) -> str:
    return detail + MSG_PREMIUM_UPGRADE.format(price=PREMIUM_STARS_PRICE)


async def check_transaction_limit(
    session,
    user: User,
) -> Optional[str]:
    if user.is_premium:
        return None
    count = await crud.get_monthly_transaction_count(session, user.id)
    limit = FREE_TIER_MAX_TRANSACTIONS
    if user.referral_bonus_granted:
        limit += REFERRAL_BONUS_TRANSACTIONS
    if count >= limit:
        return _upgrade_text(MSG_TRANSACTION_LIMIT.format(count=count, limit=limit))
    return None


async def check_family_limit(
    session,
    user: User,
) -> Optional[str]:
    if user.is_premium:
        return None
    families = await crud.get_user_families(session, user.id)
    if len(families) >= FREE_TIER_MAX_FAMILIES:
        return _upgrade_text(
            MSG_FAMILY_LIMIT.format(count=len(families), limit=FREE_TIER_MAX_FAMILIES)
        )
    return None


async def check_category_limit(
    session,
    user: User,
    family_id: int,
) -> Optional[str]:
    if user.is_premium:
        return None
    count = await crud.get_custom_category_count(session, family_id)
    if count >= FREE_TIER_MAX_CUSTOM_CATEGORIES:
        return _upgrade_text(
            MSG_CATEGORY_LIMIT.format(
                count=count, limit=FREE_TIER_MAX_CUSTOM_CATEGORIES
            )
        )
    return None


def premium_required(func: F) -> F:
    """Decorator: blocks non-premium users with an upgrade prompt."""

    @wraps(func)
    async def wrapper(
        update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs
    ):
        from bot.database import get_db
        from bot.utils.helpers import get_user_id

        user_id = await get_user_id(update, context)
        if not user_id:
            return

        async for session in get_db():
            user = await crud.get_user_by_telegram_id(session, user_id)
            if user and user.is_premium:
                return await func(update, context, *args, **kwargs)

        text = MSG_PREMIUM_REQUIRED + MSG_PREMIUM_UPGRADE.format(
            price=PREMIUM_STARS_PRICE
        )
        keyboard = build_upgrade_keyboard()
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(
                text,
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
        elif update.message:
            await update.message.reply_text(
                text,
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )

    return cast(F, wrapper)
