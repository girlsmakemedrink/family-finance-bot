"""Screenshot/receipt scanning ConversationHandler."""

import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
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

from bot.database import CategoryTypeEnum, crud, get_db
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_PREMIUM_REQUIRED,
    MSG_PREMIUM_UPGRADE,
    MSG_SCAN_CATEGORY_LINE,
    MSG_SCAN_DAILY_LIMIT,
    MSG_SCAN_DESCRIPTION_LINE,
    MSG_SCAN_ERROR,
    MSG_SCAN_NO_API_KEY,
    MSG_SCAN_PROCESSING,
    MSG_SCAN_RESULT,
    MSG_SCAN_SAVED,
    MSG_SCAN_SEND_PHOTO,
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
from bot.utils.keyboards import add_navigation_buttons, get_home_button
from bot.utils.premium import build_upgrade_keyboard
from config.settings import settings

logger = logging.getLogger(__name__)


# ============================================================================
# CONSTANTS
# ============================================================================


class ConversationState(IntEnum):
    """Conversation states for the screenshot scanning flow."""

    WAITING_PHOTO = 0
    CONFIRM_RESULT = 1
    SELECT_FAMILY = 2
    SELECT_CATEGORY = 3


class CallbackPattern:
    """Callback data patterns for screenshot scanning."""

    SCAN_START = "scan_receipt"
    CONFIRM_AMOUNT = "scan_confirm"
    CANCEL = "scan_cancel"
    SELECT_FAMILY_PREFIX = "scan_family_"
    SELECT_CATEGORY_PREFIX = "scan_cat_"


# Main navigation pattern to catch callbacks from other sections
# so the conversation can be ended and rerouted.
MAIN_NAV_PATTERN = "^(start|categories|settings|help|add_expense|add_income|my_expenses|family_expenses|my_families|create_family|join_family|family_settings|stats_start|quick_expense|search)$"


# ============================================================================
# DATA CLASSES
# ============================================================================


@dataclass
class ScanData:
    """Data class for screenshot scanning context."""

    family_id: Optional[int] = None
    family_name: Optional[str] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    amount: Optional[Decimal] = None
    description: Optional[str] = None
    photo_file_id: Optional[str] = None
    suggested_category: Optional[str] = None

    @classmethod
    def from_context(
        cls, context: ContextTypes.DEFAULT_TYPE, prefix: str = "scan"
    ) -> "ScanData":
        """Create ScanData from context user_data."""
        return cls(
            family_id=context.user_data.get(f"{prefix}_family_id"),
            family_name=context.user_data.get(f"{prefix}_family_name"),
            category_id=context.user_data.get(f"{prefix}_category_id"),
            category_name=context.user_data.get(f"{prefix}_category_name"),
            amount=context.user_data.get(f"{prefix}_amount"),
            description=context.user_data.get(f"{prefix}_description"),
            photo_file_id=context.user_data.get(f"{prefix}_photo_file_id"),
            suggested_category=context.user_data.get(f"{prefix}_suggested_category"),
        )

    def save_to_context(
        self, context: ContextTypes.DEFAULT_TYPE, prefix: str = "scan"
    ) -> None:
        """Save scan data to context."""
        if self.family_id is not None:
            context.user_data[f"{prefix}_family_id"] = self.family_id
        if self.family_name is not None:
            context.user_data[f"{prefix}_family_name"] = self.family_name
        if self.category_id is not None:
            context.user_data[f"{prefix}_category_id"] = self.category_id
        if self.category_name is not None:
            context.user_data[f"{prefix}_category_name"] = self.category_name
        if self.amount is not None:
            context.user_data[f"{prefix}_amount"] = self.amount
        if self.description is not None:
            context.user_data[f"{prefix}_description"] = self.description
        if self.photo_file_id is not None:
            context.user_data[f"{prefix}_photo_file_id"] = self.photo_file_id
        if self.suggested_category is not None:
            context.user_data[f"{prefix}_suggested_category"] = self.suggested_category

    def clear_from_context(
        self, context: ContextTypes.DEFAULT_TYPE, prefix: str = "scan"
    ) -> None:
        """Clear scan data from context."""
        for field in (
            "family_id",
            "family_name",
            "category_id",
            "category_name",
            "amount",
            "description",
            "photo_file_id",
            "suggested_category",
        ):
            context.user_data.pop(f"{prefix}_{field}", None)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


