"""Helper utilities for bot handlers."""

import html
import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Optional

from telegram import Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from bot.utils.constants import (
    HTML_PARSE_MODE,
    TELEGRAM_MESSAGE_NOT_MODIFIED_ERROR_TEXT,
)

logger = logging.getLogger(__name__)


def safe_html(text: str) -> str:
    """Escape user-supplied text for safe interpolation into HTML messages."""
    return html.escape(str(text))


async def answer_query_safely(query) -> None:
    """Answer callback query safely, ignoring errors."""
    if query:
        try:
            await query.answer()
        except Exception as e:
            logger.debug(f"Failed to answer query: {e}")


async def safe_edit_message(query, text: str, **kwargs):
    """Safely edit message, handling 'Message is not modified' error.

    Args:
        query: CallbackQuery object
        text: New message text
        **kwargs: Additional arguments for edit_message_text

    This function prevents BadRequest exceptions when trying to edit a message
    with the same content. If the message hasn't changed, it just answers the
    callback query without raising an error.
    """
    try:
        await query.edit_message_text(text, **kwargs)
    except BadRequest as e:
        if TELEGRAM_MESSAGE_NOT_MODIFIED_ERROR_TEXT not in str(e):
            raise
        # If message is not modified, just answer the callback query
        await query.answer()


def split_text_by_lines(text: str, max_length: int) -> list[str]:
    """Split text into chunks by line boundaries with max length limit."""
    parts: list[str] = []
    current_part = ""

    for line in text.split("\n"):
        if len(current_part) + len(line) + 1 > max_length:
            if current_part:
                parts.append(current_part)
            current_part = line + "\n"
        else:
            current_part += line + "\n"

    if current_part:
        parts.append(current_part)

    # Split any chunks that still exceed max_length (single long lines)
    result: list[str] = []
    for part in parts:
        while len(part) > max_length:
            result.append(part[:max_length])
            part = part[max_length:]
        if part:
            result.append(part)

    return result


