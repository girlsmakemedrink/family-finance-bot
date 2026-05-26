"""Help command handler with detailed information."""

import logging

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from bot.utils.constants import HTML_PARSE_MODE, PREMIUM_STARS_PRICE
from bot.utils.keyboards import get_back_button, get_help_keyboard
from bot.utils.message_utils import MessageHandler as MsgHandler

logger = logging.getLogger(__name__)


# ============================================================================
# Help Text Constants
# ============================================================================

HELP_MAIN_TEXT = (
    "📚 <b>Справка по Family Finance Bot</b>\n\n"
    "🤖 Я помогаю вести учёт финансов всей семьи!\n\n"
    "Выберите раздел для получения подробной информации 👇"
)

HELP_FAMILIES_TEXT = (
    "🏠 <b>Управление семьями</b>\n\n"
    "<b>📝 Создание семьи:</b>\n"
    "Нажмите «Создать семью» в главном меню.\n"
    "После создания вы автоматически становитесь администратором.\n\n"
    "<b>🔗 Присоединение к семье:</b>\n"
    "Нажмите «Присоединиться к семье» в главном меню.\n"
    "Попросите администратора семьи отправить код приглашения.\n\n"
    "<b>👨‍👩‍👧‍👦 Управление:</b>\n"
    "• Мои семьи — список всех ваших семей\n"
    "• Настройки семьи — управление семьёй (только для администраторов)\n\n"
    "<b>🔧 Возможности администратора:</b>\n"
    "• Изменить название семьи\n"
    "• Сгенерировать новый инвайт-код\n"
    "• Управлять участниками\n"
    "• Удалить семью\n\n"
    "💡 <b>Совет:</b> Вы можете состоять в нескольких семьях одновременно!"
)

HELP_EXPENSES_TEXT = (
    "💰 <b>Учёт финансов</b>\n\n"
    "<b>➕ Добавление операций:</b>\n"
    "Нажмите «Добавить расход» или «Добавить доход» в главном меню.\n"
    "Укажите сумму, категорию и описание (опционально).\n\n"
    "<b>⚡ Быстрые расходы:</b>\n"
    "Создайте шаблоны для повторяющихся расходов — "
    "добавляйте траты в одно нажатие.\n\n"
    "<b>📸 Сканирование чеков:</b>\n"
    "Отправьте фото чека или скриншот банковского приложения — "
    "бот распознает суммы и предложит добавить каждую. "
    "Доступно в Premium.\n\n"
    "<b>🔍 Поиск расходов:</b>\n"
    "/search — поиск по описанию, сумме, дате или категории.\n\n"
    "<b>🕘 Последние операции:</b>\n"
    "Нажмите «Мои последние операции» для просмотра "
    "недавних расходов и доходов.\n\n"
    "<b>🏷️ Категории:</b>\n"
    "Нажмите «Категории» — управление категориями расходов и доходов. "
    "Можно добавлять свои категории.\n\n"
    "💡 <b>Совет:</b> Добавляйте описания к расходам для лучшей детализации!"
)

HELP_STATS_TEXT = (
    "📊 <b>Аналитика и статистика</b>\n\n"
    "<b>📈 Статистика:</b>\n"
    "Нажмите «Статистика» в главном меню.\n"
    "Доступна личная и семейная статистика за любой месяц или год.\n\n"
    "<b>📉 Что показывает статистика:</b>\n"
    "• Общая сумма доходов и расходов\n"
    "• Баланс (доходы − расходы)\n"
    "• Количество транзакций\n"
    "• Разбивка по категориям с процентами\n"
    "• Средние расходы в день\n\n"
    "<b>👥 Семейная аналитика:</b>\n"
    "• Кто сколько потратил\n"
    "• Разбивка по участникам и категориям\n"
    "• Детализация по каждой транзакции\n\n"
    "<b>📄 Экспорт:</b>\n"
    "Формируйте HTML-отчёты для сохранения и печати.\n\n"
    "💡 <b>Совет:</b> Регулярно проверяйте статистику для контроля бюджета!"
)

