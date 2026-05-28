"""Recurring transactions handlers for the Family Finance Bot.

Covers: listing recurring transactions, creating (conversation flow),
viewing details, editing (conversation flow), toggling active/paused,
and deleting.
"""

import logging
import re
from decimal import Decimal
from typing import Any

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum
from bot.utils.analytics import EVENT_RECURRING_CREATED, track_event
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MAX_DAY_OF_MONTH,
    MAX_RECURRING_PER_FAMILY,
    MSG_RECURRING_CONFIRM_DELETE,
    MSG_RECURRING_CREATED,
    MSG_RECURRING_EDIT_CHOOSE,
    MSG_RECURRING_EMPTY,
    MSG_RECURRING_ENTER_AMOUNT,
    MSG_RECURRING_ENTER_DESCRIPTION,
    MSG_RECURRING_INVALID_DAY,
    MSG_RECURRING_LIMIT_REACHED,
    MSG_RECURRING_NO_FAMILY,
    MSG_RECURRING_SELECT_CATEGORY,
    MSG_RECURRING_SELECT_DAY,
    MSG_RECURRING_SELECT_FAMILY,
    MSG_RECURRING_SELECT_TYPE,
    MSG_RECURRING_TITLE,
    MSG_RECURRING_UPDATED,
)
from bot.utils.formatters import format_amount
from bot.utils.helpers import (
    end_conversation_and_route,
    end_conversation_silently,
    get_user_id,
    safe_html,
)
from bot.utils.keyboards import HOME_BUTTON, build_inline_keyboard
from bot.utils.message_utils import MessageHandler as MsgHandler, ValidationHelper
from bot.utils.navigation import NavigationManager, STATE_RECURRING

logger = logging.getLogger(__name__)

(
    RC_SELECT_FAMILY,
    RC_SELECT_TYPE,
    RC_SELECT_CATEGORY,
    RC_ENTER_AMOUNT,
    RC_ENTER_DESCRIPTION,
    RC_SELECT_DAY,
) = range(6)

EDIT_WAITING_VALUE = 0

MAIN_NAV_PATTERN = (
    "^(start|categories|settings|help|add_expense|add_income|my_expenses|"
    "family_expenses|my_families|create_family|join_family|family_settings|"
    "stats_start|quick_expense|search|goals|budgets_list|recurring_list)$"
)


# ===========================================================================
# Helper functions
# ===========================================================================


def _build_recurring_list_text(items: list, family_name: str) -> str:
    if not items:
        return (
            f"{MSG_RECURRING_TITLE}\n"
            f"<b>{safe_html(family_name)}</b>\n\n"
            f"{MSG_RECURRING_EMPTY}"
        )

    lines = [f"{MSG_RECURRING_TITLE}\n<b>{safe_html(family_name)}</b>\n"]

    for rt in items:
        icon = rt.category.icon if rt.category else "📦"
        cat_name = rt.category.name if rt.category else "?"
        desc = f" — {safe_html(rt.description)}" if rt.description else ""
        status = " ⏸" if not rt.is_active else ""
        type_icon = "💸" if rt.transaction_type == CategoryTypeEnum.EXPENSE else "💰"
        lines.append(
            f"{type_icon} {icon} <b>{safe_html(cat_name)}</b>: "
            f"{format_amount(rt.amount)}{desc} "
            f"(каждый {rt.day_of_month}-й){status}"
        )

    return "\n".join(lines)


def _build_recurring_list_keyboard(items: list, family_id: int):
    buttons = []
    for rt in items:
        icon = rt.category.icon if rt.category else "📦"
        desc = rt.description or (rt.category.name if rt.category else "?")
        label = f"{icon} {desc}: {format_amount(rt.amount)}"
        if len(label) > 40:
            label = label[:37] + "..."
        buttons.append([(label, f"recurring_{rt.id}")])

    buttons.append([("➕ Новый автоплатёж", f"recurring_create_{family_id}")])
    buttons.append([HOME_BUTTON])
    return build_inline_keyboard(buttons)


