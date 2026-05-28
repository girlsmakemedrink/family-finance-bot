"""Constants for messages and mappings used across handlers."""

from decimal import Decimal
from typing import Dict

# ============================================================================
# User Messages
# ============================================================================

# Error Messages
ERROR_USER_NOT_REGISTERED = (
    "❌ Ты не зарегистрирован. Используй команду /start для регистрации."
)
ERROR_USER_NOT_FOUND = "❌ Ошибка: пользователь не найден. Используй команду /start."
ERROR_TEXT_INPUT_REQUIRED = "❌ Пожалуйста, введи текстовое название семьи."
ERROR_GENERIC = "❌ Произошла ошибка при обработке запроса. Пожалуйста, попробуй позже."
ERROR_NETWORK = "⏳ Соединение прервано. Повтори через несколько секунд."
ERROR_PERMISSION_DENIED = (
    "🔒 Это действие доступно только администратору семьи.\n"
    "Обратись к администратору своей семьи."
)
ERROR_RATE_LIMITED = "⏳ Подожди {wait_time} сек. Это защита от спама."
ERROR_DB_TEMPORARY = (
    "😔 Временная ошибка. Попробуй через минуту.\n"
    "Если проблема повторяется — напиши /help."
)

# Telegram message settings
TELEGRAM_MAX_MESSAGE_LENGTH = 4096
HTML_PARSE_MODE = "HTML"
TELEGRAM_MESSAGE_NOT_MODIFIED_ERROR_TEXT = "Message is not modified"

# Family Messages
FAMILY_NAME_MIN_LENGTH = 2
FAMILY_NAME_MAX_LENGTH = 100
INVITE_CODE_MIN_LENGTH = 6
INVITE_CODE_MAX_LENGTH = 16

MSG_FAMILY_NAME_TOO_SHORT = f"❌ Название семьи слишком короткое. Введи минимум {FAMILY_NAME_MIN_LENGTH} символа."
MSG_FAMILY_NAME_TOO_LONG = (
    f"❌ Название семьи слишком длинное. Максимум {FAMILY_NAME_MAX_LENGTH} символов."
)
MSG_INVITE_CODE_INVALID = f"❌ Некорректный код приглашения. Код должен содержать от {INVITE_CODE_MIN_LENGTH} до {INVITE_CODE_MAX_LENGTH} символов."
MSG_FAMILY_NOT_FOUND = (
    "❌ Семья с таким кодом приглашения не найдена.\n\n"
    "Проверь правильность кода и попробуй снова."
)
MSG_ALREADY_MEMBER = "ℹ️ Ты уже состоишь в семье <b>{family_name}</b>!"

# Welcome Messages
WELCOME_NEW_USER = (
    "👋 Привет, <b>{name}</b>!\n\n"
    "Добро пожаловать в <b>Family Finance Bot</b> — твой семейный "
    "финансовый помощник! 💰\n\n"
    "🔹 <b>Что я умею:</b>\n"
    "• 👨‍👩‍👧‍👦 Совместный учёт для всей семьи\n"
    "• 💵 Учёт расходов и доходов\n"
    "• 🏷️ Категории (свои + стандартные)\n"
    "• ⚡ Быстрые расходы — шаблоны\n"
    "• 📸 Сканирование чеков и скриншотов\n"
    "• 🔍 Поиск расходов\n"
    "• 📊 Детальная аналитика и отчёты\n"
    "• 📅 Автоматические месячные сводки\n"
    "• 📄 Экспорт в HTML\n\n"
)

WELCOME_RETURNING_USER = (
    "С возвращением, <b>{name}</b>! 👋\n\n"
    "Рад снова видеть тебя в <b>Family Finance Bot</b>! 💰\n\n"
)

MSG_WITH_FAMILIES = "👨‍👩‍👧‍👦 <b>Твои семьи:</b>\n" "{families_list}" "\n"

MSG_QUICK_ACTIONS_FOOTER = (
    "✨ <b>Быстрые действия:</b>\n" "Используй кнопки ниже для быстрого доступа 👇"
)

