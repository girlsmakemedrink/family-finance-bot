"""Handlers for detailed expense reports."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Message
from telegram.ext import ContextTypes

from bot.database import crud, get_db
from bot.utils.constants import HTML_PARSE_MODE, TELEGRAM_MAX_MESSAGE_LENGTH
from bot.utils.formatters import format_amount, format_date, format_month_year
from bot.utils.charts import create_text_bar
from bot.utils.helpers import get_user_id, split_text_by_lines
from bot.utils.keyboards import MAIN_MENU_CALLBACK, get_home_button
from bot.handlers.expenses import CallbackPattern, ViewData

logger = logging.getLogger(__name__)
EMPTY_DASH = "—"
ELLIPSIS = "..."
MAX_MONTHS_TO_SHOW = 12
MAX_EXPENSES_PER_CATEGORY = 10
MAX_DESCRIPTION_LENGTH = 50
TRUNCATED_DESCRIPTION_LENGTH = 47
CHART_BAR_LENGTH = 15
REPORT_SEPARATOR = "━━━━━━━━━━━━━━━━━━━━━━\n"
ERROR_DATA_NOT_FOUND = "❌ Ошибка: данные не найдены"
ERROR_PERIODS_NOT_FOUND = "❌ Нет доступных месяцев с расходами"
ERROR_YEARS_NOT_FOUND = "❌ Нет доступных лет с расходами"
ERROR_FETCH_DATA = "❌ Ошибка при получении данных"
ERROR_REPORT_GENERATION = "❌ Ошибка при генерации отчета"
MONTHLY_GENERATION_MESSAGE = "📊 Генерирую отчет..."
YEARLY_GENERATION_MESSAGE = "📊 Генерирую годовой отчет..."
FIRST_MONTH = 1
LAST_MONTH = 12


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


async def send_long_message(
    update: Update,
    text: str,
    parse_mode: str = HTML_PARSE_MODE,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> None:
    """Send a message, splitting it into multiple messages if it exceeds Telegram's limit.

    Args:
        update: Update object
        text: Message text
        parse_mode: Parse mode (default: HTML)
        reply_markup: Optional keyboard markup (will be attached to the last message part)
    """
    # Get the chat
    if update.callback_query:
        cb_message = update.callback_query.message
        if not isinstance(cb_message, Message):
            return
        chat_id = cb_message.chat_id
        bot = cb_message.get_bot()
    else:
        if not update.effective_chat:
            return
        chat_id = update.effective_chat.id
        bot = update.get_bot()

    if len(text) <= TELEGRAM_MAX_MESSAGE_LENGTH:
        await bot.send_message(
            chat_id=chat_id, text=text, parse_mode=parse_mode, reply_markup=reply_markup
        )
        return

    parts = split_text_by_lines(text, TELEGRAM_MAX_MESSAGE_LENGTH)

    # Send each part
    for i, part in enumerate(parts):
        # Add keyboard only to the last part
        markup = reply_markup if i == len(parts) - 1 else None
        await bot.send_message(
            chat_id=chat_id,
            text=part.strip(),
            parse_mode=parse_mode,
            reply_markup=markup,
        )


def _as_markup(keyboard: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    """Wrap button matrix into Telegram inline keyboard markup."""
    return InlineKeyboardMarkup(keyboard)


def _build_report_type_keyboard() -> InlineKeyboardMarkup:
    """Build keyboard for choosing report period granularity."""
    keyboard = [
        [
            InlineKeyboardButton(
                "📅 Отчет за месяц",
                callback_data=f"{CallbackPattern.DETAILED_REPORT_TYPE_PREFIX}month",
            )
        ],
        [
            InlineKeyboardButton(
                "📆 Отчет за год",
                callback_data=f"{CallbackPattern.DETAILED_REPORT_TYPE_PREFIX}year",
            )
        ],
        [InlineKeyboardButton("🔙 Назад", callback_data=CallbackPattern.NAV_BACK)],
        [InlineKeyboardButton("🏠 Главное меню", callback_data=MAIN_MENU_CALLBACK)],
    ]
    return _as_markup(keyboard)


def _build_report_type_message(months_count: int, years_count: int) -> str:
    """Build text shown before selecting report granularity."""
    return (
        "📊 <b>Выбери тип отчёта:</b>\n\n"
        f"Доступно месяцев с расходами: {months_count}\n"
        f"Доступно лет с расходами: {years_count}"
    )


def _save_periods_to_context(
    context: ContextTypes.DEFAULT_TYPE, months: list, years: list
) -> None:
    """Save available report periods for follow-up handlers."""
    if context.user_data is None:
        return
    context.user_data["dr_months"] = [
        (int(month.year), int(month.month)) for month in months
    ]
    context.user_data["dr_years"] = [int(year) for year in years]


def _get_back_button_pattern(context: ContextTypes.DEFAULT_TYPE) -> str:
    """Return callback pattern for 'Back' button based on report scope."""
    is_family = (context.user_data or {}).get("dr_is_family", False)
    return (
        CallbackPattern.FAMILY_DETAILED_REPORT
        if is_family
        else CallbackPattern.MY_DETAILED_REPORT
    )


async def _get_available_expense_periods(
    family_id: int,
    user_id: Optional[int] = None,
) -> tuple[list, list]:
    """Get unique months and years that have expenses."""
    from sqlalchemy import extract, select
    from bot.database.models import Expense

    async def get_expense_periods(session):
        query_months = (
            select(
                extract("year", Expense.date).label("year"),
                extract("month", Expense.date).label("month"),
            )
            .where(Expense.family_id == family_id)
            .group_by("year", "month")
            .order_by("year", "month")
        )
        if user_id is not None:
            query_months = query_months.where(Expense.user_id == user_id)

        months_result = await session.execute(query_months)
        months = months_result.all()

        query_years = (
            select(extract("year", Expense.date).label("year"))
            .where(Expense.family_id == family_id)
            .group_by("year")
            .order_by("year")
        )
        if user_id is not None:
            query_years = query_years.where(Expense.user_id == user_id)

        years_result = await session.execute(query_years)
        years = years_result.scalars().all()

        return months, years

    async for session in get_db():
        return await get_expense_periods(session)

    return [], []


async def _resolve_report_scope(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Resolve current report scope (family/personal) and context payload."""
    is_family = (context.user_data or {}).get("dr_is_family", False)
    if is_family:
        return is_family, None, ViewData.from_context(context, prefix="family_view")
    return is_family, await get_user_id(update, context), ViewData.from_context(context)