def _build_recurring_detail_text(rt) -> str:
    icon = rt.category.icon if rt.category else "📦"
    cat_name = rt.category.name if rt.category else "?"
    type_str = "Расход" if rt.transaction_type == CategoryTypeEnum.EXPENSE else "Доход"
    status_str = "⏸ Приостановлен" if not rt.is_active else "✅ Активен"
    desc = safe_html(rt.description) if rt.description else "—"
    created_by = safe_html(rt.created_by.name) if rt.created_by else "—"
    family_name = safe_html(rt.family.name) if rt.family else "—"
    next_run = rt.next_run_date.strftime("%d.%m.%Y") if rt.next_run_date else "—"
    last_run = rt.last_run_date.strftime("%d.%m.%Y") if rt.last_run_date else "—"

    return (
        f"🔄 <b>{icon} {safe_html(cat_name)}</b>\n\n"
        f"📋 Тип: {type_str}\n"
        f"💰 Сумма: <b>{format_amount(rt.amount)}</b>\n"
        f"📝 Описание: {desc}\n"
        f"📅 День месяца: <b>{rt.day_of_month}</b>\n"
        f"📊 Статус: {status_str}\n"
        f"👤 Создал: {created_by}\n"
        f"👨‍👩‍👧‍👦 Семья: {family_name}\n\n"
        f"▶️ Следующий запуск: {next_run}\n"
        f"✅ Последний запуск: {last_run}"
    )


def _build_recurring_detail_keyboard(rt):
    buttons = []
    if rt.is_active:
        buttons.append([("✏️ Изменить", f"recurring_edit_{rt.id}")])
        buttons.append([("⏸ Приостановить", f"recurring_toggle_{rt.id}")])
    else:
        buttons.append([("▶️ Возобновить", f"recurring_toggle_{rt.id}")])

    buttons.append([("🗑 Удалить", f"recurring_delete_{rt.id}")])
    buttons.append([("◀️ Назад", "recurring_list"), HOME_BUTTON])
    return build_inline_keyboard(buttons)


# ===========================================================================
# List handlers
# ===========================================================================


async def recurring_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = await get_user_id(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_RECURRING_NO_FAMILY)
        return
    if context.user_data is None:
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)

        if not families:
            await MsgHandler.send_or_edit(update, MSG_RECURRING_NO_FAMILY)
            return

        if len(families) == 1:
            context.user_data["recurring_family_id"] = families[0].id
            await _show_recurring(update, context, families[0].id)
        else:
            buttons = [
                [(safe_html(fam.name), f"recurring_fam_{fam.id}")] for fam in families
            ]
            buttons.append([HOME_BUTTON])
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update, MSG_RECURRING_SELECT_FAMILY, reply_markup=keyboard
            )


async def recurring_list_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()

    family_id = (context.user_data or {}).get("recurring_family_id")
    if not family_id:
        await recurring_command(update, context)
        return

    await _show_recurring(update, context, family_id)


