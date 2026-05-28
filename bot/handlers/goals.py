"""Savings goals handlers for the Family Finance Bot.

Covers: listing goals, creating goals (conversation flow), viewing goal details,
adding deposits (conversation flow), editing goals (conversation flow),
deleting goals, and sharing a goal card.
"""

import html
import logging
import re
from datetime import datetime
from decimal import Decimal
from typing import Optional

from telegram import Message, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.database import crud, get_db
from bot.utils.analytics import (
    EVENT_GOAL_COMPLETED,
    EVENT_GOAL_CREATED,
    EVENT_GOAL_DEPOSIT,
    track_event,
)
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MAX_GOAL_NAME_LENGTH,
    MAX_GOALS_PER_FAMILY,
    MSG_GOAL_CONFIRM_DELETE,
    MSG_GOAL_DATE_IN_PAST,
    MSG_GOAL_DELETED,
    MSG_GOAL_DEPOSIT_SAVED,
    MSG_GOAL_EDIT_CHOOSE,
    MSG_GOAL_ENTER_AMOUNT,
    MSG_GOAL_ENTER_DEADLINE,
    MSG_GOAL_ENTER_DEPOSIT,
    MSG_GOAL_ENTER_NAME,
    MSG_GOAL_INVALID_DATE,
    MSG_GOAL_LIMIT_REACHED,
    MSG_GOAL_NAME_TOO_LONG,
    MSG_GOAL_SELECT_FAMILY,
    MSG_GOAL_COMPLETED,
    MSG_GOAL_CREATED,
    MSG_GOAL_SHARE_CARD,
    MSG_GOALS_EMPTY,
    MSG_GOALS_NO_FAMILY,
    MSG_GOALS_TITLE,
)
from bot.utils.formatters import format_amount, format_progress_bar
from bot.utils.helpers import (
    end_conversation_and_route,
    end_conversation_silently,
    get_user_id,
    safe_html,
)
from bot.utils.constants import FEEDBACK_TRIGGER_GOAL_COMPLETED
from bot.utils.feedback import append_feedback_row, should_show_feedback
from bot.utils.keyboards import HOME_BUTTON, build_inline_keyboard
from bot.utils.message_utils import MessageHandler as MsgHandler, ValidationHelper
from bot.utils.navigation import NavigationManager, STATE_GOALS

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Conversation state constants
# ---------------------------------------------------------------------------

# create_goal_handler states
GOAL_SELECT_FAMILY, GOAL_ENTER_NAME, GOAL_ENTER_AMOUNT, GOAL_ENTER_DEADLINE = range(4)

# deposit_handler state
DEPOSIT_ENTER_AMOUNT = 0

# edit_goal_handler state
EDIT_WAITING_VALUE = 0

# ---------------------------------------------------------------------------
# Fallback routing pattern — any main-nav callback ends the conversation
# and routes the user to the appropriate section.
# ---------------------------------------------------------------------------
MAIN_NAV_PATTERN_GOALS = (
    "^(start|categories|settings|help|add_expense|add_income|my_expenses|"
    "family_expenses|my_families|create_family|join_family|family_settings|"
    "stats_start|quick_expense|search|goals)$"
)


# ===========================================================================
# Helper functions
# ===========================================================================


