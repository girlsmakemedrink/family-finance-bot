"""Screenshot/receipt scanning ConversationHandler — batch mode."""

import logging
from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum
from typing import List, Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.database import CategoryTypeEnum, crud
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_PREMIUM_REQUIRED,
    MSG_PREMIUM_UPGRADE,
    MSG_SCAN_DAILY_LIMIT,
    MSG_SCAN_DESCRIPTION_LINE,
    MSG_SCAN_ENTER_DESCRIPTION,
    MSG_SCAN_FOUND_ITEMS,
    MSG_SCAN_ITEM,
    MSG_SCAN_NO_AMOUNTS,
    MSG_SCAN_PROCESSING,
    MSG_SCAN_SAVED,
    MSG_SCAN_SEND_PHOTO,
    MSG_SCAN_SUMMARY,
    PREMIUM_STARS_PRICE,
    SCAN_DAILY_LIMIT,
    TELEGRAM_MESSAGE_NOT_MODIFIED_ERROR_TEXT,
)
from bot.utils.formatters import format_amount
from bot.utils.helpers import (
    answer_query_safely,
    end_conversation_silently,
    end_conversation_and_route,
    extract_id_from_callback,
    get_user_id,
    handle_db_operation,
    notify_expense_to_family,
    safe_html,
)
from bot.utils.keyboards import get_home_button
from bot.utils.premium import build_upgrade_keyboard

logger = logging.getLogger(__name__)


# ============================================================================
# CONSTANTS
# ============================================================================


class ConversationState(IntEnum):
    WAITING_PHOTO = 0
    SELECT_FAMILY = 1
    CONFIRM_ITEM = 2
    SELECT_CATEGORY = 3
    ENTER_DESCRIPTION = 4


class CallbackPattern:
    SCAN_START = "scan_receipt"
    CANCEL = "scan_cancel"
    SELECT_FAMILY_PREFIX = "scan_family_"
    SELECT_CATEGORY_PREFIX = "scan_cat_"
    ADD_ITEM = "scan_add"
    SKIP_ITEM = "scan_skip"
    USE_OCR_DESC = "scan_use_desc"
    SKIP_DESC = "scan_no_desc"


MAIN_NAV_PATTERN = (
    "^(start|categories|settings|help|add_expense|add_income"
    "|my_expenses|family_expenses|my_families|create_family"
    "|join_family|family_settings|stats_start|quick_expense|search)$"
)


# ============================================================================
# DATA CLASS
# ============================================================================


