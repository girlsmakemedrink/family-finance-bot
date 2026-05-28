import logging
import re
from decimal import Decimal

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
from bot.utils.analytics import EVENT_BUDGET_CREATED, track_event
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MAX_BUDGET_LIMITS_PER_FAMILY,
    MSG_BUDGET_CONFIRM_DELETE,
    MSG_BUDGET_CREATED,
    MSG_BUDGET_DELETED,
    MSG_BUDGET_ENTER_AMOUNT,
    MSG_BUDGET_ENTER_NEW_AMOUNT,
    MSG_BUDGET_LIMIT_REACHED,
    MSG_BUDGET_NO_CATEGORIES,
    MSG_BUDGET_SELECT_CATEGORY,
    MSG_BUDGET_SELECT_FAMILY,
    MSG_BUDGET_UPDATED,
    MSG_BUDGETS_EMPTY,
    MSG_BUDGETS_NO_FAMILY,
    MSG_BUDGETS_TITLE,
)
from bot.utils.formatters import format_amount, format_progress_bar
from bot.utils.helpers import (
    end_conversation_and_route,
    end_conversation_silently,
    get_user_id,
    safe_html,
)
from bot.utils.keyboards import HOME_BUTTON, build_inline_keyboard
from bot.utils.message_utils import MessageHandler as MsgHandler, ValidationHelper
from bot.utils.navigation import NavigationManager, STATE_BUDGETS

logger = logging.getLogger(__name__)

BUDGET_SELECT_FAMILY, BUDGET_SELECT_CATEGORY, BUDGET_ENTER_AMOUNT = range(3)

MAIN_NAV_PATTERN_BUDGETS = (
    "^(start|categories|settings|help|add_expense|add_income|my_expenses|"
    "family_expenses|my_families|create_family|join_family|family_settings|"
    "stats_start|quick_expense|search|goals|budgets_list)$"
)


def _build_budgets_list_text(limits: list, totals: dict, family_name: str) -> str:
    lines = [f"{MSG_BUDGETS_TITLE}\n<b>{safe_html(family_name)}</b>\n"]
    for limit in limits:
        cat_id = limit.category.id if limit.category else 0
        spent = totals.get(cat_id, Decimal("0"))
        pct = 0
        if limit.monthly_limit > 0:
            pct = min(int(spent / limit.monthly_limit * 100), 999)
        bar = format_progress_bar(spent, limit.monthly_limit, width=15)
        icon = limit.category.icon if limit.category else "📦"
        name = limit.category.name if limit.category else "?"
        lines.append(
            f"{icon} <b>{safe_html(name)}</b>: {format_amount(spent)} / "
            f"{format_amount(limit.monthly_limit)} ({pct}%)\n"
            f"<code>{bar}</code>\n"
        )
    return "\n".join(lines)


def _build_budgets_list_keyboard(limits: list, family_id: int):
    buttons = []
    for limit in limits:
        icon = limit.category.icon if limit.category else "📦"
        name = limit.category.name if limit.category else "?"
        buttons.append([(f"{icon} {name}", f"budget_{limit.id}")])
    buttons.append([("➕ Новый лимит", f"create_budget_{family_id}")])
    buttons.append([HOME_BUTTON])
    return build_inline_keyboard(buttons)


def _build_budget_detail_text(limit, spent: Decimal) -> str:
    pct = 0
    if limit.monthly_limit > 0:
        pct = min(int(spent / limit.monthly_limit * 100), 999)
    bar = format_progress_bar(spent, limit.monthly_limit, width=20)
    icon = limit.category.icon if limit.category else "📦"
    name = safe_html(limit.category.name) if limit.category else "?"
    created_by = safe_html(limit.created_by.name) if limit.created_by else "—"
    family_name = safe_html(limit.family.name) if limit.family else "—"

    remaining = limit.monthly_limit - spent
    if remaining > 0:
        remaining_line = f"💚 Осталось: {format_amount(remaining)}"
    else:
        remaining_line = f"🔴 Превышение: {format_amount(abs(remaining))}"

    return (
        f"{icon} <b>{name}</b>\n\n"
        f"👨‍👩‍👧‍👦 Семья: {family_name}\n"
        f"👤 Установил: {created_by}\n"
        f"📊 Лимит: {format_amount(limit.monthly_limit)}\n"
        f"💰 Потрачено: {format_amount(spent)} ({pct}%)\n"
        f"<code>{bar}</code>\n"
        f"{remaining_line}"
    )