async def _fetch_report_summary(
    is_family: bool,
    user_id: Optional[int],
    family_id: int,
    start_date: datetime,
    end_date: datetime,
) -> dict:
    """Load report summary for family or personal scope."""
    async for session in get_db():
        if is_family:
            return await crud.get_family_expenses_detailed_report(
                session,
                family_id,
                start_date=start_date,
                end_date=end_date,
            )
        if user_id is None:
            return {}
        return await crud.get_user_expenses_detailed_monthly_report(
            session,
            user_id,
            family_id,
            start_date=start_date,
            end_date=end_date,
        )

    return {}


async def _send_report_result(
    update: Update,
    query,
    summary: dict,
    period_name: str,
) -> None:
    """Render and send report message with home keyboard."""
    message = format_detailed_report(summary, period_name)
    await _delete_query_message_safely(query)

    await send_long_message(update, message, reply_markup=get_home_button())


async def _generate_and_send_report(
    update: Update,
    query,
    is_family: bool,
    user_id: Optional[int],
    view_data: ViewData,
    start_date: datetime,
    end_date: datetime,
    period_name: str,
) -> None:
    """Fetch report summary, render and send result."""
    if view_data.family_id is None:
        return
    summary = await _fetch_report_summary(
        is_family,
        user_id,
        view_data.family_id,
        start_date,
        end_date,
    )
    await _send_report_result(update, query, summary, period_name)


async def _delete_query_message_safely(query) -> None:
    """Delete callback message safely when possible."""
    try:
        await query.message.delete()
    except Exception:
        return