MSG_WITHOUT_FAMILIES = (
    "🏠 <b>Для начала работы тебе нужно:</b>\n"
    "• Создать свою семью, или\n"
    "• Присоединиться к существующей семье\n\n"
    "Выбери действие ниже 👇"
)

AUTO_FAMILY_NAME = "Мои финансы"

WELCOME_NEW_USER_WITH_FAMILY = (
    "👋 Привет, <b>{name}</b>! Я помогу вести бюджет.\n\n"
    "Просто напиши расход — например:\n"
    "<code>500 кофе</code>\n"
    "<code>такси 350</code>\n\n"
    "Или нажми кнопку ниже 👇"
)

MSG_FIRST_EXPENSE_CTA = "✨ Записать первый расход"

MSG_FIRST_EXPENSE_CELEBRATION = (
    "🎉 <b>Отлично! Первый расход записан!</b>\n\n"
    "{expense_details}\n\n"
    "💡 <b>Совет:</b> Добавь доход, чтобы увидеть баланс!\n"
    "Напиши: <code>+50000 зарплата</code>"
)

MSG_FIRST_EXPENSE_CELEBRATION_TEXT = (
    "🎉 <b>Первый расход записан!</b>\n\n"
    "{expense_line}\n\n"
    "💡 <b>Совет:</b> Добавь доход, чтобы увидеть баланс!\n"
    "Напиши: <code>+50000 зарплата</code>"
)

MSG_TEXT_EXPENSE_TIP = (
    "\n\n💡 <b>Совет:</b> можно просто написать «500 кофе» в чат, без кнопок!"
)

MSG_TEXT_EXPENSE_DISCOVERY = (
    "\n\n💡 <b>Совет:</b> В следующий раз просто напиши в чат:\n"
    "<code>500 кофе</code>\n"
    "Это быстрее, чем кнопки! ⚡"
)

# ============================================================================
# Settings Mappings
# ============================================================================

CURRENCY_MAPPING: Dict[str, str] = {
    "currency_rub": "₽",
    "currency_usd": "$",
    "currency_eur": "€",
    "currency_uah": "₴",
}

TIMEZONE_MAPPING: Dict[str, str] = {
    "tz_europe_moscow": "Europe/Moscow",
    "tz_asia_yekaterinburg": "Asia/Yekaterinburg",
    "tz_asia_novosibirsk": "Asia/Novosibirsk",
    "tz_asia_vladivostok": "Asia/Vladivostok",
    "tz_europe_kiev": "Europe/Kiev",
    "tz_asia_almaty": "Asia/Almaty",
}

DATE_FORMAT_MAPPING: Dict[str, str] = {
    "date_format_dmy": "DD.MM.YYYY",
    "date_format_mdy": "MM/DD/YYYY",
    "date_format_ymd": "YYYY-MM-DD",
}

TIME_MAPPING: Dict[str, str] = {
    "summary_time_08": "08:00",
    "summary_time_10": "10:00",
    "summary_time_12": "12:00",
    "summary_time_18": "18:00",
}

# ============================================================================
# Validation Limits
# ============================================================================

MAX_AMOUNT = "999999999.99"
MAX_AMOUNT_DECIMAL = Decimal(MAX_AMOUNT)
MSG_INVALID_AMOUNT = f"❌ Неверная сумма. Введи положительное число до {MAX_AMOUNT}"
MSG_INVALID_FORMAT = "❌ Неверный формат. Введи число (например: 5000 или 5000.50)"
AMOUNT_CONFIRM_THRESHOLD = Decimal("10000")
MSG_CONFIRM_LARGE_AMOUNT = (
    "⚠️ <b>Крупная сумма</b>\n\n" "Ты вводишь <b>{amount}</b>.\n" "Всё верно?"
)

# ============================================================================
# Premium System
# ============================================================================

FREE_TIER_MAX_TRANSACTIONS = 50
FREE_TIER_MAX_FAMILIES = 1
FREE_TIER_MAX_CUSTOM_CATEGORIES = 5
PREMIUM_STARS_PRICE = 1000