async def _get_user_id_from_context(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> Optional[int]:
    """Thin wrapper so handlers can call a single function."""
    return await get_user_id(update, context)


def _build_goals_list_text(goals: list, family_name: str) -> str:
    """Build HTML text for the goals list screen."""
    lines = [f"{MSG_GOALS_TITLE}\n<b>{safe_html(family_name)}</b>\n"]

    for goal in goals:
        pct = 0
        if goal.target_amount > 0:
            pct = min(int(goal.current_amount / goal.target_amount * 100), 100)
        bar = format_progress_bar(goal.current_amount, goal.target_amount, width=15)
        deadline_str = ""
        if goal.deadline:
            deadline_str = f" • 📅 до {goal.deadline.strftime('%d.%m.%Y')}"
        status = "✅" if not goal.is_active else "🎯"
        lines.append(
            f"{status} <b>{safe_html(goal.name)}</b>\n"
            f"   {format_amount(goal.current_amount)} / {format_amount(goal.target_amount)} "
            f"({pct}%){deadline_str}\n"
            f"   <code>{bar}</code>\n"
        )

    return "\n".join(lines)


def _build_goals_list_keyboard(goals: list, family_id: int):
    """Build inline keyboard for goals list."""
    buttons = []

    for goal in goals:
        label = f"{'✅' if not goal.is_active else '🎯'} {goal.name}"
        buttons.append([(label, f"goal_{goal.id}")])

    buttons.append([("➕ Новая цель", f"create_goal_{family_id}")])
    buttons.append([HOME_BUTTON])

    return build_inline_keyboard(buttons)


def _build_goal_detail_text(goal, deposits: list) -> str:
    """Build HTML text for the goal detail screen."""
    pct = 0
    if goal.target_amount > 0:
        pct = min(int(goal.current_amount / goal.target_amount * 100), 100)
    bar = format_progress_bar(goal.current_amount, goal.target_amount, width=20)

    status = "✅ Выполнена" if not goal.is_active else "В процессе"
    deadline_str = ""
    if goal.deadline:
        deadline_str = f"\n📅 <b>Дедлайн:</b> {goal.deadline.strftime('%d.%m.%Y')}"
    created_by = safe_html(goal.created_by.name) if goal.created_by else "—"
    family_name = safe_html(goal.family.name) if goal.family else "—"

    lines = [
        f"🎯 <b>{safe_html(goal.name)}</b>\n",
        f"👨‍👩‍👧‍👦 Семья: {family_name}",
        f"👤 Создал: {created_by}",
        f"📊 Статус: {status}",
        f"💰 <b>Накоплено:</b> {format_amount(goal.current_amount)} / {format_amount(goal.target_amount)} ({pct}%)",
        f"<code>{bar}</code>{deadline_str}",
    ]

    if deposits:
        lines.append("\n📋 <b>Последние взносы:</b>")
        for dep in deposits:
            user_name = safe_html(dep.user.name) if dep.user else "—"
            date_str = dep.created_at.strftime("%d.%m")
            lines.append(f"  • {format_amount(dep.amount)} — {user_name} ({date_str})")

    return "\n".join(lines)


def _build_goal_detail_keyboard(goal):
    """Build inline keyboard for goal detail screen."""
    buttons = []

    if goal.is_active:
        buttons.append([("💸 Внести взнос", f"deposit_{goal.id}")])
        buttons.append([("✏️ Редактировать", f"edit_goal_{goal.id}")])

    buttons.append([("🗑 Удалить цель", f"goal_delete_{goal.id}")])
    buttons.append([("📤 Поделиться", f"goal_share_{goal.id}")])
    buttons.append([("◀️ Назад", "goals_list"), HOME_BUTTON])

    return build_inline_keyboard(buttons)


# ===========================================================================
# Goals list handlers
# ===========================================================================


async def goals_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /goals command — show goals for user's families."""
    user_id = await _get_user_id_from_context(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_GOALS_NO_FAMILY)
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)

        if not families:
            await MsgHandler.send_or_edit(update, MSG_GOALS_NO_FAMILY)
            return

        if len(families) == 1:
            if context.user_data is not None:
                context.user_data["goals_family_id"] = families[0].id
            await _show_goals(update, context, families[0].id)
        else:
            # Multiple families — ask which one
            buttons = [
                [(safe_html(fam.name), f"goals_fam_{fam.id}")] for fam in families
            ]
            buttons.append([HOME_BUTTON])
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update,
                MSG_GOAL_SELECT_FAMILY,
                reply_markup=keyboard,
            )