async def end_conversation_silently(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Silently end a conversation without handling the callback.

    This is used as a fallback handler for 'nav_back' in ConversationHandlers.
    Since navigation_back_callback_handler is registered in group=-1,
    it will process the callback first and handle navigation before
    ConversationHandlers see it.

    Args:
        update: Telegram update object
        context: Telegram context object

    Returns:
        ConversationHandler.END
    """
    from telegram.ext import ConversationHandler

    # Just end the conversation
    # navigation_back_callback_handler (in group=-1) will handle the actual navigation
    return ConversationHandler.END


async def end_conversation_and_route(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """End conversation and route to the requested handler.

    This handler is used for main navigation callbacks that should
    exit the current conversation and navigate to a different section.

    Args:
        update: Telegram update object
        context: Telegram context object

    Returns:
        ConversationHandler.END
    """
    from telegram.ext import ConversationHandler
    from bot.handlers.navigation import _handle_navigation_state

    query = update.callback_query
    if not query:
        return ConversationHandler.END

    # Answer callback to remove loading state
    await query.answer()

    # Get callback data (which is the navigation state)
    callback_data = query.data
    if callback_data is None:
        return ConversationHandler.END

    # Map callback data to navigation state
    # The callback_data matches the state names in NAVIGATION_ROUTES
    navigation_state = callback_data

    # Route to the appropriate handler
    await _handle_navigation_state(navigation_state, update, context)

    return ConversationHandler.END


async def get_user_id(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> Optional[int]:
    """Get user_id from context or fetch from database.

    This helper function ensures that user_id is always available, even if
    the bot was restarted or context was cleared. It first tries to get
    user_id from context.user_data, and if not found, fetches it from the
    database using telegram_id.

    If the user doesn't exist in the database, it automatically creates them.
    This ensures that users can interact with the bot without explicitly
    running /start first.

    Args:
        update: Telegram update object
        context: Telegram context object

    Returns:
        User ID if found or created, None otherwise
    """
    # Try to get user_id from context
    user_id = (context.user_data or {}).get("user_id")
    if user_id:
        return user_id

    # Get telegram_id from update
    if not update.effective_user:
        logger.warning("Cannot get user_id: no effective_user in update")
        return None

    telegram_id = update.effective_user.id
    effective_user = update.effective_user

    # Fetch user from database
    from bot.database import crud, get_db

    async for session in get_db():
        user = await crud.get_user_by_telegram_id(session, telegram_id)

        # If user doesn't exist, create them automatically
        if not user:
            logger.info(
                f"User with telegram_id {telegram_id} not found, creating new user"
            )

            # Build full name from Telegram user data
            full_name = (
                effective_user.full_name or effective_user.first_name or "Unknown"
            )
            username = effective_user.username

            try:
                user = await crud.create_user(
                    session, telegram_id=telegram_id, name=full_name, username=username
                )
                await session.commit()
                logger.info(
                    f"Auto-created user: {user.name} (id={user.id}, telegram_id={telegram_id})"
                )
            except Exception as e:
                logger.error(
                    f"Error auto-creating user with telegram_id {telegram_id}: {e}"
                )
                await session.rollback()
                return None

        # Save user_id in context for future use
        user_id = user.id
        if context.user_data is not None:
            context.user_data["user_id"] = user_id
            context.user_data["telegram_id"] = telegram_id
        logger.info(
            f"Retrieved user_id {user_id} from database for telegram_id {telegram_id}"
        )
        return user_id

    return None


def extract_id_from_callback(callback_data: str, index: int = -1) -> int:
    """Extract numeric ID from callback data by split index."""
    return int(callback_data.split("_")[index])


async def handle_db_operation(operation, error_message: str):
    """
    Execute database operation with consistent error handling.

    Preserves existing handler behavior:
    - uses a single session yielded by get_db()
    - eagerly loads iterable ORM objects before session closes
    - returns None on errors
    """
    from bot.database import get_db

    result = None
    async for session in get_db():
        try:
            result = await operation(session)
            if (
                result
                and hasattr(result, "__iter__")
                and not isinstance(result, (str, bytes, dict))
            ):
                result_list = list(result)
                for obj in result_list:
                    if hasattr(obj, "__dict__"):
                        for key in obj.__dict__.keys():
                            getattr(obj, key, None)
                result = result_list
            await session.commit()
        except Exception as e:
            logger.error(f"{error_message}: {e}", exc_info=True)
            await session.rollback()
            result = None
        finally:
            break
    return result


def validate_amount(amount_str: str) -> Optional[Decimal]:
    """
    Validate and parse amount string.

    Args:
        amount_str: Amount as string

    Returns:
        Decimal amount if valid, None otherwise

    Rules:
        - Must be positive number
        - Can have up to 2 decimal places
        - Maximum 10 digits before decimal point
    """
    if not amount_str or not amount_str.strip():
        return None

    amount_str = amount_str.strip().replace(",", ".")

    # Check format with regex
    if not re.match(r"^\d{1,10}(\.\d{1,2})?$", amount_str):
        return None

    try:
        amount = Decimal(amount_str)

        # Check if positive
        if amount <= 0:
            return None

        # Check maximum value
        if amount > Decimal("9999999999.99"):
            return None

        return amount
    except (InvalidOperation, ValueError):
        return None


def validate_description(description: str, max_length: int = 500) -> bool:
    """
    Validate expense description.

    Args:
        description: Description text
        max_length: Maximum allowed length (default: 500)

    Returns:
        True if valid, False otherwise

    Rules:
        - Not empty after stripping whitespace
        - Length <= max_length
        - No control characters
    """
    if not description:
        return False

    description = description.strip()

    if not description:
        return False

    if len(description) > max_length:
        return False

    # Check for control characters (except newline and tab)
    if any(ord(char) < 32 and char not in "\n\t" for char in description):
        return False

    return True


def validate_family_name(name: str) -> bool:
    """
    Validate family name.

    Args:
        name: Family name

    Returns:
        True if valid, False otherwise

    Rules:
        - Not empty after stripping
        - Length between 1 and 100 characters
        - No control characters
    """
    if not name:
        return False

    name = name.strip()

    if not name or len(name) > 100:
        return False

    # Check for control characters
    if any(ord(char) < 32 for char in name):
        return False

    return True


def validate_invite_code(code: str) -> bool:
    """
    Validate invite code format.

    Args:
        code: Invite code

    Returns:
        True if valid, False otherwise

    Rules:
        - 8-16 uppercase alphanumeric characters
    """
    if not code:
        return False

    code = code.strip().upper()

    # Check format
    if not re.match(r"^[A-Z0-9]{8,16}$", code):
        return False

    return True


def sanitize_input(text: str, max_length: int = 1000) -> str:
    """
    Sanitize user input by removing potentially harmful content.

    Args:
        text: Input text
        max_length: Maximum allowed length

    Returns:
        Sanitized text
    """
    if not text:
        return ""

    # Strip whitespace
    text = text.strip()

    # Truncate to max length
    text = text[:max_length]

    # Remove control characters (except newline and tab)
    text = "".join(char for char in text if ord(char) >= 32 or char in "\n\t")

    return text


async def notify_expense_to_family(bot, expense, family_members) -> None:
    """Send notifications about new expenses to family members.

    Notifies all family members (except the one who added the expense)
    that a new expense has been recorded. Respects user notification settings.

    Args:
        session: Database session
        bot: Bot instance
        expense: Expense object with loaded user and category relationships
        family_members: List of tuples (User, FamilyMember) from get_family_members
    """
    from bot.utils.formatters import format_amount
    from bot.utils.keyboards import get_expense_notification_keyboard

    try:
        message = _build_operation_notification_message(
            title="💸 <b>Новый расход в семье</b>",
            actor_name=expense.user.name,
            category_name=expense.category.name,
            amount_label="💰 <b>Сумма:</b>",
            amount_value=format_amount(expense.amount),
            description=expense.description,
        )
        await _notify_family_members(
            bot=bot,
            family_members=family_members,
            actor_user_id=expense.user_id,
            message=message,
            reply_markup=get_expense_notification_keyboard(),
            disabled_log_message="expense notifications disabled",
            sent_log_message=f"for expense {expense.id}",
            failed_log_prefix="expense notification",
        )
    except Exception as e:
        logger.error(f"Error in notify_expense_to_family: {e}")


async def notify_income_to_family(bot, income, family_members) -> None:
    """Send notifications about new income to family members.

    Notifies all family members (except the one who added the income)
    that a new income has been recorded. Respects user notification settings.

    Args:
        session: Database session
        bot: Bot instance
        income: Income object with loaded user and category relationships
        family_members: List of tuples (User, FamilyMember) from get_family_members
    """
    from bot.utils.formatters import format_amount
    from bot.utils.keyboards import get_income_notification_keyboard

    try:
        message = _build_operation_notification_message(
            title="💰 <b>Новый доход в семье</b>",
            actor_name=income.user.name,
            category_name=income.category.name,
            amount_label="💵 <b>Сумма:</b>",
            amount_value=format_amount(income.amount),
            description=income.description,
        )
        await _notify_family_members(
            bot=bot,
            family_members=family_members,
            actor_user_id=income.user_id,
            message=message,
            reply_markup=get_income_notification_keyboard(),
            disabled_log_message="operation notifications disabled",
            sent_log_message=f"for income {income.id}",
            failed_log_prefix="income notification",
        )
    except Exception as e:
        logger.error(f"Error in notify_income_to_family: {e}")


async def notify_member_joined_family(
    bot, member_name: str, family, family_members
) -> None:
    """Notify existing family members that a new member joined via deep link."""
    from bot.utils.constants import MSG_FAMILY_MEMBER_JOINED_NOTIFICATION

    message = MSG_FAMILY_MEMBER_JOINED_NOTIFICATION.format(
        member_name=safe_html(member_name),
        family_name=safe_html(family.name),
    )

    try:
        for user, _fm in family_members:
            if user.name == member_name:
                continue
            try:
                await bot.send_message(
                    chat_id=user.telegram_id,
                    text=message,
                    parse_mode=HTML_PARSE_MODE,
                )
            except Exception as e:
                logger.warning(
                    f"Failed to send join notification to user {user.id}: {e}"
                )
    except Exception as e:
        logger.error(f"Error in notify_member_joined_family: {e}")


def build_referral_link(bot_username: str, user_id: int) -> str:
    """Build a personal referral deep link encoding the referrer's internal user id."""
    return f"https://t.me/{bot_username}?start=ref_{user_id}"


async def notify_referrer(bot, referrer, joiner_name: str) -> None:
    """Tell the referrer that someone joined via their link. Best-effort."""
    from bot.utils.constants import (
        MSG_REFERRAL_BONUS_GRANTED,
        REFERRAL_BONUS_TRANSACTIONS,
    )

    try:
        await bot.send_message(
            chat_id=referrer.telegram_id,
            text=MSG_REFERRAL_BONUS_GRANTED.format(
                name=safe_html(joiner_name), bonus=REFERRAL_BONUS_TRANSACTIONS
            ),
            parse_mode=HTML_PARSE_MODE,
        )
    except Exception as e:
        logger.warning(f"Failed to notify referrer {referrer.telegram_id}: {e}")


def _build_operation_notification_message(
    *,
    title: str,
    actor_name: str,
    category_name: str,
    amount_label: str,
    amount_value: str,
    description: Optional[str],
) -> str:
    """Build notification text for family members about a new operation."""
    message = (
        f"{title}\n\n"
        f"👤 <b>Добавил:</b> {safe_html(actor_name)}\n"
        f"<b>Категория:</b> {safe_html(category_name)}\n"
        f"{amount_label} {amount_value}\n"
    )
    if description:
        message += f"📝 <b>Описание:</b> {safe_html(description)}\n"
    return message


async def _notify_family_members(
    *,
    bot,
    family_members,
    actor_user_id: int,
    message: str,
    reply_markup,
    disabled_log_message: str,
    sent_log_message: str,
    failed_log_prefix: str,
) -> None:
    """Send notification message to all eligible family members."""
    for user, _family_member in family_members:
        if user.id == actor_user_id:
            continue

        if not user.expense_notifications_enabled:
            logger.debug(f"User {user.id} has {disabled_log_message}, skipping")
            continue

        try:
            await bot.send_message(
                chat_id=user.telegram_id,
                text=message,
                parse_mode=HTML_PARSE_MODE,
                reply_markup=reply_markup,
            )
            logger.info(
                f"Sent {failed_log_prefix} to user {user.id} {sent_log_message}"
            )
        except Exception as e:
            # Log error but continue sending to other members.
            logger.warning(f"Failed to send {failed_log_prefix} to user {user.id}: {e}")
