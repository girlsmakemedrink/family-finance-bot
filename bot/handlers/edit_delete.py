"""Handlers for editing and deleting transactions."""

import html
import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Optional, Union

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum, Expense, Income
from bot.utils.formatters import format_amount, format_datetime
from bot.utils.helpers import get_user_id
from bot.utils.keyboards import build_inline_keyboard, get_home_button

logger = logging.getLogger(__name__)

WAITING_NEW_VALUE = 0


async def _show_detail(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    op_type: str,
    op_id: int,
) -> None:
    """Show operation detail with edit/delete buttons if permitted."""
    query = update.callback_query
    if query:
        await query.answer()

    user_id = await get_user_id(update, context)
    if not user_id:
        if query:
            await query.edit_message_text(
                "❌ Ты не зарегистрирован. Используй /start.",
                reply_markup=get_home_button(),
            )
        return

    async for session in get_db():
        op: Optional[Union[Expense, Income]]
        if op_type == "expense":
            op = await crud.get_expense_by_id(session, op_id)
        else:
            op = await crud.get_income_by_id(session, op_id)

        if not op:
            if query:
                await query.edit_message_text(
                    "❌ Операция не найдена.",
                    reply_markup=get_home_button(),
                )
            return

        kind = "💸 Расход" if op_type == "expense" else "💹 Доход"
        prefix = "e" if op_type == "expense" else "i"

        lines = [
            f"<b>{kind}</b>\n",
            f"💰 Сумма: <b>{format_amount(op.amount)}</b>",
            f"🏷️ Категория: {html.escape(op.category.icon)} {html.escape(op.category.name)}",
            f"📅 Дата: {html.escape(format_datetime(op.date))}",
            f"👨‍👩‍👧‍👦 Семья: {html.escape(op.family.name)}",
        ]
        if op.description:
            lines.append(f"📝 Описание: {html.escape(op.description)}")

        can_modify = await crud.can_modify_operation(
            session, user_id, op.user_id, op.family_id
        )

        buttons = []
        if can_modify:
            buttons.append(
                [
                    ("✏️ Сумма", f"edit_{prefix}_amt_{op_id}"),
                    ("✏️ Описание", f"edit_{prefix}_desc_{op_id}"),
                ]
            )
            buttons.append(
                [
                    ("✏️ Категория", f"edit_{prefix}_cat_{op_id}"),
                    ("🗑️ Удалить", f"del_{prefix}_{op_id}"),
                ]
            )
        buttons.append([("◀️ К операциям", "recent_ops")])
        buttons.append([("🏠 Главное меню", "start")])

        text = "\n".join(lines)
        reply_markup = build_inline_keyboard(buttons)

        if query:
            await query.edit_message_text(
                text, parse_mode="HTML", reply_markup=reply_markup
            )
        return