async def goals_list_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle `goals_list` callback — return to goals list."""
    query = update.callback_query
    if query:
        await query.answer()

    family_id = (context.user_data or {}).get("goals_family_id")
    if not family_id:
        await goals_command(update, context)
        return

    await _show_goals(update, context, family_id)


async def _show_goals(
    update: Update, context: ContextTypes.DEFAULT_TYPE, family_id: int
) -> None:
    """Render the goals list for the given family."""
    NavigationManager.push_state(context, STATE_GOALS)
    if context.user_data is not None:
        context.user_data["goals_family_id"] = family_id

    async for session in get_db():
        family = await crud.get_family_by_id(session, family_id)
        if not family:
            await MsgHandler.send_or_edit(update, MSG_GOALS_NO_FAMILY)
            return

        goals = await crud.get_family_goals(session, family_id, active_only=False)

        if not goals:
            buttons = [
                [("➕ Создать цель", f"create_goal_{family_id}")],
                [HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update,
                f"{MSG_GOALS_TITLE}\n<b>{safe_html(family.name)}</b>\n\n{MSG_GOALS_EMPTY}",
                reply_markup=keyboard,
            )
            return

        text = _build_goals_list_text(goals, family.name)
        keyboard = _build_goals_list_keyboard(goals, family_id)
        await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def goals_family_select(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle family selection for goals (`goals_fam_<id>` callback)."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        family_id = int(query.data.replace("goals_fam_", ""))
        if context.user_data is not None:
            context.user_data["goals_family_id"] = family_id
        await _show_goals(update, context, family_id)


# ===========================================================================
# Goal detail handler
# ===========================================================================


async def goal_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle `goal_<id>` callback — show goal detail."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        goal_id = int(query.data.replace("goal_", ""))

        async for session in get_db():
            goal = await crud.get_goal_by_id(session, goal_id)
            if not goal:
                await query.edit_message_text("❌ Цель не найдена.")
                return

            deposits = await crud.get_goal_deposits(session, goal_id, limit=5)
            # Eagerly load user names
            for dep in deposits:
                _ = dep.user.name if dep.user else None

            text = _build_goal_detail_text(goal, deposits)
            keyboard = _build_goal_detail_keyboard(goal)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


# ===========================================================================
# Share handler
# ===========================================================================


async def goal_share(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle `goal_share_<id>` callback — send shareable goal card."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        goal_id = int(query.data.replace("goal_share_", ""))

        async for session in get_db():
            goal = await crud.get_goal_by_id(session, goal_id)
            if not goal:
                await query.edit_message_text("❌ Цель не найдена.")
                return

            pct = 0
            if goal.target_amount > 0:
                pct = min(int(goal.current_amount / goal.target_amount * 100), 100)
            bar = format_progress_bar(goal.current_amount, goal.target_amount, width=20)
            deadline_line = ""
            if goal.deadline:
                deadline_line = f"📅 до {goal.deadline.strftime('%d.%m.%Y')}\n"

            card = MSG_GOAL_SHARE_CARD.format(
                name=safe_html(goal.name),
                current=format_amount(goal.current_amount),
                target=format_amount(goal.target_amount),
                pct=pct,
                bar=f"<code>{bar}</code>",
                deadline_line=deadline_line,
            )

            # Send as a new message so it can be easily forwarded
            msg = query.message
            if isinstance(msg, Message):
                await msg.reply_text(card, parse_mode=HTML_PARSE_MODE)


# ===========================================================================
# Delete handlers
# ===========================================================================


async def goal_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle `goal_delete_<id>` callback — ask for confirmation."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        goal_id = int(query.data.replace("goal_delete_", ""))

        async for session in get_db():
            goal = await crud.get_goal_by_id(session, goal_id)
            if not goal:
                await query.edit_message_text("❌ Цель не найдена.")
                return

            if context.user_data is not None:
                context.user_data["delete_goal_id"] = goal_id
            text = MSG_GOAL_CONFIRM_DELETE.format(name=safe_html(goal.name))
            buttons = [
                [
                    ("✅ Да, удалить", f"goal_confirm_delete_{goal_id}"),
                    ("❌ Отмена", f"goal_{goal_id}"),
                ]
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def goal_confirm_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle `goal_confirm_delete_<id>` callback — perform deletion."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        goal_id = int(query.data.replace("goal_confirm_delete_", ""))

        async for session in get_db():
            goal = await crud.get_goal_by_id(session, goal_id)
            goal_name = goal.name if goal else "?"
            deleted = await crud.delete_goal(session, goal_id)
            await session.commit()

            if deleted:
                await _show_goals_after_action(
                    update, context, MSG_GOAL_DELETED.format(name=safe_html(goal_name))
                )
            else:
                await query.edit_message_text("❌ Цель не найдена или уже удалена.")


async def _show_goals_after_action(
    update: Update, context: ContextTypes.DEFAULT_TYPE, notice: str
) -> None:
    """Send notice then re-render the goals list."""
    family_id = (context.user_data or {}).get("goals_family_id")

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                notice, parse_mode=HTML_PARSE_MODE
            )
        except Exception:
            pass

    if family_id:
        await _show_goals(update, context, family_id)


# ===========================================================================
# Create goal ConversationHandler flow
# ===========================================================================


async def create_goal_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Entry point for create-goal flow, triggered by `create_goal_<family_id>`."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        # Extract family_id from callback
        match = re.search(r"create_goal_(\d+)", query.data)
        if match:
            family_id = int(match.group(1))
            if context.user_data is not None:
                context.user_data["new_goal_family_id"] = family_id
                context.user_data["goals_family_id"] = family_id
            await MsgHandler.send_or_edit(update, MSG_GOAL_ENTER_NAME)
            return GOAL_ENTER_NAME

    # Triggered via /newgoal command — need to pick family
    user_id = await _get_user_id_from_context(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_GOALS_NO_FAMILY)
        return ConversationHandler.END

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)

    if not families:
        await MsgHandler.send_or_edit(update, MSG_GOALS_NO_FAMILY)
        return ConversationHandler.END

    if len(families) == 1:
        if context.user_data is not None:
            context.user_data["new_goal_family_id"] = families[0].id
            context.user_data["goals_family_id"] = families[0].id
        await MsgHandler.send_or_edit(update, MSG_GOAL_ENTER_NAME)
        return GOAL_ENTER_NAME

    buttons = [[(safe_html(fam.name), f"new_goal_fam_{fam.id}")] for fam in families]
    buttons.append([HOME_BUTTON])
    keyboard = build_inline_keyboard(buttons)
    await MsgHandler.send_or_edit(update, MSG_GOAL_SELECT_FAMILY, reply_markup=keyboard)
    return GOAL_SELECT_FAMILY


async def create_goal_family_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle family selection during goal creation flow."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        family_id = int(query.data.replace("new_goal_fam_", ""))
        if context.user_data is not None:
            context.user_data["new_goal_family_id"] = family_id
            context.user_data["goals_family_id"] = family_id
        await MsgHandler.send_or_edit(update, MSG_GOAL_ENTER_NAME)
        return GOAL_ENTER_NAME

    return ConversationHandler.END


async def create_goal_name_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Receive the goal name text."""
    if not update.message:
        return GOAL_ENTER_NAME
    name = (update.message.text or "").strip()

    if not name:
        await update.message.reply_text(
            "❌ Пожалуйста, введи название цели.", parse_mode=HTML_PARSE_MODE
        )
        return GOAL_ENTER_NAME

    if len(name) > MAX_GOAL_NAME_LENGTH:
        await update.message.reply_text(
            MSG_GOAL_NAME_TOO_LONG.format(max=MAX_GOAL_NAME_LENGTH),
            parse_mode=HTML_PARSE_MODE,
        )
        return GOAL_ENTER_NAME

    if context.user_data is not None:
        context.user_data["new_goal_name"] = name
    await update.message.reply_text(MSG_GOAL_ENTER_AMOUNT, parse_mode=HTML_PARSE_MODE)
    return GOAL_ENTER_AMOUNT