async def _show_recurring(
    update: Update, context: ContextTypes.DEFAULT_TYPE, family_id: int
) -> None:
    NavigationManager.push_state(context, STATE_RECURRING)
    if context.user_data is not None:
        context.user_data["recurring_family_id"] = family_id

    async for session in get_db():
        family = await crud.get_family_by_id(session, family_id)
        if not family:
            await MsgHandler.send_or_edit(update, MSG_RECURRING_NO_FAMILY)
            return

        items = await crud.get_recurring_transactions(session, family_id)
        text = _build_recurring_list_text(items, family.name)

        if not items:
            buttons = [
                [("➕ Создать автоплатёж", f"recurring_create_{family_id}")],
                [HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
        else:
            keyboard = _build_recurring_list_keyboard(items, family_id)

        await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def recurring_family_select(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        family_id = int(query.data.replace("recurring_fam_", ""))
        if context.user_data is not None:
            context.user_data["recurring_family_id"] = family_id
        await _show_recurring(update, context, family_id)


# ===========================================================================
# Detail handler
# ===========================================================================


async def recurring_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_", ""))

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return

            text = _build_recurring_detail_text(rt)
            keyboard = _build_recurring_detail_keyboard(rt)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


# ===========================================================================
# Toggle handler
# ===========================================================================


async def recurring_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_toggle_", ""))

        async for session in get_db():
            rt = await crud.toggle_recurring_transaction(session, recurring_id)
            await session.commit()

            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return

            text = _build_recurring_detail_text(rt)
            keyboard = _build_recurring_detail_keyboard(rt)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


# ===========================================================================
# Delete handlers
# ===========================================================================


async def recurring_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_delete_", ""))

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return

            desc = safe_html(rt.description or "?")
            text = MSG_RECURRING_CONFIRM_DELETE.format(description=desc)
            buttons = [
                [
                    ("✅ Да, удалить", f"recurring_confirm_delete_{recurring_id}"),
                    ("❌ Отмена", f"recurring_{recurring_id}"),
                ]
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def recurring_confirm_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_confirm_delete_", ""))

        async for session in get_db():
            deleted = await crud.delete_recurring_transaction(session, recurring_id)
            await session.commit()

            if deleted:
                family_id = (context.user_data or {}).get("recurring_family_id")
                if family_id:
                    await _show_recurring(update, context, family_id)
            else:
                await query.edit_message_text("❌ Автоплатёж не найден или уже удалён.")


# ===========================================================================
# Create ConversationHandler flow
# ===========================================================================


async def create_recurring_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and query.data is not None:
        await query.answer()
        match = re.search(r"recurring_create_(\d+)", query.data)
        if match and context.user_data is not None:
            family_id = int(match.group(1))
            context.user_data["new_recurring_family_id"] = family_id
            context.user_data["recurring_family_id"] = family_id

            async for session in get_db():
                count = await crud.count_recurring_transactions(session, family_id)
                if count >= MAX_RECURRING_PER_FAMILY:
                    await MsgHandler.send_or_edit(
                        update,
                        MSG_RECURRING_LIMIT_REACHED.format(
                            limit=MAX_RECURRING_PER_FAMILY
                        ),
                    )
                    return ConversationHandler.END

            buttons = [
                [("💸 Расход", "recurring_type_expense")],
                [("💰 Доход", "recurring_type_income")],
                [("❌ Отмена", "recurring_list")],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update, MSG_RECURRING_SELECT_TYPE, reply_markup=keyboard
            )
            return RC_SELECT_TYPE

    return ConversationHandler.END


async def create_type_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and context.user_data is not None:
        await query.answer()
        if query.data == "recurring_type_expense":
            context.user_data["new_recurring_type"] = CategoryTypeEnum.EXPENSE
            cat_type = CategoryTypeEnum.EXPENSE
        else:
            context.user_data["new_recurring_type"] = CategoryTypeEnum.INCOME
            cat_type = CategoryTypeEnum.INCOME

        family_id = context.user_data.get("new_recurring_family_id")
        async for session in get_db():
            from bot.database.models import Category
            from sqlalchemy import or_, select

            result = await session.execute(
                select(Category)
                .where(
                    Category.category_type == cat_type,
                    or_(
                        Category.family_id == family_id,
                        Category.is_default == True,  # noqa: E712
                    ),
                )
                .order_by(Category.name)
            )
            categories = list(result.scalars().all())

        if not categories:
            await MsgHandler.send_or_edit(update, "❌ Нет доступных категорий.")
            return ConversationHandler.END

        buttons = [
            [(f"{cat.icon} {cat.name}", f"recurring_cat_{cat.id}")]
            for cat in categories
        ]
        buttons.append([("❌ Отмена", "recurring_list")])
        keyboard = build_inline_keyboard(buttons)
        await MsgHandler.send_or_edit(
            update, MSG_RECURRING_SELECT_CATEGORY, reply_markup=keyboard
        )
        return RC_SELECT_CATEGORY

    return ConversationHandler.END


async def create_category_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and query.data is not None and context.user_data is not None:
        await query.answer()
        category_id = int(query.data.replace("recurring_cat_", ""))
        context.user_data["new_recurring_category_id"] = category_id
        await MsgHandler.send_or_edit(update, MSG_RECURRING_ENTER_AMOUNT)
        return RC_ENTER_AMOUNT

    return ConversationHandler.END


async def create_amount_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return RC_ENTER_AMOUNT
    message = update.message
    text = (message.text or "").strip()
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)

    if not is_valid:
        await message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
        return RC_ENTER_AMOUNT

    if context.user_data is not None:
        context.user_data["new_recurring_amount"] = amount
    buttons = [[("⏭ Пропустить", "recurring_skip_desc")]]
    keyboard = build_inline_keyboard(buttons)
    await message.reply_text(
        MSG_RECURRING_ENTER_DESCRIPTION,
        parse_mode=HTML_PARSE_MODE,
        reply_markup=keyboard,
    )
    return RC_ENTER_DESCRIPTION


async def create_description_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return RC_ENTER_DESCRIPTION
    message = update.message
    text = (message.text or "").strip()
    if context.user_data is not None:
        context.user_data["new_recurring_description"] = text
    await message.reply_text(MSG_RECURRING_SELECT_DAY, parse_mode=HTML_PARSE_MODE)
    return RC_SELECT_DAY


async def create_skip_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query:
        await query.answer()
    if context.user_data is not None:
        context.user_data["new_recurring_description"] = None
    await MsgHandler.send_or_edit(update, MSG_RECURRING_SELECT_DAY)
    return RC_SELECT_DAY


async def create_day_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return RC_SELECT_DAY
    message = update.message
    text = (message.text or "").strip()
    try:
        day = int(text)
    except ValueError:
        await message.reply_text(MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE)
        return RC_SELECT_DAY

    if day < 1 or day > MAX_DAY_OF_MONTH:
        await message.reply_text(MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE)
        return RC_SELECT_DAY

    user_id = await get_user_id(update, context)
    user_data = context.user_data or {}
    family_id = user_data.get("new_recurring_family_id")
    category_id = user_data.get("new_recurring_category_id")
    amount = user_data.get("new_recurring_amount", Decimal("0"))
    description = user_data.get("new_recurring_description")
    txn_type = user_data.get("new_recurring_type", CategoryTypeEnum.EXPENSE)

    if not user_id or not family_id or not category_id:
        await message.reply_text(
            "❌ Произошла ошибка. Попробуй снова.",
            parse_mode=HTML_PARSE_MODE,
        )
        return ConversationHandler.END

    async for session in get_db():
        rt = await crud.create_recurring_transaction(
            session,
            family_id=family_id,
            user_id=user_id,
            category_id=category_id,
            transaction_type=txn_type,
            amount=amount,
            description=description,
            day_of_month=day,
        )
        await track_event(session, user_id=user_id, event_type=EVENT_RECURRING_CREATED)
        await session.commit()

        cat_name = rt.category.name if rt.category else "?"
        msg = MSG_RECURRING_CREATED.format(
            amount=format_amount(amount),
            category=safe_html(cat_name),
            day=day,
        )
        buttons = [
            [("◀️ К автоплатежам", "recurring_list"), HOME_BUTTON],
        ]
        keyboard = build_inline_keyboard(buttons)
        await message.reply_text(msg, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)

    if context.user_data is not None:
        for key in (
            "new_recurring_family_id",
            "new_recurring_type",
            "new_recurring_category_id",
            "new_recurring_amount",
            "new_recurring_description",
        ):
            context.user_data.pop(key, None)

    return ConversationHandler.END


async def cancel_create_recurring(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if context.user_data is not None:
        for key in (
            "new_recurring_family_id",
            "new_recurring_type",
            "new_recurring_category_id",
            "new_recurring_amount",
            "new_recurring_description",
        ):
            context.user_data.pop(key, None)

    if update.message:
        keyboard = build_inline_keyboard(
            [[("◀️ К автоплатежам", "recurring_list"), HOME_BUTTON]]
        )
        await update.message.reply_text(
            "❌ Создание автоплатежа отменено.",
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    return ConversationHandler.END


# ===========================================================================
# Edit ConversationHandler flow
# ===========================================================================


async def edit_recurring_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and query.data is not None and context.user_data is not None:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_edit_", ""))
        context.user_data["edit_recurring_id"] = recurring_id

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return ConversationHandler.END

            desc = safe_html(rt.description or "?")
            text = MSG_RECURRING_EDIT_CHOOSE.format(description=desc)
            buttons = [
                [("💰 Сумма", "edit_recurring_field_amount")],
                [("📝 Описание", "edit_recurring_field_description")],
                [("📅 День месяца", "edit_recurring_field_day")],
                [
                    ("❌ Отмена", f"recurring_{recurring_id}"),
                    HOME_BUTTON,
                ],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)
            return EDIT_WAITING_VALUE

    return ConversationHandler.END


async def edit_field_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query:
        return EDIT_WAITING_VALUE
    if context.user_data is None:
        return EDIT_WAITING_VALUE

    await query.answer()
    data = query.data

    if data == "edit_recurring_field_amount":
        context.user_data["edit_recurring_field"] = "amount"
        await MsgHandler.send_or_edit(update, "💰 Введи новую сумму:")
        return EDIT_WAITING_VALUE
    elif data == "edit_recurring_field_description":
        context.user_data["edit_recurring_field"] = "description"
        await MsgHandler.send_or_edit(update, "📝 Введи новое описание:")
        return EDIT_WAITING_VALUE
    elif data == "edit_recurring_field_day":
        context.user_data["edit_recurring_field"] = "day_of_month"
        await MsgHandler.send_or_edit(update, MSG_RECURRING_SELECT_DAY)
        return EDIT_WAITING_VALUE

    return EDIT_WAITING_VALUE


async def edit_value_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return EDIT_WAITING_VALUE
    message = update.message
    text = (message.text or "").strip()
    user_data = context.user_data or {}
    recurring_id = user_data.get("edit_recurring_id")
    field = user_data.get("edit_recurring_field")

    if not recurring_id or not field:
        await message.reply_text(
            "❌ Произошла ошибка. Начни заново.",
            parse_mode=HTML_PARSE_MODE,
        )
        return ConversationHandler.END

    update_kwargs: dict[str, Any] = {}

    if field == "amount":
        is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
        if not is_valid:
            await message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
            return EDIT_WAITING_VALUE
        update_kwargs["amount"] = amount
    elif field == "description":
        update_kwargs["description"] = text
    elif field == "day_of_month":
        try:
            day = int(text)
        except ValueError:
            await message.reply_text(
                MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE
            )
            return EDIT_WAITING_VALUE
        if day < 1 or day > MAX_DAY_OF_MONTH:
            await message.reply_text(
                MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE
            )
            return EDIT_WAITING_VALUE
        update_kwargs["day_of_month"] = day

    async for session in get_db():
        rt = await crud.update_recurring_transaction(
            session, recurring_id, **update_kwargs
        )
        await session.commit()

        if rt:
            buttons = [
                [
                    ("◀️ К автоплатежу", f"recurring_{recurring_id}"),
                    HOME_BUTTON,
                ],
            ]
            keyboard = build_inline_keyboard(buttons)
            await message.reply_text(
                MSG_RECURRING_UPDATED,
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
        else:
            await message.reply_text(
                "❌ Не удалось обновить.", parse_mode=HTML_PARSE_MODE
            )

    if context.user_data is not None:
        context.user_data.pop("edit_recurring_id", None)
        context.user_data.pop("edit_recurring_field", None)
    return ConversationHandler.END


# ===========================================================================
# Handler definitions
# ===========================================================================

recurring_command_handler = CommandHandler("recurring", recurring_command)

recurring_list_handler = CallbackQueryHandler(
    recurring_list_callback, pattern=r"^recurring_list$"
)

recurring_family_select_handler = CallbackQueryHandler(
    recurring_family_select, pattern=r"^recurring_fam_\d+$"
)

recurring_detail_handler = CallbackQueryHandler(
    recurring_detail, pattern=r"^recurring_\d+$"
)

recurring_toggle_handler = CallbackQueryHandler(
    recurring_toggle, pattern=r"^recurring_toggle_\d+$"
)

recurring_delete_handler = CallbackQueryHandler(
    recurring_delete, pattern=r"^recurring_delete_\d+$"
)

recurring_confirm_delete_handler = CallbackQueryHandler(
    recurring_confirm_delete, pattern=r"^recurring_confirm_delete_\d+$"
)

create_recurring_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(create_recurring_start, pattern=r"^recurring_create_\d+$"),
    ],
    states={
        RC_SELECT_TYPE: [
            CallbackQueryHandler(
                create_type_selected,
                pattern=r"^recurring_type_(expense|income)$",
            ),
        ],
        RC_SELECT_CATEGORY: [
            CallbackQueryHandler(
                create_category_selected, pattern=r"^recurring_cat_\d+$"
            ),
        ],
        RC_ENTER_AMOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, create_amount_received),
        ],
        RC_ENTER_DESCRIPTION: [
            CallbackQueryHandler(
                create_skip_description, pattern=r"^recurring_skip_desc$"
            ),
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_description_received
            ),
        ],
        RC_SELECT_DAY: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, create_day_received),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_recurring),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(end_conversation_and_route, pattern=MAIN_NAV_PATTERN),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)

edit_recurring_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(edit_recurring_start, pattern=r"^recurring_edit_\d+$"),
    ],
    states={
        EDIT_WAITING_VALUE: [
            CallbackQueryHandler(
                edit_field_selected,
                pattern=r"^edit_recurring_field_(amount|description|day)$",
            ),
            MessageHandler(filters.TEXT & ~filters.COMMAND, edit_value_received),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_recurring),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(end_conversation_and_route, pattern=MAIN_NAV_PATTERN),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)