def _get_scan_count_key() -> str:
    """Return the context key for today's scan counter."""
    return f"scan_count_{date.today().isoformat()}"


def _increment_scan_count(context: ContextTypes.DEFAULT_TYPE) -> int:
    """Increment and return the daily scan counter."""
    key = _get_scan_count_key()
    count = context.user_data.get(key, 0) + 1
    context.user_data[key] = count
    return count


def _get_scan_count(context: ContextTypes.DEFAULT_TYPE) -> int:
    """Get current daily scan count."""
    return context.user_data.get(_get_scan_count_key(), 0)


async def _edit_message_text_safely(
    query,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: Optional[str] = HTML_PARSE_MODE,
):
    """Edit callback message, swallowing 'Message is not modified' errors."""
    try:
        return await query.edit_message_text(
            text, parse_mode=parse_mode, reply_markup=reply_markup
        )
    except BadRequest as e:
        if TELEGRAM_MESSAGE_NOT_MODIFIED_ERROR_TEXT in str(e):
            logger.debug("Skipped message edit because content/markup did not change")
            return query.message
        raise


async def _send_or_edit_message(
    update: Update,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: Optional[str] = HTML_PARSE_MODE,
) -> None:
    """Send new message or edit existing one based on update type."""
    if update.message:
        await update.message.reply_text(
            text, parse_mode=parse_mode, reply_markup=reply_markup
        )
        return

    query = update.callback_query
    if query:
        await _edit_message_text_safely(
            query, text, parse_mode=parse_mode, reply_markup=reply_markup
        )


# ============================================================================
# HANDLERS
# ============================================================================