async def create_goal_amount_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Receive the target amount text."""
    if not update.message:
        return GOAL_ENTER_AMOUNT
    text = (update.message.text or "").strip()
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)

    if not is_valid:
        await update.message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
        return GOAL_ENTER_AMOUNT

    if context.user_data is not None:
        context.user_data["new_goal_amount"] = amount
    buttons = [[("⏭ Пропустить", "goal_skip_deadline")], [HOME_BUTTON]]
    keyboard = build_inline_keyboard(buttons)
    await update.message.reply_text(
        MSG_GOAL_ENTER_DEADLINE, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
    )
    return GOAL_ENTER_DEADLINE


async def create_goal_deadline_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Receive the deadline date text (DD.MM.YYYY)."""
    if not update.message:
        return GOAL_ENTER_DEADLINE
    text = (update.message.text or "").strip()

    try:
        deadline = datetime.strptime(text, "%d.%m.%Y")
    except ValueError:
        await update.message.reply_text(
            MSG_GOAL_INVALID_DATE, parse_mode=HTML_PARSE_MODE
        )
        return GOAL_ENTER_DEADLINE

    if deadline < datetime.utcnow():
        await update.message.reply_text(
            MSG_GOAL_DATE_IN_PAST, parse_mode=HTML_PARSE_MODE
        )
        return GOAL_ENTER_DEADLINE

    if context.user_data is not None:
        context.user_data["new_goal_deadline"] = deadline
    return await _create_goal_finalize(update, context)