@dataclass
class ScanData:
    family_id: Optional[int] = None
    family_name: Optional[str] = None
    photo_file_id: Optional[str] = None
    transactions: List[dict] = field(default_factory=list)
    current_index: int = 0
    saved_count: int = 0
    skipped_count: int = 0
    category_id: Optional[int] = None
    category_name: Optional[str] = None

    _FIELDS = (
        "family_id",
        "family_name",
        "photo_file_id",
        "transactions",
        "current_index",
        "saved_count",
        "skipped_count",
        "category_id",
        "category_name",
    )

    @classmethod
    def from_context(cls, context: ContextTypes.DEFAULT_TYPE) -> "ScanData":
        ud = context.user_data or {}
        return cls(
            family_id=ud.get("scan_family_id"),
            family_name=ud.get("scan_family_name"),
            photo_file_id=ud.get("scan_photo_file_id"),
            transactions=ud.get("scan_transactions", []),
            current_index=ud.get("scan_current_index", 0),
            saved_count=ud.get("scan_saved_count", 0),
            skipped_count=ud.get("scan_skipped_count", 0),
            category_id=ud.get("scan_category_id"),
            category_name=ud.get("scan_category_name"),
        )

    def save_to_context(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        ud = context.user_data
        if ud is None:
            return
        for f in self._FIELDS:
            val = getattr(self, f)
            if val is not None:
                ud[f"scan_{f}"] = val

    def clear_from_context(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        if context.user_data is None:
            return
        for f in self._FIELDS:
            context.user_data.pop(f"scan_{f}", None)


# ============================================================================
# HELPERS
# ============================================================================


def _get_scan_count_key() -> str:
    return f"scan_count_{date.today().isoformat()}"


def _increment_scan_count(context: ContextTypes.DEFAULT_TYPE) -> int:
    key = _get_scan_count_key()
    count = (context.user_data or {}).get(key, 0) + 1
    if context.user_data is not None:
        context.user_data[key] = count
    return count


def _get_scan_count(context: ContextTypes.DEFAULT_TYPE) -> int:
    return (context.user_data or {}).get(_get_scan_count_key(), 0)


async def _edit_safely(
    query,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: Optional[str] = HTML_PARSE_MODE,
):
    try:
        return await query.edit_message_text(
            text, parse_mode=parse_mode, reply_markup=reply_markup
        )
    except BadRequest as e:
        if TELEGRAM_MESSAGE_NOT_MODIFIED_ERROR_TEXT in str(e):
            return query.message
        raise


async def _send_or_edit(
    update: Update,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: Optional[str] = HTML_PARSE_MODE,
) -> None:
    if update.message:
        await update.message.reply_text(
            text, parse_mode=parse_mode, reply_markup=reply_markup
        )
        return
    query = update.callback_query
    if query:
        await _edit_safely(
            query, text, reply_markup=reply_markup, parse_mode=parse_mode
        )


def _current_tx(scan_data: ScanData) -> Optional[dict]:
    if 0 <= scan_data.current_index < len(scan_data.transactions):
        return scan_data.transactions[scan_data.current_index]
    return None


# ============================================================================
# HANDLERS
# ============================================================================


async def scan_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await answer_query_safely(query)

    user_id = await get_user_id(update, context)
    if not user_id:
        await _send_or_edit(
            update,
            "❌ Ты не зарегистрирован. Используй команду /start.",
            reply_markup=get_home_button(),
        )
        return ConversationHandler.END

    async def check_premium(session):
        return await crud.get_user_by_id(session, user_id)

    user = await handle_db_operation(check_premium, "Error checking premium")
    if user is None:
        await _send_or_edit(
            update,
            "❌ Произошла ошибка. Попробуй позже.",
            reply_markup=get_home_button(),
        )
        return ConversationHandler.END

    if not user.is_premium:
        text = MSG_PREMIUM_REQUIRED + MSG_PREMIUM_UPGRADE.format(
            price=PREMIUM_STARS_PRICE
        )
        await _send_or_edit(update, text, reply_markup=build_upgrade_keyboard())
        return ConversationHandler.END

    count = _get_scan_count(context)
    if count >= SCAN_DAILY_LIMIT:
        await _send_or_edit(
            update,
            MSG_SCAN_DAILY_LIMIT.format(count=count, limit=SCAN_DAILY_LIMIT),
            reply_markup=get_home_button(),
        )
        return ConversationHandler.END

    cancel_kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]]
    )
    await _send_or_edit(update, MSG_SCAN_SEND_PHOTO, reply_markup=cancel_kb)
    return ConversationState.WAITING_PHOTO