async def scan_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Entry point: check premium, API key, daily limit, then ask for photo."""
    query = update.callback_query
    await answer_query_safely(query)

    user_id = await get_user_id(update, context)
    if not user_id:
        keyboard = get_home_button()
        await _send_or_edit_message(
            update,
            "❌ Вы не зарегистрированы. Используйте команду /start для регистрации.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    # Check premium status
    async def check_premium(session):
        user = await crud.get_user_by_id(session, user_id)
        if not user:
            return None
        return user

    user = await handle_db_operation(check_premium, "Error checking premium status")
    if user is None:
        keyboard = get_home_button()
        await _send_or_edit_message(
            update,
            "❌ Произошла ошибка. Пожалуйста, попробуйте позже.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    if not user.is_premium:
        text = MSG_PREMIUM_REQUIRED + MSG_PREMIUM_UPGRADE.format(price=PREMIUM_STARS_PRICE)
        keyboard = build_upgrade_keyboard()
        await _send_or_edit_message(update, text, reply_markup=keyboard)
        return ConversationHandler.END

    # Check API key availability
    if not settings.ANTHROPIC_API_KEY:
        keyboard = get_home_button()
        await _send_or_edit_message(update, MSG_SCAN_NO_API_KEY, reply_markup=keyboard)
        return ConversationHandler.END

    # Check daily limit
    count = _get_scan_count(context)
    if count >= SCAN_DAILY_LIMIT:
        text = MSG_SCAN_DAILY_LIMIT.format(count=count, limit=SCAN_DAILY_LIMIT)
        keyboard = get_home_button()
        await _send_or_edit_message(update, text, reply_markup=keyboard)
        return ConversationHandler.END

    # Ask user to send a photo
    cancel_keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "❌ Отмена", callback_data=CallbackPattern.CANCEL
                )
            ]
        ]
    )
    await _send_or_edit_message(
        update, MSG_SCAN_SEND_PHOTO, reply_markup=cancel_keyboard
    )

    logger.info(f"User {user_id} started screenshot scanning")
    return ConversationState.WAITING_PHOTO


async def scan_receive_photo(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Receive photo, send to Claude API, show extracted data."""
    if not update.message or not update.message.photo:
        await update.message.reply_text(
            "📸 Пожалуйста, отправьте фото чека или скриншот."
        )
        return ConversationState.WAITING_PHOTO

    # Get the largest photo
    photo = update.message.photo[-1]
    photo_file_id = photo.file_id

    # Send "processing" indicator
    processing_msg = await update.message.reply_text(MSG_SCAN_PROCESSING)

    # Download the photo
    try:
        file = await context.bot.get_file(photo_file_id)
        image_bytes = await file.download_as_bytearray()
    except Exception as e:
        logger.error(f"Error downloading photo: {e}")
        await processing_msg.edit_text(MSG_SCAN_ERROR)
        return ConversationState.WAITING_PHOTO

    # Call AI extractor
    from bot.utils.ai_extractor import extract_from_image

    result = await extract_from_image(bytes(image_bytes), settings.ANTHROPIC_API_KEY)

    if result is None or result.amount is None:
        cancel_keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "❌ Отмена", callback_data=CallbackPattern.CANCEL
                    )
                ]
            ]
        )
        await processing_msg.edit_text(
            MSG_SCAN_ERROR,
            reply_markup=cancel_keyboard,
        )
        return ConversationState.WAITING_PHOTO

    # Increment daily scan counter
    _increment_scan_count(context)

    # Store extracted data in context
    scan_data = ScanData(
        amount=result.amount,
        description=result.description,
        photo_file_id=photo_file_id,
        suggested_category=result.category_suggestion,
    )
    scan_data.save_to_context(context)

    # Build result message
    description_line = ""
    if result.description:
        description_line = MSG_SCAN_DESCRIPTION_LINE.format(
            description=safe_html(result.description)
        )

    category_line = ""
    if result.category_suggestion:
        category_line = MSG_SCAN_CATEGORY_LINE.format(
            category=safe_html(result.category_suggestion)
        )

    text = MSG_SCAN_RESULT.format(
        amount=format_amount(result.amount),
        description_line=description_line,
        category_line=category_line,
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Подтвердить", callback_data=CallbackPattern.CONFIRM_AMOUNT
                )
            ],
            [
                InlineKeyboardButton(
                    "❌ Отмена", callback_data=CallbackPattern.CANCEL
                )
            ],
        ]
    )

    await processing_msg.edit_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)

    logger.info(
        f"Extracted from screenshot: amount={result.amount}, "
        f"desc={result.description}, cat={result.category_suggestion}"
    )
    return ConversationState.CONFIRM_RESULT


async def scan_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """User confirmed the extracted amount. Show family selection or skip."""
    query = update.callback_query
    await answer_query_safely(query)

    user_id = await get_user_id(update, context)
    if not user_id:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Вы не зарегистрированы. Используйте команду /start для регистрации.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    # Get user families
    async def get_families(session):
        return await crud.get_user_families(session, user_id)

    families = await handle_db_operation(get_families, "Error fetching families")

    if families is None:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Произошла ошибка. Пожалуйста, попробуйте позже.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    if not families:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Вы не состоите ни в одной семье.\n\n"
            "Сначала создайте семью или присоединитесь к существующей.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    # If only one family, skip family selection
    if len(families) == 1:
        scan_data = ScanData.from_context(context)
        scan_data.family_id = families[0].id
        scan_data.family_name = families[0].name
        scan_data.save_to_context(context)
        return await _show_category_selection(query, context)

    # Show family selection
    keyboard_rows: List[List[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                family.name,
                callback_data=f"{CallbackPattern.SELECT_FAMILY_PREFIX}{family.id}",
            )
        ]
        for family in families
    ]
    keyboard_rows.append(
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]
    )
    keyboard = InlineKeyboardMarkup(keyboard_rows)

    await _edit_message_text_safely(
        query,
        "👨‍👩‍👧‍👦 <b>Выберите семью</b>\n\n"
        "Для какой семьи сохранить расход?",
        reply_markup=keyboard,
    )
    return ConversationState.SELECT_FAMILY