async def create_goal_skip_deadline(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle 'skip deadline' button press."""
    query = update.callback_query
    if query:
        await query.answer()
    if context.user_data is not None:
        context.user_data["new_goal_deadline"] = None
    return await _create_goal_finalize(update, context)


async def _create_goal_finalize(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Create the goal in the database and send confirmation."""
    user_id = await _get_user_id_from_context(update, context)
    ud = context.user_data or {}
    family_id = ud.get("new_goal_family_id")
    name = ud.get("new_goal_name", "")
    amount: Decimal = ud.get("new_goal_amount", Decimal("0"))
    deadline: Optional[datetime] = ud.get("new_goal_deadline")

    if not user_id or not family_id:
        await MsgHandler.send_or_edit(update, "❌ Произошла ошибка. Попробуй снова.")
        return ConversationHandler.END

    async for session in get_db():
        # Check active goal limit
        active_count = await crud.count_active_goals(session, family_id)
        if active_count >= MAX_GOALS_PER_FAMILY:
            await MsgHandler.send_or_edit(
                update,
                MSG_GOAL_LIMIT_REACHED.format(limit=MAX_GOALS_PER_FAMILY),
            )
            return ConversationHandler.END

        goal = await crud.create_savings_goal(
            session,
            family_id=family_id,
            created_by_user_id=user_id,
            name=name,
            target_amount=amount,
            deadline=deadline,
        )
        await track_event(session, user_id=user_id, event_type=EVENT_GOAL_CREATED)
        await session.commit()

        text = MSG_GOAL_CREATED.format(
            name=safe_html(name), target=format_amount(amount)
        )
        buttons = [
            [("💸 Первый взнос", f"deposit_{goal.id}")],
            [("◀️ К целям", "goals_list"), HOME_BUTTON],
        ]
        keyboard = build_inline_keyboard(buttons)
        await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)

    # Clean up temp data
    if context.user_data is not None:
        for key in (
            "new_goal_name",
            "new_goal_amount",
            "new_goal_deadline",
            "new_goal_family_id",
        ):
            context.user_data.pop(key, None)

    return ConversationHandler.END