MSG_PREMIUM_UPGRADE = (
    "⭐ <b>Разблокируй Premium</b>\n\n"
    "Достигнут лимит бесплатного плана.\n\n"
    "Premium включает:\n"
    "• ♾️ Безлимитные транзакции\n"
    "• 👨‍👩‍👧‍👦 Неограниченное количество семей\n"
    "• 🏷️ Неограниченные пользовательские категории\n"
    "• 📊 Полная история статистики\n"
    "• 📸 Сканирование чеков\n"
    "• 📱 Разбор SMS (скоро)\n\n"
    "Стоимость: <b>{price} ⭐ Stars</b> — единоразовая покупка"
)

MSG_TRANSACTION_LIMIT = (
    "📊 Использовано <b>{count}/{limit}</b> транзакций в этом месяце.\n\n"
)

MSG_FAMILY_LIMIT = (
    "👨‍👩‍👧‍👦 Ты уже состоишь в <b>{count}</b> семье. "
    "Бесплатный план поддерживает максимум <b>{limit}</b>.\n\n"
)

MSG_CATEGORY_LIMIT = (
    "🏷️ У этой семьи уже <b>{count}/{limit}</b> пользовательских категорий.\n\n"
)

MSG_STATS_PREMIUM_ONLY = (
    "📊 Просмотр статистики за прошлые месяцы доступен в Premium.\n\n"
)

MSG_PREMIUM_ACTIVATED = (
    "🎉 <b>Premium активирован!</b>\n\n"
    "Теперь тебе доступны все функции без ограничений.\n"
    "Спасибо за поддержку! ❤️"
)

MSG_PREMIUM_ALREADY_ACTIVE = "✅ У тебя уже активирован Premium!"

MSG_PREMIUM_REQUIRED = "⭐ Эта функция доступна только для Premium-пользователей.\n\n"

# ============================================================================
# Screenshot Scanning
# ============================================================================

SCAN_DAILY_LIMIT = 10

MSG_SCAN_SEND_PHOTO = (
    "📸 <b>Сканирование чека</b>\n\n"
    "Отправь фото чека или скриншот банковского приложения.\n\n"
    "Я распознаю все суммы и предложу добавить каждую отдельно."
)

MSG_SCAN_PROCESSING = "⏳ Анализирую изображение..."

MSG_SCAN_FOUND_ITEMS = (
    "📸 <b>Результат сканирования</b>\n\n"
    "Найдено сумм: <b>{count}</b>\n\n"
    "{items_preview}"
)

MSG_SCAN_ITEM = (
    "💰 <b>Сумма {current}/{total}</b>\n\n"
    "Сумма: <b>{amount}</b>\n"
    "{description_line}"
    "\nВыбери действие:"
)

MSG_SCAN_DESCRIPTION_LINE = "📝 Описание: {description}\n"

MSG_SCAN_ENTER_DESCRIPTION = (
    "📝 <b>Описание расхода</b>\n\n"
    "💰 Сумма: <b>{amount}</b>\n"
    "🏷️ Категория: {category}\n\n"
    "Введи описание или нажми кнопку ниже:"
)

MSG_SCAN_NO_AMOUNTS = (
    "❌ Не удалось найти суммы на изображении.\n\n"
    "Попробуй отправить более чёткое фото."
)

MSG_SCAN_DAILY_LIMIT = (
    "📸 Использовано <b>{count}/{limit}</b> сканирований сегодня.\n\n"
    "Лимит обновится завтра."
)

MSG_SCAN_SAVED = "✅ Сохранено: <b>{amount}</b> → {category}"

MSG_SCAN_SUMMARY = (
    "📊 <b>Сканирование завершено!</b>\n\n"
    "Найдено: <b>{total}</b>\n"
    "Сохранено: <b>{saved}</b>\n"
    "Пропущено: <b>{skipped}</b>"
)

# ============================================================================
# Text Expense Parsing — Category Keywords
# ============================================================================