async def scan_receive_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.message:
        return ConversationState.WAITING_PHOTO
    if not update.message.photo:
        await update.message.reply_text(
            "📸 Пожалуйста, отправьте фото чека или скриншот."
        )
        return ConversationState.WAITING_PHOTO

    photo = update.message.photo[-1]
    photo_file_id = photo.file_id

    processing_msg = await update.message.reply_text(MSG_SCAN_PROCESSING)

    try:
        file = await context.bot.get_file(photo_file_id)
        image_bytes = await file.download_as_bytearray()
    except Exception as e:
        logger.error(f"Error downloading photo: {e}")
        cancel_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]]
        )
        await processing_msg.edit_text(MSG_SCAN_NO_AMOUNTS, reply_markup=cancel_kb)
        return ConversationState.WAITING_PHOTO

    from bot.utils.ai_extractor import extract_all_from_image

    results = await extract_all_from_image(bytes(image_bytes))

    if not results:
        cancel_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]]
        )
        await processing_msg.edit_text(MSG_SCAN_NO_AMOUNTS, reply_markup=cancel_kb)
        return ConversationState.WAITING_PHOTO

    _increment_scan_count(context)

    transactions: List[dict] = [
        {"amount": r.amount, "description": r.description} for r in results
    ]

    scan_data = ScanData(
        photo_file_id=photo_file_id,
        transactions=transactions,
        current_index=0,
        saved_count=0,
        skipped_count=0,
    )
    scan_data.save_to_context(context)

    preview_lines = []
    for i, tx in enumerate(transactions, 1):
        amt = format_amount(tx["amount"])
        desc = tx.get("description") or ""
        line = f"{i}. <b>{amt}</b>"
        if desc:
            line += f" — {safe_html(desc)}"
        preview_lines.append(line)

    text = MSG_SCAN_FOUND_ITEMS.format(
        count=len(transactions),
        items_preview="\n".join(preview_lines),
    )

    user_id = await get_user_id(update, context)

    async def get_families(session):
        return await crud.get_user_families(session, user_id)

    families = await handle_db_operation(get_families, "Error fetching families")

    if not families:
        await processing_msg.edit_text(
            "❌ Ты не состоишь ни в одной семье.\n\n"
            "Сначала создайте или присоединитесь к семье.",
            reply_markup=get_home_button(),
            parse_mode=HTML_PARSE_MODE,
        )
        scan_data.clear_from_context(context)
        return ConversationHandler.END

    if len(families) == 1:
        scan_data.family_id = families[0].id
        scan_data.family_name = families[0].name
        scan_data.save_to_context(context)

        text += f"\n\n👨‍👩‍👧‍👦 Семья: " f"<b>{safe_html(families[0].name)}</b>"
        await processing_msg.edit_text(text, parse_mode=HTML_PARSE_MODE)
        return await _show_current_item_msg(processing_msg, context)

    keyboard_rows: List[List[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f.name,
                callback_data=(f"{CallbackPattern.SELECT_FAMILY_PREFIX}{f.id}"),
            )
        ]
        for f in families
    ]
    keyboard_rows.append(
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]
    )

    text += "\n\n👨‍👩‍👧‍👦 <b>Выбери семью:</b>"
    await processing_msg.edit_text(
        text,
        parse_mode=HTML_PARSE_MODE,
        reply_markup=InlineKeyboardMarkup(keyboard_rows),
    )
    return ConversationState.SELECT_FAMILY


async def scan_select_family(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not query or query.data is None:
        return ConversationHandler.END
    await answer_query_safely(query)

    family_id = extract_id_from_callback(query.data)

    async def get_family(session):
        return await crud.get_family_by_id(session, family_id)

    family = await handle_db_operation(
        get_family, f"Error selecting family {family_id}"
    )

    if not family:
        await _edit_safely(query, "❌ Семья не найдена.", reply_markup=get_home_button())
        return ConversationHandler.END

    scan_data = ScanData.from_context(context)
    scan_data.family_id = family_id
    scan_data.family_name = family.name
    scan_data.save_to_context(context)

    return await _show_current_item_query(query, context)


async def _build_item_text_and_keyboard(
    scan_data: ScanData,
) -> tuple:
    tx = _current_tx(scan_data)
    if not tx:
        return None, None

    desc_line = ""
    if tx.get("description"):
        desc_line = MSG_SCAN_DESCRIPTION_LINE.format(
            description=safe_html(tx["description"])
        )

    text = MSG_SCAN_ITEM.format(
        current=scan_data.current_index + 1,
        total=len(scan_data.transactions),
        amount=format_amount(tx["amount"]),
        description_line=desc_line,
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Добавить",
                    callback_data=CallbackPattern.ADD_ITEM,
                ),
                InlineKeyboardButton(
                    "⏭ Пропустить",
                    callback_data=CallbackPattern.SKIP_ITEM,
                ),
            ],
            [
                InlineKeyboardButton(
                    "❌ Отменить всё",
                    callback_data=CallbackPattern.CANCEL,
                )
            ],
        ]
    )
    return text, keyboard