async def cancel_create_goal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel goal creation via /cancel command."""
    if context.user_data is not None:
        for key in (
            "new_goal_name",
            "new_goal_amount",
            "new_goal_deadline",
            "new_goal_family_id",
        ):
            context.user_data.pop(key, None)

    if update.message:
        keyboard = build_inline_keyboard([[("◀️ К целям", "goals_list"), HOME_BUTTON]])
        await update.message.reply_text(
            "❌ Создание цели отменено.",
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    return ConversationHandler.END


# ===========================================================================
# Deposit ConversationHandler flow
# ===========================================================================


async def deposit_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Entry point for deposit flow, triggered by `deposit_<goal_id>`."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        goal_id = int(query.data.replace("deposit_", ""))
        if context.user_data is not None:
            context.user_data["deposit_goal_id"] = goal_id

        async for session in get_db():
            goal = await crud.get_goal_by_id(session, goal_id)
            if not goal:
                await query.edit_message_text("❌ Цель не найдена.")
                return ConversationHandler.END

            await MsgHandler.send_or_edit(
                update,
                MSG_GOAL_ENTER_DEPOSIT.format(name=safe_html(goal.name)),
            )
            return DEPOSIT_ENTER_AMOUNT

    return ConversationHandler.END


async def deposit_amount_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Receive the deposit amount and save it."""
    if not update.message:
        return DEPOSIT_ENTER_AMOUNT
    text = (update.message.text or "").strip()
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)

    if not is_valid or amount is None:
        await update.message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
        return DEPOSIT_ENTER_AMOUNT

    user_id = await _get_user_id_from_context(update, context)
    goal_id = (context.user_data or {}).get("deposit_goal_id")

    if not user_id or not goal_id:
        await update.message.reply_text(
            "❌ Произошла ошибка. Попробуй снова.", parse_mode=HTML_PARSE_MODE
        )
        return ConversationHandler.END

    async for session in get_db():
        goal = await crud.get_goal_by_id(session, goal_id)
        if not goal:
            await update.message.reply_text(
                "❌ Цель не найдена.", parse_mode=HTML_PARSE_MODE
            )
            return ConversationHandler.END

        goal_name = goal.name
        await crud.add_goal_deposit(
            session, goal_id=goal_id, user_id=user_id, amount=amount
        )

        # Re-fetch to see if goal was completed
        updated_goal = await crud.get_goal_by_id(session, goal_id)
        completed = updated_goal is not None and not updated_goal.is_active

        await track_event(session, user_id=user_id, event_type=EVENT_GOAL_DEPOSIT)
        if completed:
            await track_event(session, user_id=user_id, event_type=EVENT_GOAL_COMPLETED)

        await session.commit()

        if completed and updated_goal is not None:
            bar = format_progress_bar(
                updated_goal.current_amount, updated_goal.target_amount
            )
            text = MSG_GOAL_COMPLETED.format(
                name=safe_html(goal_name),
                amount=format_amount(updated_goal.current_amount),
                bar=f"<code>{bar}</code>",
            )
        else:
            text = MSG_GOAL_DEPOSIT_SAVED.format(
                amount=format_amount(amount), name=safe_html(goal_name)
            )

        buttons = [
            [("◀️ К цели", f"goal_{goal_id}"), HOME_BUTTON],
        ]
        keyboard = build_inline_keyboard(buttons)

        if completed and await should_show_feedback(
            session, user_id, FEEDBACK_TRIGGER_GOAL_COMPLETED, entity_id=goal_id
        ):
            keyboard = append_feedback_row(
                keyboard, FEEDBACK_TRIGGER_GOAL_COMPLETED, entity_id=goal_id
            )

        await update.message.reply_text(
            text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
        )

    if context.user_data is not None:
        context.user_data.pop("deposit_goal_id", None)
    return ConversationHandler.END


# ===========================================================================
# Edit goal ConversationHandler flow
# ===========================================================================


