"""Feedback utilities for milestone-triggered user feedback."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database import crud


async def should_show_feedback(
    session: AsyncSession,
    user_id: int,
    trigger_type: str,
    entity_id: int = 0,
) -> bool:
    existing = await crud.get_feedback_by_user_trigger(
        session, user_id, trigger_type, entity_id
    )
    return existing is None


def build_feedback_keyboard(
    trigger_type: str, entity_id: int = 0
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "👍", callback_data=f"feedback_pos_{trigger_type}_{entity_id}"
                ),
                InlineKeyboardButton(
                    "👎", callback_data=f"feedback_neg_{trigger_type}_{entity_id}"
                ),
            ]
        ]
    )


def append_feedback_row(
    existing_keyboard: InlineKeyboardMarkup,
    trigger_type: str,
    entity_id: int = 0,
) -> InlineKeyboardMarkup:
    fb_kb = build_feedback_keyboard(trigger_type, entity_id)
    rows = list(existing_keyboard.inline_keyboard) + list(fb_kb.inline_keyboard)
    return InlineKeyboardMarkup(rows)