async def _show_current_item_query(query, context: ContextTypes.DEFAULT_TYPE) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = await _build_item_text_and_keyboard(scan_data)
    if text is None:
        return await _show_summary_query(query, context)
    await _edit_safely(query, text, reply_markup=keyboard)
    return ConversationState.CONFIRM_ITEM


async def _show_current_item_msg(message, context: ContextTypes.DEFAULT_TYPE) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = await _build_item_text_and_keyboard(scan_data)
    if text is None:
        return await _show_summary_msg(message, context)
    await message.edit_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
    return ConversationState.CONFIRM_ITEM


async def scan_add_item(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await answer_query_safely(query)

    scan_data = ScanData.from_context(context)
    return await _show_category_selection(query, context, scan_data)


async def scan_skip_item(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await answer_query_safely(query)

    scan_data = ScanData.from_context(context)
    scan_data.skipped_count += 1
    scan_data.current_index += 1
    scan_data.save_to_context(context)

    if scan_data.current_index >= len(scan_data.transactions):
        return await _show_summary_query(query, context)

    return await _show_current_item_query(query, context)


async def _show_category_selection(
    query, context: ContextTypes.DEFAULT_TYPE, scan_data: ScanData
) -> int:
    async def get_categories(session):
        return await crud.get_family_categories(
            session,
            scan_data.family_id,
            category_type=CategoryTypeEnum.EXPENSE,
        )

    categories = await handle_db_operation(get_categories, "Error fetching categories")

    if not categories:
        await _edit_safely(
            query,
            "❌ Категории расходов не найдены.",
            reply_markup=get_home_button(),
        )
        return ConversationHandler.END

    keyboard_rows: List[List[InlineKeyboardButton]] = []
    row: List[InlineKeyboardButton] = []

    for cat in categories:
        btn = InlineKeyboardButton(
            cat.name,
            callback_data=(f"{CallbackPattern.SELECT_CATEGORY_PREFIX}{cat.id}"),
        )
        row.append(btn)
        if len(row) == 2:
            keyboard_rows.append(row)
            row = []
    if row:
        keyboard_rows.append(row)

    keyboard_rows.append(
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]
    )

    tx = _current_tx(scan_data)
    amount_str = format_amount(tx["amount"]) if tx else "?"
    idx = scan_data.current_index + 1
    total = len(scan_data.transactions)
    text = (
        f"🏷️ <b>Выбери категорию</b> ({idx}/{total})\n\n"
        f"💰 Сумма: <b>{amount_str}</b>\n"
    )
    if tx and tx.get("description"):
        text += f"📝 {safe_html(tx['description'])}\n"
    text += "\nВыбери категорию расхода:"

    await _edit_safely(query, text, reply_markup=InlineKeyboardMarkup(keyboard_rows))
    return ConversationState.SELECT_CATEGORY


async def scan_select_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query or query.data is None:
        return ConversationHandler.END
    await answer_query_safely(query)

    category_id = extract_id_from_callback(query.data)
    scan_data = ScanData.from_context(context)
    scan_data.category_id = category_id

    async def get_cat(session):
        return await crud.get_category_by_id(session, category_id)

    cat = await handle_db_operation(get_cat, "Error fetching category")
    scan_data.category_name = cat.name if cat else "?"
    scan_data.save_to_context(context)

    tx = _current_tx(scan_data)
    amount_str = format_amount(tx["amount"]) if tx else "?"

    text = MSG_SCAN_ENTER_DESCRIPTION.format(
        amount=amount_str,
        category=safe_html(scan_data.category_name),
    )

    buttons: List[List[InlineKeyboardButton]] = []
    if tx and tx.get("description"):
        buttons.append(
            [
                InlineKeyboardButton(
                    f"📝 {tx['description'][:30]}",
                    callback_data=CallbackPattern.USE_OCR_DESC,
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                "⏭ Без описания",
                callback_data=CallbackPattern.SKIP_DESC,
            )
        ]
    )
    buttons.append(
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]
    )

    await _edit_safely(query, text, reply_markup=InlineKeyboardMarkup(buttons))
    return ConversationState.ENTER_DESCRIPTION