async def edit_goal_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Entry point for edit-goal flow, triggered by `edit_goal_<id>`."""
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        goal_id = int(query.data.replace("edit_goal_", ""))
        if context.user_data is not None:
            context.user_data["edit_goal_id"] = goal_id

        async for session in get_db():
            goal = await crud.get_goal_by_id(session, goal_id)
            if not goal:
                await query.edit_message_text("❌ Цель не найдена.")
                return ConversationHandler.END

            text = MSG_GOAL_EDIT_CHOOSE.format(name=safe_html(goal.name))
            buttons = [
                [("✏️ Название", "edit_goal_field_name")],
                [("💰 Целевая сумма", "edit_goal_field_amount")],
                [("📅 Дедлайн", "edit_goal_field_deadline")],
                [("🗑 Убрать дедлайн", "edit_goal_remove_deadline")],
                [("❌ Отмена", f"goal_{goal_id}"), HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)
            return EDIT_WAITING_VALUE

    return ConversationHandler.END


async def edit_field_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle field selection button in the edit flow."""
    query = update.callback_query
    if not query:
        return EDIT_WAITING_VALUE

    await query.answer()
    data = query.data

    if data == "edit_goal_field_name":
        if context.user_data is not None:
            context.user_data["edit_goal_field"] = "name"
        await MsgHandler.send_or_edit(update, "✏️ Введи новое название:")
        return EDIT_WAITING_VALUE

    elif data == "edit_goal_field_amount":
        if context.user_data is not None:
            context.user_data["edit_goal_field"] = "target_amount"
        await MsgHandler.send_or_edit(update, "💰 Введи новую целевую сумму:")
        return EDIT_WAITING_VALUE

    elif data == "edit_goal_field_deadline":
        if context.user_data is not None:
            context.user_data["edit_goal_field"] = "deadline"
        await MsgHandler.send_or_edit(
            update, "📅 Введи новую дату дедлайна (ДД.ММ.ГГГГ):"
        )
        return EDIT_WAITING_VALUE

    elif data == "edit_goal_remove_deadline":
        return await edit_remove_deadline(update, context)

    return EDIT_WAITING_VALUE


async def edit_value_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Receive the new value text for the field being edited."""
    if not update.message:
        return EDIT_WAITING_VALUE
    text = (update.message.text or "").strip()
    ud = context.user_data or {}
    goal_id = ud.get("edit_goal_id")
    field = ud.get("edit_goal_field")

    if not goal_id or not field:
        await update.message.reply_text(
            "❌ Произошла ошибка. Начни заново.", parse_mode=HTML_PARSE_MODE
        )
        return ConversationHandler.END

    update_kwargs: dict[str, object] = {}

    if field == "name":
        if len(text) > MAX_GOAL_NAME_LENGTH:
            await update.message.reply_text(
                MSG_GOAL_NAME_TOO_LONG.format(max=MAX_GOAL_NAME_LENGTH),
                parse_mode=HTML_PARSE_MODE,
            )
            return EDIT_WAITING_VALUE
        update_kwargs["name"] = text

    elif field == "target_amount":
        is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
        if not is_valid:
            await update.message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
            return EDIT_WAITING_VALUE
        update_kwargs["target_amount"] = amount

    elif field == "deadline":
        try:
            deadline = datetime.strptime(text, "%d.%m.%Y")
        except ValueError:
            await update.message.reply_text(
                MSG_GOAL_INVALID_DATE, parse_mode=HTML_PARSE_MODE
            )
            return EDIT_WAITING_VALUE
        if deadline < datetime.utcnow():
            await update.message.reply_text(
                MSG_GOAL_DATE_IN_PAST, parse_mode=HTML_PARSE_MODE
            )
            return EDIT_WAITING_VALUE
        update_kwargs["deadline"] = deadline

    async for session in get_db():
        goal = await crud.update_goal(session, goal_id, **update_kwargs)
        await session.commit()

        if goal:
            buttons = [
                [("◀️ К цели", f"goal_{goal_id}"), HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await update.message.reply_text(
                f"✅ Цель «{safe_html(goal.name)}» обновлена.",
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
        else:
            await update.message.reply_text(
                "❌ Не удалось обновить цель.", parse_mode=HTML_PARSE_MODE
            )

    if context.user_data is not None:
        context.user_data.pop("edit_goal_id", None)
        context.user_data.pop("edit_goal_field", None)
    return ConversationHandler.END


async def edit_remove_deadline(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Remove the deadline from a goal."""
    query = update.callback_query
    if query:
        await query.answer()

    goal_id = (context.user_data or {}).get("edit_goal_id")
    if not goal_id:
        return ConversationHandler.END

    async for session in get_db():
        goal = await crud.update_goal(session, goal_id, deadline=None)
        await session.commit()

        buttons = [[("◀️ К цели", f"goal_{goal_id}"), HOME_BUTTON]]
        keyboard = build_inline_keyboard(buttons)
        goal_name = safe_html(goal.name) if goal else "?"
        await MsgHandler.send_or_edit(
            update,
            f"✅ Дедлайн для цели «{goal_name}» удалён.",
            reply_markup=keyboard,
        )

    if context.user_data is not None:
        context.user_data.pop("edit_goal_id", None)
        context.user_data.pop("edit_goal_field", None)
    return ConversationHandler.END