def format_detailed_report(summary_data: dict, period_name: str) -> str:
    """Format detailed report message.

    Args:
        summary_data: Dictionary with summary statistics (from get_user_expenses_detailed_monthly_report)
        period_name: Name of the period (e.g., "Октябрь 2025", "2025 год")

    Returns:
        Formatted report message
    """
    total = summary_data.get("total", Decimal("0"))
    by_category = summary_data.get("by_category", [])

    # Start with header and total
    message = (
        f"📊 <b>Детальный отчет за {period_name}</b>\n\n"
        f"💰 <b>Общая сумма расходов:</b> {format_amount(total)}\n\n"
    )

    if total == 0:
        message += "✨ За выбранный период не было расходов!\n\n"
    elif by_category:
        # Add category breakdown with chart
        message += "📈 <b>Расходы по категориям:</b>\n\n"

        # Get max amount for bar scaling
        max_amount = (
            max(cat["amount"] for cat in by_category) if by_category else Decimal("0")
        )

        for cat_data in by_category:
            cat_name = cat_data["category_name"]
            amount = cat_data["amount"]
            percentage = cat_data.get("percentage", 0)
            expenses = cat_data.get("expenses", [])

            # Category header with total and percentage
            message += f"• <b>{cat_name}</b>\n"
            message += f"💵 {format_amount(amount)} ({percentage:.1f}%)\n"

            # Add text bar chart
            bar = create_text_bar(
                float(amount), float(max_amount), length=CHART_BAR_LENGTH
            )
            message += f"{bar}\n\n"

            # Add detailed expenses within this category (limit to top 10)
            if expenses:
                message += "📝 <i>Детализация:</i>\n"
                expense_count = len(expenses)
                for expense in expenses[:MAX_EXPENSES_PER_CATEGORY]:
                    exp_amount = expense["amount"]
                    exp_description = expense["description"] or EMPTY_DASH
                    exp_date = expense["date"]

                    # Format date
                    date_str = format_date(exp_date)

                    # Truncate long descriptions
                    if len(exp_description) > MAX_DESCRIPTION_LENGTH:
                        exp_description = (
                            exp_description[:TRUNCATED_DESCRIPTION_LENGTH] + ELLIPSIS
                        )

                    message += f"  • {date_str}: {format_amount(exp_amount)} - {exp_description}\n"

                # If there are more expenses, show a note
                if expense_count > MAX_EXPENSES_PER_CATEGORY:
                    remaining_count = expense_count - MAX_EXPENSES_PER_CATEGORY
                    message += f"  <i>{ELLIPSIS} и еще {remaining_count} расходов</i>\n"

                message += "\n"

        # Add visual chart summary at the end
        message += REPORT_SEPARATOR
        message += "📊 <b>Диаграмма расходов:</b>\n\n"

        for cat_data in by_category:
            cat_name = cat_data["category_name"]
            percentage = cat_data.get("percentage", 0)

            # Create percentage bar
            bar = create_text_bar(percentage, 100, length=CHART_BAR_LENGTH)
            message += f"• {cat_name}\n"
            message += f"{bar} {percentage:.1f}%\n\n"

    message += REPORT_SEPARATOR

    return message


# ============================================================================
# DETAILED REPORT HANDLERS
# ============================================================================


async def detailed_report_select_type(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle detailed report button - show type selection (month/year)."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    user_id = await get_user_id(update, context)
    view_data = ViewData.from_context(context)

    if not all([user_id, view_data.family_id]) or view_data.family_id is None:
        await query.answer(ERROR_DATA_NOT_FOUND, show_alert=True)
        return

    try:
        months, years = await _get_available_expense_periods(
            family_id=view_data.family_id,
            user_id=user_id,
        )
    except Exception as e:
        logger.error(f"Error getting expense periods: {e}")
        await query.answer(ERROR_FETCH_DATA, show_alert=True)
        return

    _save_periods_to_context(context, months, years)

    await query.edit_message_text(
        _build_report_type_message(len(months), len(years)),
        reply_markup=_build_report_type_keyboard(),
        parse_mode=HTML_PARSE_MODE,
    )


async def detailed_report_select_month(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show month selection for detailed report."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    months_data = (context.user_data or {}).get("dr_months", [])

    if not months_data:
        await query.answer(ERROR_PERIODS_NOT_FOUND, show_alert=True)
        return

    # Build keyboard with recent months first (reversed)
    keyboard = []
    for year, month in reversed(months_data[-MAX_MONTHS_TO_SHOW:]):
        month_name = format_month_year(month, year)
        callback_data = f"{CallbackPattern.DETAILED_REPORT_MONTH_PREFIX}{year}_{month}"
        keyboard.append([InlineKeyboardButton(month_name, callback_data=callback_data)])

    back_button = _get_back_button_pattern(context)
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data=back_button)])

    await query.edit_message_text(
        "📅 <b>Выбери месяц для отчёта:</b>\n\n"
        "Показаны последние 12 месяцев с расходами",
        reply_markup=_as_markup(keyboard),
        parse_mode=HTML_PARSE_MODE,
    )


