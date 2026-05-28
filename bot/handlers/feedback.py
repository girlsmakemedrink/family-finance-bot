"""Handlers for in-bot feedback buttons and comment flow."""

import logging
import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, ContextTypes

from bot.database import crud, get_db
from bot.utils.analytics import (
    EVENT_FEEDBACK_NEGATIVE,
    EVENT_FEEDBACK_POSITIVE,
    track_event,
)
from bot.utils.constants import (
    FEEDBACK_COMPLAINT_LABELS,
    HTML_PARSE_MODE,
    MSG_FEEDBACK_ASK_COMMENT,
    MSG_FEEDBACK_COMMENT_SAVED,
    MSG_FEEDBACK_NO_THANKS,
    MSG_FEEDBACK_POSITIVE_ASK_COMMENT,
    MSG_FEEDBACK_SELECT_COMPLAINT,
    MSG_FEEDBACK_THANKS_NEGATIVE,
    MSG_FEEDBACK_THANKS_POSITIVE,
    MSG_FEEDBACK_WANT_COMMENT,
    MSG_FEEDBACK_WRITE_BUTTON,
)
from bot.utils.helpers import answer_query_safely

logger = logging.getLogger(__name__)


def _parse_feedback_callback(data: str) -> tuple:
    # feedback_pos_trigger_entity or feedback_neg_trigger_entity
    prefix = "feedback_pos_" if data.startswith("feedback_pos_") else "feedback_neg_"
    rest = data[len(prefix) :]
    last_underscore = rest.rfind("_")
    trigger_type = rest[:last_underscore]
    entity_id = int(rest[last_underscore + 1 :])
    return prefix.rstrip("_").split("_")[-1], trigger_type, entity_id


async def handle_feedback_positive(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query or query.data is None or not update.effective_user:
        return
    await answer_query_safely(query)

    _, trigger_type, entity_id = _parse_feedback_callback(query.data)
    telegram_id = update.effective_user.id

    feedback_id = None
    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            return

        existing = await crud.get_feedback_by_user_trigger(
            session, user.id, trigger_type, entity_id
        )
        if existing:
            return

        fb = await crud.create_feedback(
            session,
            user_id=user.id,
            trigger_type=trigger_type,
            trigger_entity_id=entity_id,
            is_positive=True,
        )
        await track_event(
            session,
            user_id=user.id,
            event_type=EVENT_FEEDBACK_POSITIVE,
            metadata={"trigger": trigger_type},
        )
        feedback_id = fb.id

    if feedback_id is None:
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    MSG_FEEDBACK_WRITE_BUTTON,
                    callback_data=f"feedback_comment_{feedback_id}",
                ),
                InlineKeyboardButton(
                    MSG_FEEDBACK_NO_THANKS,
                    callback_data=f"feedback_done_pos_{feedback_id}",
                ),
            ]
        ]
    )

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_POSITIVE_ASK_COMMENT,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    except Exception:
        pass


async def handle_feedback_negative(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query or query.data is None or not update.effective_user:
        return
    await answer_query_safely(query)

    _, trigger_type, entity_id = _parse_feedback_callback(query.data)
    telegram_id = update.effective_user.id

    feedback_id = None
    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)
        if not user:
            return

        existing = await crud.get_feedback_by_user_trigger(
            session, user.id, trigger_type, entity_id
        )
        if existing:
            return

        fb = await crud.create_feedback(
            session,
            user_id=user.id,
            trigger_type=trigger_type,
            trigger_entity_id=entity_id,
            is_positive=False,
        )
        await track_event(
            session,
            user_id=user.id,
            event_type=EVENT_FEEDBACK_NEGATIVE,
            metadata={"trigger": trigger_type},
        )
        feedback_id = fb.id

    if feedback_id is None:
        return

    buttons = [
        [InlineKeyboardButton(label, callback_data=f"feedback_cat_{key}_{feedback_id}")]
        for key, label in FEEDBACK_COMPLAINT_LABELS.items()
    ]
    keyboard = InlineKeyboardMarkup(buttons)

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_SELECT_COMPLAINT,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    except Exception:
        pass


async def handle_complaint_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query or query.data is None:
        return
    await answer_query_safely(query)

    match = re.match(r"^feedback_cat_(\w+)_(\d+)$", query.data)
    if not match:
        return
    category = match.group(1)
    feedback_id = int(match.group(2))

    async for session in get_db():
        fb = await crud.get_feedback_by_id(session, feedback_id)
        if not fb:
            return
        fb.complaint_category = category
        await session.flush()

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    MSG_FEEDBACK_WRITE_BUTTON,
                    callback_data=f"feedback_comment_{feedback_id}",
                ),
                InlineKeyboardButton(
                    MSG_FEEDBACK_NO_THANKS,
                    callback_data=f"feedback_done_{feedback_id}",
                ),
            ]
        ]
    )

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_WANT_COMMENT,
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    except Exception:
        pass


async def handle_feedback_comment_accept(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query or query.data is None:
        return
    await answer_query_safely(query)

    match = re.match(r"^feedback_comment_(\d+)$", query.data)
    if not match:
        return
    feedback_id = int(match.group(1))

    if context.user_data is not None:
        context.user_data["awaiting_feedback_comment"] = feedback_id

    try:
        await query.edit_message_text(
            MSG_FEEDBACK_ASK_COMMENT, parse_mode=HTML_PARSE_MODE
        )
    except Exception:
        pass


async def handle_feedback_comment_decline(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query or query.data is None:
        return
    await answer_query_safely(query)

    is_positive = "feedback_done_pos_" in query.data
    thanks_msg = (
        MSG_FEEDBACK_THANKS_POSITIVE if is_positive else MSG_FEEDBACK_THANKS_NEGATIVE
    )

    try:
        await query.edit_message_text(thanks_msg, parse_mode=HTML_PARSE_MODE)
    except Exception:
        pass


async def handle_feedback_comment_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    feedback_id = (context.user_data or {}).get("awaiting_feedback_comment")
    if not feedback_id:
        return
    if context.user_data is not None:
        context.user_data.pop("awaiting_feedback_comment", None)

    if not update.message or update.message.text is None:
        return
    comment = update.message.text.strip()[:500]

    async for session in get_db():
        await crud.update_feedback_comment(session, feedback_id, comment)

    await update.message.reply_text(
        MSG_FEEDBACK_COMMENT_SAVED, parse_mode=HTML_PARSE_MODE
    )


# ---------------------------------------------------------------------------
# Handler objects for registration in bot/__init__.py
# ---------------------------------------------------------------------------

feedback_positive_handler = CallbackQueryHandler(
    handle_feedback_positive, pattern=r"^feedback_pos_"
)
feedback_negative_handler = CallbackQueryHandler(
    handle_feedback_negative, pattern=r"^feedback_neg_"
)
feedback_complaint_handler = CallbackQueryHandler(
    handle_complaint_category, pattern=r"^feedback_cat_"
)
feedback_comment_accept_handler = CallbackQueryHandler(
    handle_feedback_comment_accept, pattern=r"^feedback_comment_\d+$"
)
feedback_comment_decline_handler = CallbackQueryHandler(
    handle_feedback_comment_decline, pattern=r"^feedback_done_(pos_)?\d+$"
)