async def scan_use_ocr_desc(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await answer_query_safely(query)

    scan_data = ScanData.from_context(context)
    tx = _current_tx(scan_data)
    description = tx.get("description") if tx else None

    return await _save_and_next(query, context, description, is_callback=True)


async def scan_skip_desc(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await answer_query_safely(query)

    return await _save_and_next(query, context, None, is_callback=True)


async def scan_enter_description_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    if not update.message:
        return ConversationState.ENTER_DESCRIPTION
    text = update.message.text
    description = text.strip()[:200] if text else None

    return await _save_and_next(update, context, description, is_callback=False)


async def _save_and_next(
    update_or_query,
    context: ContextTypes.DEFAULT_TYPE,
    description: Optional[str],
    is_callback: bool,
) -> int:
    scan_data = ScanData.from_context(context)
    tx = _current_tx(scan_data)

    user_id = (context.user_data or {}).get("user_id")
    if not user_id or not tx:
        err = "❌ Ошибка: отсутствуют данные."
        if is_callback:
            await _edit_safely(update_or_query, err, reply_markup=get_home_button())
        else:
            await update_or_query.message.reply_text(
                err, reply_markup=get_home_button()
            )
        scan_data.clear_from_context(context)
        return ConversationHandler.END

    async def create_expense(session):
        expense = await crud.create_expense(
            session,
            user_id=user_id,
            family_id=scan_data.family_id,
            category_id=scan_data.category_id,
            amount=tx["amount"],
            description=description,
            receipt_photo_id=scan_data.photo_file_id,
        )
        category = await crud.get_category_by_id(session, scan_data.category_id)
        family_members = await crud.get_family_members(session, scan_data.family_id)
        return expense, category, family_members

    result = await handle_db_operation(create_expense, "Error saving scanned expense")

    if result is None:
        err = "❌ Ошибка сохранения. Попробуй позже."
        if is_callback:
            await _edit_safely(update_or_query, err, reply_markup=get_home_button())
        else:
            await update_or_query.message.reply_text(
                err, reply_markup=get_home_button()
            )
        scan_data.clear_from_context(context)
        return ConversationHandler.END

    expense, category, family_members = result
    cat_name = category.name if category else "?"

    try:
        await notify_expense_to_family(context.bot, expense, family_members)
    except Exception as e:
        logger.error(f"Error notifying family: {e}")

    from bot.utils.budget_checker import check_budget_after_expense
    from bot.database import get_db

    if scan_data.family_id is not None and scan_data.category_id is not None:
        async for _budget_session in get_db():
            await check_budget_after_expense(
                context.bot,
                _budget_session,
                scan_data.family_id,
                scan_data.category_id,
            )

    saved_text = MSG_SCAN_SAVED.format(
        amount=format_amount(expense.amount),
        category=safe_html(cat_name),
    )

    scan_data.saved_count += 1
    scan_data.current_index += 1
    scan_data.category_id = None
    scan_data.category_name = None
    scan_data.save_to_context(context)

    has_more = scan_data.current_index < len(scan_data.transactions)

    if is_callback:
        await _edit_safely(update_or_query, saved_text)
        if has_more:
            return await _show_current_item_query(update_or_query, context)
        return await _show_summary_query(update_or_query, context)
    else:
        await update_or_query.message.reply_text(saved_text, parse_mode=HTML_PARSE_MODE)
        if has_more:
            return await _show_current_item_from_message(
                update_or_query.message, context
            )
        return await _show_summary_from_message(update_or_query.message, context)


async def _show_current_item_from_message(
    message, context: ContextTypes.DEFAULT_TYPE
) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = await _build_item_text_and_keyboard(scan_data)
    if text is None:
        return await _show_summary_from_message(message, context)
    await message.reply_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
    return ConversationState.CONFIRM_ITEM


async def _show_summary_query(query, context: ContextTypes.DEFAULT_TYPE) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = _build_summary(scan_data)
    await _edit_safely(query, text, reply_markup=keyboard)
    scan_data.clear_from_context(context)
    return ConversationHandler.END


async def _show_summary_from_message(
    message, context: ContextTypes.DEFAULT_TYPE
) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = _build_summary(scan_data)
    await message.reply_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
    scan_data.clear_from_context(context)
    return ConversationHandler.END


async def _show_summary_msg(message, context: ContextTypes.DEFAULT_TYPE) -> int:
    scan_data = ScanData.from_context(context)
    text, keyboard = _build_summary(scan_data)

    user_id = (context.user_data or {}).get("user_id")
    if user_id and scan_data.saved_count > 0:
        from bot.database import get_db
        from bot.utils.constants import FEEDBACK_TRIGGER_FIRST_SCAN
        from bot.utils.feedback import append_feedback_row, should_show_feedback

        async for session in get_db():
            if await should_show_feedback(
                session, user_id, FEEDBACK_TRIGGER_FIRST_SCAN
            ):
                keyboard = append_feedback_row(keyboard, FEEDBACK_TRIGGER_FIRST_SCAN)

    await message.edit_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)
    scan_data.clear_from_context(context)
    return ConversationHandler.END


def _build_summary(scan_data: ScanData) -> tuple:
    text = MSG_SCAN_SUMMARY.format(
        total=len(scan_data.transactions),
        saved=scan_data.saved_count,
        skipped=scan_data.skipped_count,
    )
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "📸 Сканировать ещё",
                    callback_data=CallbackPattern.SCAN_START,
                )
            ],
            [InlineKeyboardButton("🏠 Главное меню", callback_data="start")],
        ]
    )
    return text, keyboard