CATEGORY_KEYWORDS: Dict[str, list[str]] = {
    "Продукты": [
        "кофе",
        "кафе",
        "ресторан",
        "обед",
        "завтрак",
        "ужин",
        "продукты",
        "магазин",
        "пятёрочка",
        "пятерочка",
        "перекрёсток",
        "перекресток",
        "ашан",
        "вкусвилл",
        "столовая",
        "еда",
        "пицца",
        "бургер",
        "суши",
        "фастфуд",
        "доставка еды",
        "супермаркет",
        "лента",
        "дикси",
        "мясо",
        "хлеб",
        "молоко",
        "макдоналдс",
    ],
    "Транспорт": [
        "такси",
        "метро",
        "автобус",
        "бензин",
        "парковка",
        "яндекс го",
        "убер",
        "каршеринг",
        "электричка",
        "поезд",
        "самолёт",
        "самолет",
        "билет на поезд",
        "проезд",
        "трамвай",
        "троллейбус",
    ],
    "Здоровье": [
        "аптека",
        "врач",
        "стоматолог",
        "клиника",
        "анализы",
        "лекарства",
        "больница",
        "медицина",
        "витамины",
        "линзы",
    ],
    "Развлечения": [
        "кино",
        "театр",
        "бар",
        "клуб",
        "концерт",
        "игра",
        "музей",
        "билет",
        "подписка",
        "netflix",
        "spotify",
        "кинотеатр",
    ],
    "Одежда": [
        "одежда",
        "обувь",
        "куртка",
        "джинсы",
        "футболка",
        "платье",
        "кроссовки",
        "сумка",
    ],
}

INCOME_CATEGORY_KEYWORDS: Dict[str, list[str]] = {
    "Зарплата": ["зарплата", "зп", "оклад", "аванс"],
    "Премия": ["премия", "бонус"],
    "Подарки": ["подарок", "подарки"],
    "Кэшбэк": ["кэшбэк", "кешбэк", "cashback", "возврат"],
}

MSG_TEXT_EXPENSE_SAVED = "✅ {icon} {category}: {amount} — {description}"
MSG_TEXT_EXPENSE_SAVED_NO_DESC = "✅ {icon} {category}: {amount}"
MSG_TEXT_INCOME_SAVED = "✅ Доход: {amount} — {description}"
MSG_TEXT_INCOME_SAVED_NO_DESC = "✅ Доход: {amount}"
MSG_TEXT_EXPENSE_SELECT_CATEGORY = (
    "💰 <b>Сумма:</b> {amount}\n"
    "📝 <b>Описание:</b> {description}\n\n"
    "Выбери категорию:"
)
MSG_TEXT_EXPENSE_SELECT_FAMILY = (
    "💰 <b>Сумма:</b> {amount}\n" "📝 <b>Описание:</b> {description}\n\n" "Выбери семью:"
)

# ============================================================================
# Deep Link Invitations
# ============================================================================

DAILY_SUMMARY_TIME_MAPPING: Dict[str, int] = {
    "daily_time_18": 18,
    "daily_time_20": 20,
    "daily_time_21": 21,
    "daily_time_22": 22,
}

MSG_DEEP_LINK_JOINED = (
    "🎉 Ты присоединился к семье <b>{family_name}</b>!\n\n"
    "Теперь ты можешь вести совместный бюджет."
)
MSG_DEEP_LINK_ALREADY_MEMBER = "ℹ️ Ты уже состоишь в семье <b>{family_name}</b>."
MSG_DEEP_LINK_INVALID = "❌ Ссылка приглашения недействительна или устарела."
MSG_FAMILY_MEMBER_JOINED_NOTIFICATION = (
    "👋 <b>{member_name}</b> присоединился к семье <b>{family_name}</b>!"
)

# Referral system
REFERRAL_BONUS_TRANSACTIONS = 20
MSG_REFERRAL_WELCOME = (
    "🎉 Ты здесь по приглашению!\n"
    "Тебе и пригласившему начислено <b>+{bonus} бонусных транзакций</b>."
)
MSG_REFERRAL_BONUS_GRANTED = (
    "🎁 Твой друг <b>{name}</b> присоединился по твоей ссылке!\n"
    "Тебе начислено <b>+{bonus} бонусных транзакций</b>."
)
MSG_REFERRAL_SELF = ""  # Silently ignore self-referral
MSG_SHARE_REFERRAL = (
    "📤 <b>Пригласи друга!</b>\n\n"
    "Отправь эту ссылку другу — вы оба получите <b>+{bonus} бонусных транзакций</b>:\n\n"
    "<code>{referral_link}</code>"
)