async def show_expense_detail(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show expense detail view."""
    if not update.callback_query or update.callback_query.data is None:
        return
    match = re.search(r"op_e_(\d+)", update.callback_query.data)
    if match:
        await _show_detail(update, context, "expense", int(match.group(1)))


async def show_income_detail(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show income detail view."""
    if not update.callback_query or update.callback_query.data is None:
        return
    match = re.search(r"op_i_(\d+)", update.callback_query.data)
    if match:
        await _show_detail(update, context, "income", int(match.group(1)))


# --- Delete flow ---


async def show_delete_confirm(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show delete confirmation dialog."""
    query = update.callback_query
    if not query or query.data is None:
        return
    await query.answer()

    match = re.search(r"del_(e|i)_(\d+)", query.data)
    if not match:
        return

    prefix = match.group(1)
    op_id = int(match.group(2))
    kind = "расход" if prefix == "e" else "доход"

    buttons = [
        [
            ("✅ Да, удалить", f"cdel_{prefix}_{op_id}"),
            ("❌ Нет", f"op_{prefix}_{op_id}"),
        ],
    ]
    await query.edit_message_text(
        f"⚠️ Ты уверен, что хочешь удалить этот {kind}?\n\n"
        "Это действие нельзя отменить.",
        reply_markup=build_inline_keyboard(buttons),
    )


async def confirm_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Execute deletion after confirmation."""
    query = update.callback_query
    if not query or query.data is None:
        return
    await query.answer()

    match = re.search(r"cdel_(e|i)_(\d+)", query.data)
    if not match:
        return

    prefix = match.group(1)
    op_id = int(match.group(2))

    user_id = await get_user_id(update, context)
    if not user_id:
        await query.edit_message_text(
            "❌ Ты не зарегистрирован.",
            reply_markup=get_home_button(),
        )
        return

    async for session in get_db():
        op: Optional[Union[Expense, Income]]
        if prefix == "e":
            op = await crud.get_expense_by_id(session, op_id)
        else:
            op = await crud.get_income_by_id(session, op_id)

        if not op:
            await query.edit_message_text(
                "❌ Операция не найдена.",
                reply_markup=get_home_button(),
            )
            return

        can = await crud.can_modify_operation(
            session, user_id, op.user_id, op.family_id
        )
        if not can:
            await query.edit_message_text(
                "🚫 У вас нет прав на удаление этой операции.",
                reply_markup=get_home_button(),
            )
            return

        if prefix == "e":
            await crud.delete_expense(session, op_id)
        else:
            await crud.delete_income(session, op_id)
        # Commit explicitly: this handler returns inside the `async for get_db()`
        # loop, so the generator's post-yield commit never runs.
        await session.commit()

        kind = "Расход" if prefix == "e" else "Доход"
        buttons = [
            [("◀️ К операциям", "recent_ops")],
            [("🏠 Главное меню", "start")],
        ]
        await query.edit_message_text(
            f"✅ {kind} успешно удалён.",
            reply_markup=build_inline_keyboard(buttons),
        )
        return


# --- Edit flow ---


async def start_edit_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start editing amount — prompt for new value."""
    query = update.callback_query
    if not query or query.data is None or context.user_data is None:
        return ConversationHandler.END
    await query.answer()

    match = re.search(r"edit_(e|i)_amt_(\d+)", query.data)
    if not match:
        return ConversationHandler.END

    prefix = match.group(1)
    op_id = int(match.group(2))
    op_type = "expense" if prefix == "e" else "income"

    context.user_data["pending_edit"] = {
        "type": op_type,
        "id": op_id,
        "field": "amount",
    }

    buttons = [[("❌ Отмена", f"op_{prefix}_{op_id}")]]
    await query.edit_message_text(
        "✏️ Введи новую сумму:",
        reply_markup=build_inline_keyboard(buttons),
    )
    return WAITING_NEW_VALUE


async def start_edit_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Start editing description — prompt for new value."""
    query = update.callback_query
    if not query or query.data is None or context.user_data is None:
        return ConversationHandler.END
    await query.answer()

    match = re.search(r"edit_(e|i)_desc_(\d+)", query.data)
    if not match:
        return ConversationHandler.END

    prefix = match.group(1)
    op_id = int(match.group(2))
    op_type = "expense" if prefix == "e" else "income"

    context.user_data["pending_edit"] = {
        "type": op_type,
        "id": op_id,
        "field": "description",
    }

    buttons = [[("❌ Отмена", f"op_{prefix}_{op_id}")]]
    await query.edit_message_text(
        "✏️ Введи новое описание:",
        reply_markup=build_inline_keyboard(buttons),
    )
    return WAITING_NEW_VALUE


async def receive_new_value(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Receive new value for amount or description and update."""
    message = update.message
    if not message or context.user_data is None:
        return ConversationHandler.END

    pending = context.user_data.get("pending_edit")
    if not pending:
        await message.reply_text(
            "❌ Нет активной операции редактирования.",
            reply_markup=get_home_button(),
        )
        return ConversationHandler.END

    op_type = pending["type"]
    op_id = pending["id"]
    field = pending["field"]
    prefix = "e" if op_type == "expense" else "i"
    text = (message.text or "").strip()

    user_id = await get_user_id(update, context)
    if not user_id:
        await message.reply_text(
            "❌ Ты не зарегистрирован.",
            reply_markup=get_home_button(),
        )
        context.user_data.pop("pending_edit", None)
        return ConversationHandler.END

    if field == "amount":
        try:
            new_amount = Decimal(text.replace(",", "."))
            if new_amount <= 0:
                raise ValueError
        except (InvalidOperation, ValueError):
            await message.reply_text(
                "❌ Неверная сумма. Введи положительное число (например: 150.50):"
            )
            return WAITING_NEW_VALUE

    async for session in get_db():
        op: Optional[Union[Expense, Income]]
        if op_type == "expense":
            op = await crud.get_expense_by_id(session, op_id)
        else:
            op = await crud.get_income_by_id(session, op_id)

        if not op:
            await message.reply_text(
                "❌ Операция не найдена.",
                reply_markup=get_home_button(),
            )
            context.user_data.pop("pending_edit", None)
            return ConversationHandler.END

        can = await crud.can_modify_operation(
            session, user_id, op.user_id, op.family_id
        )
        if not can:
            await message.reply_text(
                "🚫 У вас нет прав на редактирование.",
                reply_markup=get_home_button(),
            )
            context.user_data.pop("pending_edit", None)
            return ConversationHandler.END

        if field == "amount":
            if op_type == "expense":
                await crud.update_expense(session, op_id, amount=new_amount)
            else:
                await crud.update_income(session, op_id, amount=new_amount)
        else:
            if op_type == "expense":
                await crud.update_expense(session, op_id, description=text)
            else:
                await crud.update_income(session, op_id, description=text)
        # Commit explicitly: this handler returns inside the `async for get_db()`
        # loop, so the generator's post-yield commit never runs.
        await session.commit()

        context.user_data.pop("pending_edit", None)

        kind = "Расход" if op_type == "expense" else "Доход"
        field_name = "Сумма" if field == "amount" else "Описание"
        buttons = [
            [("👁 Посмотреть", f"op_{prefix}_{op_id}")],
            [("◀️ К операциям", "recent_ops")],
            [("🏠 Главное меню", "start")],
        ]
        await message.reply_text(
            f"✅ {kind} обновлён. {field_name} изменено.",
            reply_markup=build_inline_keyboard(buttons),
        )
        return ConversationHandler.END

    return ConversationHandler.END


async def cancel_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel editing — go back to detail view."""
    if context.user_data is not None:
        context.user_data.pop("pending_edit", None)
    query = update.callback_query
    if not query or query.data is None:
        return ConversationHandler.END

    match = re.search(r"op_(e|i)_(\d+)", query.data)
    if match:
        prefix = match.group(1)
        op_id = int(match.group(2))
        op_type = "expense" if prefix == "e" else "income"
        await _show_detail(update, context, op_type, op_id)

    return ConversationHandler.END


# --- Category edit (callback-only, no ConversationHandler) ---


async def show_category_picker(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show category selection for editing."""
    query = update.callback_query
    if not query or query.data is None:
        return
    await query.answer()

    match = re.search(r"edit_(e|i)_cat_(\d+)", query.data)
    if not match:
        return

    prefix = match.group(1)
    op_id = int(match.group(2))
    op_type = "expense" if prefix == "e" else "income"
    cat_type = CategoryTypeEnum.EXPENSE if prefix == "e" else CategoryTypeEnum.INCOME

    user_id = await get_user_id(update, context)
    if not user_id:
        await query.edit_message_text(
            "❌ Ты не зарегистрирован.",
            reply_markup=get_home_button(),
        )
        return

    async for session in get_db():
        op: Optional[Union[Expense, Income]]
        if op_type == "expense":
            op = await crud.get_expense_by_id(session, op_id)
        else:
            op = await crud.get_income_by_id(session, op_id)

        if not op:
            await query.edit_message_text(
                "❌ Операция не найдена.",
                reply_markup=get_home_button(),
            )
            return

        categories = await crud.get_family_categories(
            session, op.family_id, category_type=cat_type
        )

        buttons = []
        for cat in categories:
            label = f"{cat.icon} {cat.name}"
            if cat.id == op.category_id:
                label = f"✔️ {label}"
            buttons.append([(label, f"setcat_{prefix}_{op_id}_{cat.id}")])

        buttons.append([("❌ Отмена", f"op_{prefix}_{op_id}")])

        await query.edit_message_text(
            "🏷️ Выбери новую категорию:",
            reply_markup=build_inline_keyboard(buttons),
        )
        return


async def set_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Apply selected category to operation."""
    query = update.callback_query
    if not query or query.data is None:
        return
    await query.answer()

    match = re.search(r"setcat_(e|i)_(\d+)_(\d+)", query.data)
    if not match:
        return

    prefix = match.group(1)
    op_id = int(match.group(2))
    cat_id = int(match.group(3))
    op_type = "expense" if prefix == "e" else "income"

    user_id = await get_user_id(update, context)
    if not user_id:
        await query.edit_message_text(
            "❌ Ты не зарегистрирован.",
            reply_markup=get_home_button(),
        )
        return

    async for session in get_db():
        op: Optional[Union[Expense, Income]]
        if op_type == "expense":
            op = await crud.get_expense_by_id(session, op_id)
        else:
            op = await crud.get_income_by_id(session, op_id)

        if not op:
            await query.edit_message_text(
                "❌ Операция не найдена.",
                reply_markup=get_home_button(),
            )
            return

        can = await crud.can_modify_operation(
            session, user_id, op.user_id, op.family_id
        )
        if not can:
            await query.edit_message_text(
                "🚫 У вас нет прав.",
                reply_markup=get_home_button(),
            )
            return

        if op_type == "expense":
            await crud.update_expense(session, op_id, category_id=cat_id)
        else:
            await crud.update_income(session, op_id, category_id=cat_id)

    await _show_detail(update, context, op_type, op_id)


# --- Handler objects ---

expense_detail_handler = CallbackQueryHandler(
    show_expense_detail, pattern=r"^op_e_\d+$"
)

income_detail_handler = CallbackQueryHandler(show_income_detail, pattern=r"^op_i_\d+$")

delete_confirm_handler = CallbackQueryHandler(
    show_delete_confirm, pattern=r"^del_(e|i)_\d+$"
)

delete_execute_handler = CallbackQueryHandler(
    confirm_delete, pattern=r"^cdel_(e|i)_\d+$"
)

category_picker_handler = CallbackQueryHandler(
    show_category_picker, pattern=r"^edit_(e|i)_cat_\d+$"
)

category_set_handler = CallbackQueryHandler(
    set_category, pattern=r"^setcat_(e|i)_\d+_\d+$"
)

edit_conversation_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(start_edit_amount, pattern=r"^edit_(e|i)_amt_\d+$"),
        CallbackQueryHandler(start_edit_description, pattern=r"^edit_(e|i)_desc_\d+$"),
    ],
    states={
        WAITING_NEW_VALUE: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, receive_new_value),
        ],
    },
    fallbacks=[
        CallbackQueryHandler(cancel_edit, pattern=r"^op_(e|i)_\d+$"),
    ],
    allow_reentry=True,
    name="edit_transaction",
    per_user=True,
    per_chat=True,
    per_message=False,
)