# ===========================================================================
# Handler definitions
# ===========================================================================

# --- Standalone handlers ---

goals_command_handler = CommandHandler("goals", goals_command)

goals_list_handler = CallbackQueryHandler(goals_list_callback, pattern=r"^goals_list$")

goals_family_select_handler = CallbackQueryHandler(
    goals_family_select, pattern=r"^goals_fam_\d+$"
)

goal_detail_handler = CallbackQueryHandler(goal_detail, pattern=r"^goal_\d+$")

goal_share_handler = CallbackQueryHandler(goal_share, pattern=r"^goal_share_\d+$")

goal_delete_handler = CallbackQueryHandler(goal_delete, pattern=r"^goal_delete_\d+$")

goal_confirm_delete_handler = CallbackQueryHandler(
    goal_confirm_delete, pattern=r"^goal_confirm_delete_\d+$"
)

# --- create_goal ConversationHandler ---

create_goal_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(create_goal_start, pattern=r"^create_goal_\d+$"),
        CommandHandler("newgoal", create_goal_start),
    ],
    states={
        GOAL_SELECT_FAMILY: [
            CallbackQueryHandler(
                create_goal_family_selected, pattern=r"^new_goal_fam_\d+$"
            ),
        ],
        GOAL_ENTER_NAME: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, create_goal_name_received),
        ],
        GOAL_ENTER_AMOUNT: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_goal_amount_received
            ),
        ],
        GOAL_ENTER_DEADLINE: [
            CallbackQueryHandler(
                create_goal_skip_deadline, pattern=r"^goal_skip_deadline$"
            ),
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_goal_deadline_received
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_goal),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN_GOALS
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)

# --- deposit ConversationHandler ---

deposit_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(deposit_start, pattern=r"^deposit_\d+$"),
    ],
    states={
        DEPOSIT_ENTER_AMOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, deposit_amount_received),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_goal),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN_GOALS
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)

# --- edit_goal ConversationHandler ---

edit_goal_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(edit_goal_start, pattern=r"^edit_goal_\d+$"),
    ],
    states={
        EDIT_WAITING_VALUE: [
            # Field selection callbacks handled here too
            CallbackQueryHandler(
                edit_field_selected,
                pattern=r"^edit_goal_field_(name|amount|deadline)$",
            ),
            CallbackQueryHandler(
                edit_remove_deadline, pattern=r"^edit_goal_remove_deadline$"
            ),
            MessageHandler(filters.TEXT & ~filters.COMMAND, edit_value_received),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_goal),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN_GOALS
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)