MSG_SHARE_INVITE = (
    "👨‍👩‍👧‍👦 Присоединяйся к семейному бюджету «{family_name}»!\n"
    "Будем вести расходы вместе 📊\n\n"
    "👉 {deep_link}"
)
MSG_SHARE_INVITE_SENT = (
    "📤 <b>Ссылка для приглашения</b>\n\n"
    "Отправь эту ссылку тому, кого хочешь пригласить:\n\n"
    "<code>{deep_link}</code>\n\n"
    "Или перешлите сообщение выше."
)
MSG_SHARE_INVITE_SELECT_FAMILY = (
    "📤 <b>Пригласить в семью</b>\n\n" "Выбери семью, в которую хочешь пригласить:"
)
MSG_SHARE_INVITE_NO_FAMILIES = "❌ Ты не состоишь ни в одной семье."

# ============================================================================
# Inline Mode
# ============================================================================

MSG_INLINE_EXPENSE_TITLE = "💸 Расход: {amount} — {description}"
MSG_INLINE_EXPENSE_TITLE_NO_DESC = "💸 Расход: {amount}"
MSG_INLINE_INCOME_TITLE = "💰 Доход: {amount} — {description}"
MSG_INLINE_INCOME_TITLE_NO_DESC = "💰 Доход: {amount}"
MSG_INLINE_EXPENSE_BODY = "✅ {icon} {category}: {amount} — {description}"
MSG_INLINE_EXPENSE_BODY_NO_DESC = "✅ {icon} {category}: {amount}"
MSG_INLINE_INCOME_BODY = "✅ Доход: {amount} — {description}"
MSG_INLINE_INCOME_BODY_NO_DESC = "✅ Доход: {amount}"
MSG_INLINE_DESCRIPTION = "Нажми, чтобы сохранить"
MSG_INLINE_NO_PARSE = "Введи сумму, например: 500 кофе"
MSG_INLINE_NOT_REGISTERED = "Ты не зарегистрирован. Открой бота и нажми /start"

# ============================================================================
# Savings Goals
# ============================================================================

MAX_GOALS_PER_FAMILY = 10
MAX_GOAL_NAME_LENGTH = 100

MSG_GOALS_TITLE = "🎯 <b>Цели накоплений</b>"
MSG_GOALS_EMPTY = "У тебя пока нет целей накоплений.\nСоздай первую! 🎯"
MSG_GOALS_NO_FAMILY = "Для целей нужна семья. Создай или присоединись к семье."
MSG_GOAL_CREATED = "✅ Цель «{name}» создана!\n🎯 {target} — вперёд к мечте!"
MSG_GOAL_DEPOSIT_SAVED = "✅ Внесено {amount} на цель «{name}»"
MSG_GOAL_COMPLETED = (
    "🎉 <b>Цель достигнута!</b>\n\n"
    "🎯 {name} — {amount}\n"
    "{bar}\n\n"
    "Поздравляем! 🥳 Цель «{name}» выполнена!"
)
MSG_GOAL_DELETED = "🗑 Цель «{name}» удалена."
MSG_GOAL_CONFIRM_DELETE = "Удалить цель «{name}»?\nВсе взносы тоже будут удалены."
MSG_GOAL_ENTER_NAME = "Введи название цели (например, «Отпуск»):"
MSG_GOAL_ENTER_AMOUNT = "Какая сумма нужна?"
MSG_GOAL_ENTER_DEADLINE = (
    "Установить дедлайн? Введи дату (ДД.ММ.ГГГГ) или нажми «Пропустить»."
)
MSG_GOAL_ENTER_DEPOSIT = "Сколько внести на цель «{name}»?"
MSG_GOAL_LIMIT_REACHED = "Максимум {limit} активных целей на семью."
MSG_GOAL_SELECT_FAMILY = "Выбери семью для целей:"
MSG_GOAL_EDIT_CHOOSE = "Что изменить в цели «{name}»?"
MSG_GOAL_NAME_TOO_LONG = "❌ Название слишком длинное. Максимум {max} символов."
MSG_GOAL_INVALID_DATE = "❌ Неверный формат даты. Введи дату в формате ДД.ММ.ГГГГ."
MSG_GOAL_DATE_IN_PAST = "❌ Дедлайн не может быть в прошлом."
MSG_GOAL_SHARE_CARD = (
    "🎯 Цель: {name}\n"
    "💰 {current} / {target} ({pct}%)\n"
    "{bar}\n"
    "{deadline_line}"
    "\n— Семейный бюджет 🏠"
)