HELP_SETTINGS_TEXT = (
    "⚙️ <b>Настройки</b>\n\n"
    "<b>👤 Личные настройки:</b>\n"
    "Нажмите «Настройки» в главном меню.\n\n"
    "<b>Доступные опции:</b>\n"
    "💱 <b>Валюта</b> — выбор валюты отображения (₽, $, €, ₴)\n"
    "🌍 <b>Часовой пояс</b> — корректное отображение времени\n"
    "📅 <b>Формат даты</b> — DD.MM.YYYY, MM/DD/YYYY или YYYY-MM-DD\n"
    "📊 <b>Месячная сводка</b> — 1-го числа каждого месяца "
    "получайте отчёт за предыдущий месяц\n"
    "🔔 <b>Уведомления об операциях</b> — уведомления о расходах "
    "и доходах других участников семьи\n\n"
    "💡 <b>Совет:</b> Включите месячную сводку, чтобы контролировать бюджет!"
)

HELP_PREMIUM_TEXT = (
    f"⭐ <b>Premium</b>\n\n"
    f"Стоимость: <b>{PREMIUM_STARS_PRICE} ⭐ Stars</b> — единоразовая покупка.\n\n"
    "<b>Что входит в Premium:</b>\n"
    "• ♾️ Безлимитные транзакции\n"
    "• 👨‍👩‍👧‍👦 Неограниченное количество семей\n"
    "• 🏷️ Неограниченные пользовательские категории\n"
    "• 📊 Полная история статистики за все месяцы\n"
    "• 📸 Сканирование чеков и скриншотов\n\n"
    "<b>📸 Сканирование чеков:</b>\n"
    "Отправьте фото чека или скриншот банковского приложения.\n"
    "Бот распознает все суммы и предложит добавить каждую "
    "как отдельный расход с выбором категории и описания.\n"
    "Лимит: 10 сканирований в день.\n\n"
    "<b>Бесплатный план включает:</b>\n"
    "• 50 транзакций в месяц\n"
    "• 1 семья\n"
    "• 5 пользовательских категорий\n"
    "• Статистика за текущий месяц/год"
)


# ============================================================================
# Helper Functions
# ============================================================================


async def _show_help_section(
    update: Update, text: str, back_pattern: str = "help"
) -> None:
    """Show help section with back button.

    Args:
        update: Telegram update object
        text: Help text to display
        back_pattern: Pattern for back button
    """
    if not update.callback_query or not update.callback_query.message:
        return

    await update.callback_query.answer()

    keyboard = get_back_button(back_pattern)

    await update.callback_query.message.edit_text(
        text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
    )


# ============================================================================
# Main Help Handler
# ============================================================================


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /help command.

    Shows detailed help information with quick access buttons.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    if not update.effective_user:
        return

    logger.info(f"User {update.effective_user.id} requested help")

    keyboard = get_help_keyboard()

    await MsgHandler.send_or_edit(update, HELP_MAIN_TEXT, reply_markup=keyboard)


# ============================================================================
# Help Section Handlers
# ============================================================================


async def help_families_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show help about family management.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    await _show_help_section(update, HELP_FAMILIES_TEXT)


async def help_expenses_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show help about expense tracking.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    await _show_help_section(update, HELP_EXPENSES_TEXT)


async def help_stats_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show help about statistics and analytics.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    await _show_help_section(update, HELP_STATS_TEXT)


async def help_settings_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show help about settings.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    await _show_help_section(update, HELP_SETTINGS_TEXT)


async def help_premium_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Show help about premium features.

    Args:
        update: Telegram update object
        context: Telegram context object
    """
    await _show_help_section(update, HELP_PREMIUM_TEXT)


# ============================================================================
# Handler Registration
# ============================================================================

help_handler = CommandHandler("help", help_command)
help_callback_handler = CallbackQueryHandler(help_command, pattern="^help$")

help_families_handler = CallbackQueryHandler(
    help_families_callback, pattern="^help_families$"
)

help_expenses_handler = CallbackQueryHandler(
    help_expenses_callback, pattern="^help_expenses$"
)

help_stats_handler = CallbackQueryHandler(help_stats_callback, pattern="^help_stats$")

help_settings_handler = CallbackQueryHandler(
    help_settings_callback, pattern="^help_settings$"
)

help_premium_handler = CallbackQueryHandler(
    help_premium_callback, pattern="^help_premium$"
)