async def scan_select_family(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Handle family selection after screenshot confirmation."""
    query = update.callback_query
    await answer_query_safely(query)

    family_id = extract_id_from_callback(query.data)

    async def get_family(session):
        return await crud.get_family_by_id(session, family_id)

    family = await handle_db_operation(
        get_family, f"Error selecting family {family_id}"
    )

    if not family:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query, "❌ Семья не найдена.", reply_markup=keyboard
        )
        return ConversationHandler.END

    scan_data = ScanData.from_context(context)
    scan_data.family_id = family_id
    scan_data.family_name = family.name
    scan_data.save_to_context(context)

    logger.info(f"User selected family {family_id} for scanned receipt")
    return await _show_category_selection(query, context)


async def _show_category_selection(
    query, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Show category selection with AI suggestion highlighted."""
    scan_data = ScanData.from_context(context)

    async def get_categories(session):
        return await crud.get_family_categories(
            session, scan_data.family_id, category_type=CategoryTypeEnum.EXPENSE
        )

    categories = await handle_db_operation(get_categories, "Error fetching categories")

    if not categories:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Категории расходов не найдены.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    # Build category buttons (2 per row), highlighting the AI suggestion
    suggestion_lower = (
        scan_data.suggested_category.lower().strip()
        if scan_data.suggested_category
        else ""
    )
    keyboard_rows: List[List[InlineKeyboardButton]] = []
    row: List[InlineKeyboardButton] = []

    for cat in categories:
        label = cat.name
        if suggestion_lower and cat.name.lower().strip() == suggestion_lower:
            label = f"✨ {cat.name}"
        button = InlineKeyboardButton(
            label,
            callback_data=f"{CallbackPattern.SELECT_CATEGORY_PREFIX}{cat.id}",
        )
        row.append(button)
        if len(row) == 2:
            keyboard_rows.append(row)
            row = []

    if row:
        keyboard_rows.append(row)

    keyboard_rows.append(
        [InlineKeyboardButton("❌ Отмена", callback_data=CallbackPattern.CANCEL)]
    )
    keyboard = InlineKeyboardMarkup(keyboard_rows)

    amount_str = format_amount(scan_data.amount) if scan_data.amount else "?"
    text = (
        f"🏷️ <b>Выберите категорию</b>\n\n"
        f"💰 Сумма: <b>{amount_str}</b>\n"
    )
    if scan_data.description:
        text += f"📝 Описание: {safe_html(scan_data.description)}\n"
    text += "\nВыберите категорию расхода:"

    await _edit_message_text_safely(query, text, reply_markup=keyboard)
    return ConversationState.SELECT_CATEGORY


async def scan_select_category(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Save expense with selected category, notify family, show success."""
    query = update.callback_query
    await answer_query_safely(query)

    category_id = extract_id_from_callback(query.data)
    scan_data = ScanData.from_context(context)
    scan_data.category_id = category_id
    scan_data.save_to_context(context)

    user_id = await get_user_id(update, context)
    if not user_id:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Произошла ошибка. Пожалуйста, попробуйте позже.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    # Validate all required fields
    if not all([user_id, scan_data.family_id, scan_data.category_id, scan_data.amount]):
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Ошибка: отсутствуют данные.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    # Create expense
    async def create_expense(session):
        expense = await crud.create_expense(
            session,
            user_id=user_id,
            family_id=scan_data.family_id,
            category_id=scan_data.category_id,
            amount=scan_data.amount,
            description=scan_data.description,
            receipt_photo_id=scan_data.photo_file_id,
        )
        category = await crud.get_category_by_id(session, scan_data.category_id)
        family = await crud.get_family_by_id(session, scan_data.family_id)
        family_members = await crud.get_family_members(session, scan_data.family_id)
        return expense, category, family, family_members

    result = await handle_db_operation(create_expense, "Error saving scanned expense")

    if result is None:
        keyboard = get_home_button()
        await _edit_message_text_safely(
            query,
            "❌ Произошла ошибка при сохранении расхода. Пожалуйста, попробуйте позже.",
            reply_markup=keyboard,
        )
        return ConversationHandler.END

    expense, category, family, family_members = result
    category_name = category.name if category else "?"
    family_name = family.name if family else scan_data.family_name or "?"

    # Notify family members
    try:
        await notify_expense_to_family(context.bot, expense, family_members)
    except Exception as e:
        logger.error(f"Error notifying family about scanned expense: {e}")

    # Build success message
    description_line = ""
    if scan_data.description:
        description_line = f"📝 Описание: {safe_html(scan_data.description)}\n"

    text = MSG_SCAN_SAVED.format(
        amount=format_amount(expense.amount),
        category=safe_html(category_name),
        description_line=description_line,
        family=safe_html(family_name),
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "📸 Сканировать ещё", callback_data=CallbackPattern.SCAN_START
                )
            ],
            [InlineKeyboardButton("🏠 Главное меню", callback_data="start")],
        ]
    )

    await _edit_message_text_safely(query, text, reply_markup=keyboard)

    logger.info(
        f"Saved scanned expense: id={expense.id}, user={user_id}, "
        f"family={scan_data.family_id}, amount={scan_data.amount}"
    )

    # Clean up context
    scan_data.clear_from_context(context)

    return ConversationHandler.END


async def scan_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel the scanning flow."""
    query = update.callback_query
    await answer_query_safely(query)

    keyboard = get_home_button()
    await _edit_message_text_safely(
        query,
        "❌ Сканирование отменено.",
        reply_markup=keyboard,
        parse_mode=None,
    )

    scan_data = ScanData()
    scan_data.clear_from_context(context)

    logger.info(f"User {context.user_data.get('user_id')} cancelled screenshot scanning")
    return ConversationHandler.END


# ============================================================================
# CONVERSATION HANDLER
# ============================================================================

scan_receipt_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(
            scan_start, pattern=f"^{CallbackPattern.SCAN_START}$"
        ),
        CommandHandler("scan", scan_start),
    ],
    states={
        ConversationState.WAITING_PHOTO: [
            MessageHandler(filters.PHOTO, scan_receive_photo),
        ],
        ConversationState.CONFIRM_RESULT: [
            CallbackQueryHandler(
                scan_confirm, pattern=f"^{CallbackPattern.CONFIRM_AMOUNT}$"
            ),
        ],
        ConversationState.SELECT_FAMILY: [
            CallbackQueryHandler(
                scan_select_family,
                pattern=f"^{CallbackPattern.SELECT_FAMILY_PREFIX}\\d+$",
            ),
        ],
        ConversationState.SELECT_CATEGORY: [
            CallbackQueryHandler(
                scan_select_category,
                pattern=f"^{CallbackPattern.SELECT_CATEGORY_PREFIX}\\d+$",
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", scan_cancel),
        CallbackQueryHandler(
            scan_cancel, pattern=f"^{CallbackPattern.CANCEL}$"
        ),
        CallbackQueryHandler(
            end_conversation_silently, pattern="^nav_back$"
        ),
        # Main navigation fallbacks - end conversation and route to new section
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN
        ),
    ],
    allow_reentry=True,
    name="scan_receipt_conversation",
    persistent=False,
    per_chat=True,
    per_user=True,
    per_message=False,
)