# ============================================================================
# Budget Limits
# ============================================================================

MAX_BUDGET_LIMITS_PER_FAMILY = 20

MSG_BUDGETS_TITLE = "📊 <b>Лимиты расходов</b>"
MSG_BUDGETS_EMPTY = "Лимитов пока нет.\nУстанови лимит, чтобы контролировать расходы! 📊"
MSG_BUDGETS_NO_FAMILY = "Для лимитов нужна семья. Создай или присоединись к семье."
MSG_BUDGET_CREATED = "✅ Лимит {limit} на «{category}» установлен!"
MSG_BUDGET_UPDATED = "✅ Лимит на «{category}» обновлён: {limit}"
MSG_BUDGET_DELETED = "🗑 Лимит на «{category}» удалён."
MSG_BUDGET_CONFIRM_DELETE = "Удалить лимит на «{category}»?"
MSG_BUDGET_SELECT_FAMILY = "Выбери семью для лимитов:"
MSG_BUDGET_SELECT_CATEGORY = "Выбери категорию расходов:"
MSG_BUDGET_ENTER_AMOUNT = "Введи месячный лимит для «{category}»:"
MSG_BUDGET_ENTER_NEW_AMOUNT = "Введи новый лимит для «{category}»:"
MSG_BUDGET_NO_CATEGORIES = "Нет доступных категорий для лимита."
MSG_BUDGET_LIMIT_REACHED = "Максимум {limit} лимитов на семью."
MSG_BUDGET_80_NOTIFICATION = (
    "⚠️ <b>Лимит почти исчерпан</b>\n\n"
    "{icon} {category}: {spent} / {limit} ({pct}%)\n"
    "Осталось: {remaining}"
)
MSG_BUDGET_100_NOTIFICATION = (
    "🚫 <b>Лимит превышен!</b>\n\n"
    "{icon} {category}: {spent} / {limit} ({pct}%)\n"
    "Превышение: {overspent}"
)

# ============================================================================
# Recurring Transactions
# ============================================================================

MAX_RECURRING_PER_FAMILY = 20
MAX_DAY_OF_MONTH = 28

MSG_RECURRING_TITLE = "🔄 <b>Автоплатежи</b>"
MSG_RECURRING_EMPTY = "Автоплатежей пока нет.\nДобавь подписки и регулярные платежи! 🔄"
MSG_RECURRING_NO_FAMILY = (
    "Для автоплатежей нужна семья. Создай или присоединись к семье."
)
MSG_RECURRING_CREATED = "✅ Автоплатёж создан: {amount} → {category} (каждый {day}-й)"
MSG_RECURRING_DELETED = "🗑 Автоплатёж «{description}» удалён."
MSG_RECURRING_PAUSED = "⏸ Автоплатёж «{description}» приостановлен."
MSG_RECURRING_RESUMED = "▶️ Автоплатёж «{description}» возобновлён."
MSG_RECURRING_EXECUTED = "🔄 Автоматически записано: {icon} {category}: {amount}"
MSG_RECURRING_EXECUTED_DESC = (
    "🔄 Автоматически записано: {icon} {category}: {amount} — {description}"
)
MSG_RECURRING_SELECT_TYPE = "Что записывать автоматически?"
MSG_RECURRING_SELECT_CATEGORY = "Выбери категорию:"
MSG_RECURRING_ENTER_AMOUNT = "Введи сумму:"
MSG_RECURRING_ENTER_DESCRIPTION = "Введи описание (или нажми «Пропустить»):"
MSG_RECURRING_SELECT_DAY = "В какой день месяца записывать? (1–28)"
MSG_RECURRING_CONFIRM_DELETE = "Удалить автоплатёж «{description}»?"
MSG_RECURRING_LIMIT_REACHED = "Максимум {limit} автоплатежей на семью."
MSG_RECURRING_SELECT_FAMILY = "Выбери семью для автоплатежей:"
MSG_RECURRING_EDIT_CHOOSE = "Что изменить в «{description}»?"
MSG_RECURRING_UPDATED = "✅ Автоплатёж обновлён."
MSG_RECURRING_INVALID_DAY = "❌ Введи число от 1 до 28."