async def detailed_report_select_year(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show year selection for detailed report."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    years_data = (context.user_data or {}).get("dr_years", [])

    if not years_data:
        await query.answer(ERROR_YEARS_NOT_FOUND, show_alert=True)
        return

    # Build keyboard with recent years first (reversed)
    keyboard = []
    for year in reversed(years_data):
        callback_data = f"{CallbackPattern.DETAILED_REPORT_YEAR_PREFIX}{year}"
        keyboard.append([InlineKeyboardButton(str(year), callback_data=callback_data)])

    back_button = _get_back_button_pattern(context)
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data=back_button)])

    await query.edit_message_text(
        "📆 <b>Выбери год для отчёта:</b>",
        reply_markup=_as_markup(keyboard),
        parse_mode=HTML_PARSE_MODE,
    )


async def generate_monthly_report(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Generate and send detailed monthly report."""
    query = update.callback_query
    if query is None:
        return
    await query.answer(MONTHLY_GENERATION_MESSAGE)

    # Parse year and month from callback data
    callback_data = query.data
    if callback_data is None:
        return
    year_month = callback_data.replace(CallbackPattern.DETAILED_REPORT_MONTH_PREFIX, "")
    year, month = map(int, year_month.split("_"))

    is_family, user_id, view_data = await _resolve_report_scope(update, context)

    if not view_data.family_id:
        await query.answer(ERROR_DATA_NOT_FOUND, show_alert=True)
        return

    # Calculate date range for the month
    start_date = datetime(year, month, 1)
    if month == 12:
        end_date = datetime(year + 1, 1, 1) - timedelta(days=1)
    else:
        end_date = datetime(year, month + 1, 1) - timedelta(days=1)

    # Month name
    period_name = format_month_year(month, year)

    try:
        await _generate_and_send_report(
            update,
            query,
            is_family,
            user_id,
            view_data,
            start_date,
            end_date,
            period_name,
        )

        logger.info(
            f"Sent detailed monthly report for {'family' if is_family else 'user'} {view_data.family_id}, period {period_name}"
        )

    except Exception as e:
        logger.error(f"Error generating monthly report: {e}", exc_info=True)
        await query.answer(ERROR_REPORT_GENERATION, show_alert=True)


async def generate_yearly_report(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Generate and send detailed yearly report."""
    query = update.callback_query
    if query is None:
        return
    await query.answer(YEARLY_GENERATION_MESSAGE)

    # Parse year from callback data
    callback_data = query.data
    if callback_data is None:
        return
    year = int(callback_data.replace(CallbackPattern.DETAILED_REPORT_YEAR_PREFIX, ""))

    is_family, user_id, view_data = await _resolve_report_scope(update, context)

    if not view_data.family_id:
        await query.answer(ERROR_DATA_NOT_FOUND, show_alert=True)
        return

    # Calculate date range for the year
    start_date = datetime(year, FIRST_MONTH, 1)
    end_date = datetime(year, LAST_MONTH, 31, 23, 59, 59)

    period_name = f"{year} год"

    try:
        await _generate_and_send_report(
            update,
            query,
            is_family,
            user_id,
            view_data,
            start_date,
            end_date,
            period_name,
        )

        logger.info(
            f"Sent detailed yearly report for {'family' if is_family else 'user'} {view_data.family_id}, period {period_name}"
        )

    except Exception as e:
        logger.error(f"Error generating yearly report: {e}", exc_info=True)
        await query.answer(ERROR_REPORT_GENERATION, show_alert=True)


# ============================================================================
# FAMILY DETAILED REPORT HANDLERS
# ============================================================================


async def family_detailed_report_select_type(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle family detailed report button - show type selection (month/year)."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    view_data = ViewData.from_context(context, prefix="family_view")

    if not view_data.family_id:
        await query.answer(ERROR_DATA_NOT_FOUND, show_alert=True)
        return

    try:
        months, years = await _get_available_expense_periods(
            family_id=view_data.family_id
        )
    except Exception as e:
        logger.error(f"Error getting family expense periods: {e}")
        await query.answer(ERROR_FETCH_DATA, show_alert=True)
        return

    _save_periods_to_context(context, months, years)
    if context.user_data is not None:
        context.user_data["dr_is_family"] = True

    await query.edit_message_text(
        _build_report_type_message(len(months), len(years)),
        reply_markup=_build_report_type_keyboard(),
        parse_mode=HTML_PARSE_MODE,
    )