def _build_budget_detail_keyboard(limit):
    buttons = [
        [("✏️ Изменить лимит", f"edit_budget_{limit.id}")],
        [("🗑 Удалить", f"budget_delete_{limit.id}")],
        [("◀️ Назад", "budgets_list"), HOME_BUTTON],
    ]
    return build_inline_keyboard(buttons)


async def budgets_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = await get_user_id(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)
        if not families:
            await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
            return

        if len(families) == 1:
            if context.user_data is not None:
                context.user_data["budgets_family_id"] = families[0].id
            await _show_budgets(update, context, families[0].id)
        else:
            buttons = [
                [(safe_html(fam.name), f"budgets_fam_{fam.id}")] for fam in families
            ]
            buttons.append([HOME_BUTTON])
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update, MSG_BUDGET_SELECT_FAMILY, reply_markup=keyboard
            )


async def budgets_list_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()
    family_id = (context.user_data or {}).get("budgets_family_id")
    if not family_id:
        await budgets_command(update, context)
        return
    await _show_budgets(update, context, family_id)


async def _show_budgets(
    update: Update, context: ContextTypes.DEFAULT_TYPE, family_id: int
) -> None:
    NavigationManager.push_state(context, STATE_BUDGETS)
    if context.user_data is not None:
        context.user_data["budgets_family_id"] = family_id

    async for session in get_db():
        family = await crud.get_family_by_id(session, family_id)
        if not family:
            await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
            return

        limits = await crud.get_family_budget_limits(session, family_id)
        if not limits:
            buttons = [
                [("➕ Установить лимит", f"create_budget_{family_id}")],
                [HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update,
                f"{MSG_BUDGETS_TITLE}\n<b>{safe_html(family.name)}</b>\n\n{MSG_BUDGETS_EMPTY}",
                reply_markup=keyboard,
            )
            return

        totals = {}
        for limit in limits:
            cat_id = limit.category.id if limit.category else 0
            totals[cat_id] = await crud.get_category_month_total(
                session, family_id, cat_id
            )

        text = _build_budgets_list_text(limits, totals, family.name)
        keyboard = _build_budgets_list_keyboard(limits, family_id)
        await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def budgets_family_select(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        family_id = int(query.data.replace("budgets_fam_", ""))
        if context.user_data is not None:
            context.user_data["budgets_family_id"] = family_id
        await _show_budgets(update, context, family_id)


async def budget_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        limit_id = int(query.data.replace("budget_", ""))
        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            if not limit:
                await query.edit_message_text("❌ Лимит не найден.")
                return
            spent = await crud.get_category_month_total(
                session, limit.family_id, limit.category_id
            )
            text = _build_budget_detail_text(limit, spent)
            keyboard = _build_budget_detail_keyboard(limit)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def budget_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        limit_id = int(query.data.replace("budget_delete_", ""))
        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            if not limit:
                await query.edit_message_text("❌ Лимит не найден.")
                return
            cat_name = safe_html(limit.category.name) if limit.category else "?"
            text = MSG_BUDGET_CONFIRM_DELETE.format(category=cat_name)
            buttons = [
                [
                    ("✅ Да, удалить", f"budget_confirm_delete_{limit_id}"),
                    ("❌ Отмена", f"budget_{limit_id}"),
                ]
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def budget_confirm_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        limit_id = int(query.data.replace("budget_confirm_delete_", ""))
        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            cat_name = safe_html(limit.category.name) if limit else "?"
            deleted = await crud.delete_budget_limit(session, limit_id)
            await session.commit()
            if deleted:
                family_id = (context.user_data or {}).get("budgets_family_id")
                notice = MSG_BUDGET_DELETED.format(category=cat_name)
                if query:
                    try:
                        await query.edit_message_text(
                            notice, parse_mode=HTML_PARSE_MODE
                        )
                    except Exception:
                        pass
                if family_id:
                    await _show_budgets(update, context, family_id)
            else:
                await query.edit_message_text("❌ Лимит не найден или уже удалён.")


async def create_budget_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        match = re.search(r"create_budget_(\d+)", query.data)
        if match:
            family_id = int(match.group(1))
            if context.user_data is not None:
                context.user_data["new_budget_family_id"] = family_id
                context.user_data["budgets_family_id"] = family_id
            return await _show_category_picker(update, context, family_id)

    user_id = await get_user_id(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
        return ConversationHandler.END

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)

    if not families:
        await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
        return ConversationHandler.END

    if len(families) == 1:
        if context.user_data is not None:
            context.user_data["new_budget_family_id"] = families[0].id
            context.user_data["budgets_family_id"] = families[0].id
        return await _show_category_picker(update, context, families[0].id)

    buttons = [[(safe_html(fam.name), f"new_budget_fam_{fam.id}")] for fam in families]
    buttons.append([HOME_BUTTON])
    keyboard = build_inline_keyboard(buttons)
    await MsgHandler.send_or_edit(
        update, MSG_BUDGET_SELECT_FAMILY, reply_markup=keyboard
    )
    return BUDGET_SELECT_FAMILY


async def _show_category_picker(update, context, family_id: int) -> int:
    async for session in get_db():
        count = await crud.count_family_budget_limits(session, family_id)
        if count >= MAX_BUDGET_LIMITS_PER_FAMILY:
            await MsgHandler.send_or_edit(
                update,
                MSG_BUDGET_LIMIT_REACHED.format(limit=MAX_BUDGET_LIMITS_PER_FAMILY),
            )
            return ConversationHandler.END

        categories = await crud.get_family_categories(session, family_id)
        expense_categories = [
            c for c in categories if c.category_type == CategoryTypeEnum.EXPENSE
        ]

        existing_limits = await crud.get_family_budget_limits(session, family_id)
        existing_cat_ids = {bl.category_id for bl in existing_limits}
        available = [c for c in expense_categories if c.id not in existing_cat_ids]

        if not available:
            await MsgHandler.send_or_edit(update, MSG_BUDGET_NO_CATEGORIES)
            return ConversationHandler.END

        buttons = [[(f"{c.icon} {c.name}", f"budget_cat_{c.id}")] for c in available]
        buttons.append([HOME_BUTTON])
        keyboard = build_inline_keyboard(buttons)
        await MsgHandler.send_or_edit(
            update, MSG_BUDGET_SELECT_CATEGORY, reply_markup=keyboard
        )
        return BUDGET_SELECT_CATEGORY
    return ConversationHandler.END


async def create_budget_family_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        family_id = int(query.data.replace("new_budget_fam_", ""))
        if context.user_data is not None:
            context.user_data["new_budget_family_id"] = family_id
            context.user_data["budgets_family_id"] = family_id
        return await _show_category_picker(update, context, family_id)
    return ConversationHandler.END


async def create_budget_category_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        category_id = int(query.data.replace("budget_cat_", ""))
        if context.user_data is not None:
            context.user_data["new_budget_category_id"] = category_id

        async for session in get_db():
            category = await crud.get_category_by_id(session, category_id)
            cat_name = safe_html(category.name) if category else "?"

        await MsgHandler.send_or_edit(
            update, MSG_BUDGET_ENTER_AMOUNT.format(category=cat_name)
        )
        return BUDGET_ENTER_AMOUNT
    return ConversationHandler.END


async def create_budget_amount_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
    if not is_valid or amount is None:
        await update.message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
        return BUDGET_ENTER_AMOUNT

    user_id = await get_user_id(update, context)
    family_id = (context.user_data or {}).get("new_budget_family_id")
    category_id = (context.user_data or {}).get("new_budget_category_id")

    if not user_id or not family_id or not category_id:
        await MsgHandler.send_or_edit(update, "❌ Произошла ошибка. Попробуй снова.")
        return ConversationHandler.END

    async for session in get_db():
        await crud.create_budget_limit(
            session,
            family_id=family_id,
            category_id=category_id,
            monthly_limit=amount,
            created_by_user_id=user_id,
        )
        await track_event(session, user_id=user_id, event_type=EVENT_BUDGET_CREATED)
        category = await crud.get_category_by_id(session, category_id)
        await session.commit()

        cat_name = safe_html(category.name) if category else "?"
        text = MSG_BUDGET_CREATED.format(limit=format_amount(amount), category=cat_name)
        buttons = [
            [("◀️ К лимитам", "budgets_list"), HOME_BUTTON],
        ]
        keyboard = build_inline_keyboard(buttons)
        await update.message.reply_text(
            text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
        )

    if context.user_data is not None:
        for key in ("new_budget_family_id", "new_budget_category_id"):
            context.user_data.pop(key, None)
    return ConversationHandler.END


async def cancel_create_budget(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if context.user_data is not None:
        for key in ("new_budget_family_id", "new_budget_category_id"):
            context.user_data.pop(key, None)
    if update.message:
        keyboard = build_inline_keyboard(
            [[("◀️ К лимитам", "budgets_list"), HOME_BUTTON]]
        )
        await update.message.reply_text(
            "❌ Создание лимита отменено.",
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    return ConversationHandler.END


EDIT_BUDGET_AMOUNT = 0


async def edit_budget_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query and query.data:
        await query.answer()
        limit_id = int(query.data.replace("edit_budget_", ""))
        if context.user_data is not None:
            context.user_data["edit_budget_id"] = limit_id

        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            if not limit:
                await query.edit_message_text("❌ Лимит не найден.")
                return ConversationHandler.END
            cat_name = safe_html(limit.category.name) if limit.category else "?"

        await MsgHandler.send_or_edit(
            update, MSG_BUDGET_ENTER_NEW_AMOUNT.format(category=cat_name)
        )
        return EDIT_BUDGET_AMOUNT
    return ConversationHandler.END


async def edit_budget_amount_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
    if not is_valid or amount is None:
        await update.message.reply_text(error_msg or "", parse_mode=HTML_PARSE_MODE)
        return EDIT_BUDGET_AMOUNT

    limit_id = (context.user_data or {}).get("edit_budget_id")
    if not limit_id:
        await update.message.reply_text(
            "❌ Произошла ошибка. Начни заново.", parse_mode=HTML_PARSE_MODE
        )
        return ConversationHandler.END

    async for session in get_db():
        limit = await crud.update_budget_limit(session, limit_id, monthly_limit=amount)
        await session.commit()
        if limit:
            cat_name = safe_html(limit.category.name) if limit.category else "?"
            text_msg = MSG_BUDGET_UPDATED.format(
                category=cat_name, limit=format_amount(amount)
            )
            buttons = [[("◀️ К лимиту", f"budget_{limit_id}"), HOME_BUTTON]]
            keyboard = build_inline_keyboard(buttons)
            await update.message.reply_text(
                text_msg, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
            )
        else:
            await update.message.reply_text(
                "❌ Не удалось обновить лимит.", parse_mode=HTML_PARSE_MODE
            )

    if context.user_data is not None:
        context.user_data.pop("edit_budget_id", None)
    return ConversationHandler.END


# ===========================================================================
# Handler definitions
# ===========================================================================

budgets_command_handler = CommandHandler("budgets", budgets_command)

budgets_list_handler = CallbackQueryHandler(
    budgets_list_callback, pattern=r"^budgets_list$"
)

budgets_family_select_handler = CallbackQueryHandler(
    budgets_family_select, pattern=r"^budgets_fam_\d+$"
)

budget_detail_handler = CallbackQueryHandler(budget_detail, pattern=r"^budget_\d+$")

budget_delete_handler = CallbackQueryHandler(
    budget_delete, pattern=r"^budget_delete_\d+$"
)

budget_confirm_delete_handler = CallbackQueryHandler(
    budget_confirm_delete, pattern=r"^budget_confirm_delete_\d+$"
)

create_budget_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(create_budget_start, pattern=r"^create_budget_\d+$"),
    ],
    states={
        BUDGET_SELECT_FAMILY: [
            CallbackQueryHandler(
                create_budget_family_selected, pattern=r"^new_budget_fam_\d+$"
            ),
        ],
        BUDGET_SELECT_CATEGORY: [
            CallbackQueryHandler(
                create_budget_category_selected, pattern=r"^budget_cat_\d+$"
            ),
        ],
        BUDGET_ENTER_AMOUNT: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_budget_amount_received
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_budget),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN_BUDGETS
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)

edit_budget_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(edit_budget_start, pattern=r"^edit_budget_\d+$"),
    ],
    states={
        EDIT_BUDGET_AMOUNT: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, edit_budget_amount_received
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_budget),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN_BUDGETS
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)