async def scan_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await answer_query_safely(query)

    await _edit_safely(
        query,
        "❌ Сканирование отменено.",
        reply_markup=get_home_button(),
        parse_mode=None,
    )

    ScanData().clear_from_context(context)
    return ConversationHandler.END


# ============================================================================
# CONVERSATION HANDLER
# ============================================================================

scan_receipt_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(scan_start, pattern=f"^{CallbackPattern.SCAN_START}$"),
        CommandHandler("scan", scan_start),
    ],
    states={
        ConversationState.WAITING_PHOTO: [
            MessageHandler(filters.PHOTO, scan_receive_photo),
        ],
        ConversationState.SELECT_FAMILY: [
            CallbackQueryHandler(
                scan_select_family,
                pattern=(f"^{CallbackPattern.SELECT_FAMILY_PREFIX}\\d+$"),
            ),
        ],
        ConversationState.CONFIRM_ITEM: [
            CallbackQueryHandler(
                scan_add_item,
                pattern=f"^{CallbackPattern.ADD_ITEM}$",
            ),
            CallbackQueryHandler(
                scan_skip_item,
                pattern=f"^{CallbackPattern.SKIP_ITEM}$",
            ),
        ],
        ConversationState.SELECT_CATEGORY: [
            CallbackQueryHandler(
                scan_select_category,
                pattern=(f"^{CallbackPattern.SELECT_CATEGORY_PREFIX}\\d+$"),
            ),
        ],
        ConversationState.ENTER_DESCRIPTION: [
            CallbackQueryHandler(
                scan_use_ocr_desc,
                pattern=f"^{CallbackPattern.USE_OCR_DESC}$",
            ),
            CallbackQueryHandler(
                scan_skip_desc,
                pattern=f"^{CallbackPattern.SKIP_DESC}$",
            ),
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                scan_enter_description_text,
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", scan_cancel),
        CallbackQueryHandler(scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"),
        CallbackQueryHandler(end_conversation_silently, pattern="^nav_back$"),
        CallbackQueryHandler(end_conversation_and_route, pattern=MAIN_NAV_PATTERN),
    ],
    allow_reentry=True,
    name="scan_receipt_conversation",
    persistent=False,
    per_chat=True,
    per_user=True,
    per_message=False,
)