# ============================================================================
# Feedback
# ============================================================================

FEEDBACK_TRIGGER_10TH_EXPENSE = "10th_expense"
FEEDBACK_TRIGGER_GOAL_COMPLETED = "goal_completed"
FEEDBACK_TRIGGER_BUDGET_ALERT = "budget_alert"
FEEDBACK_TRIGGER_FIRST_SCAN = "first_scan"

FEEDBACK_COMPLAINT_SLOW = "slow"
FEEDBACK_COMPLAINT_CONFUSING = "confusing"
FEEDBACK_COMPLAINT_WRONG = "wrong"
FEEDBACK_COMPLAINT_OTHER = "other"

FEEDBACK_COMPLAINT_LABELS = {
    FEEDBACK_COMPLAINT_SLOW: "🐌 Медленно",
    FEEDBACK_COMPLAINT_CONFUSING: "😕 Непонятно",
    FEEDBACK_COMPLAINT_WRONG: "❌ Ошибка",
    FEEDBACK_COMPLAINT_OTHER: "💬 Другое",
}

MSG_FEEDBACK_THANKS_POSITIVE = "Спасибо! 😊"
MSG_FEEDBACK_POSITIVE_ASK_COMMENT = (
    "Спасибо! 😊 Что мы могли бы улучшить, добавить или изменить?"
)
MSG_FEEDBACK_SELECT_COMPLAINT = "Что именно не понравилось?"
MSG_FEEDBACK_WANT_COMMENT = "Спасибо за отзыв! Хочешь написать подробнее?"
MSG_FEEDBACK_ASK_COMMENT = "Напиши, что можно улучшить, добавить или изменить:"
MSG_FEEDBACK_THANKS_NEGATIVE = "Спасибо за отзыв! Мы учтём это."
MSG_FEEDBACK_COMMENT_SAVED = "Спасибо! Мы обязательно это рассмотрим. 🙏"
MSG_FEEDBACK_WRITE_BUTTON = "✏️ Написать"
MSG_FEEDBACK_NO_THANKS = "Нет, спасибо"
MSG_FEEDBACK_10TH_EXPENSE = "\n\n💬 Тебе нравится бот? Оцени!"
MSG_FEEDBACK_BUDGET_ALERT = "💬 Полезно ли оповещение о лимите? Оцени!"

# --- Shareable summary cards ---
MSG_SHARE_CARD_BUTTON = "📤 Поделиться карточкой"
MSG_SHARE_CARD_LOADING = "⏳ Готовлю карточку..."
MSG_SHARE_CARD_CAPTION = (
    "📤 <b>Твоя карточка готова!</b>\n\n"
    "Сохрани картинку и поделись ей в историях — "
    "друзья смогут отсканировать QR и тоже начать вести бюджет."
)
MSG_SHARE_CARD_NO_DATA = (
    "❌ Нет данных для карточки за выбранный период.\n\n"
    "Возвращаюсь к статистике..."
)
MSG_SHARE_CARD_ERROR = (
    "❌ <b>Не получилось создать карточку</b>\n\n"
    "Попробуй позже. Возвращаюсь к статистике..."
)
MSG_MONTHLY_CARD_CAPTION = (
    "📤 Карточка месяца — поделись ей в историях!"
)
