import logging
from datetime import datetime
from decimal import Decimal

from telegram import Bot
from telegram.error import TelegramError

from bot.database import crud
from bot.utils.analytics import (
    EVENT_BUDGET_80_TRIGGERED,
    EVENT_BUDGET_100_TRIGGERED,
    track_event,
)
from bot.utils.constants import (
    FEEDBACK_TRIGGER_BUDGET_ALERT,
    HTML_PARSE_MODE,
    MSG_BUDGET_80_NOTIFICATION,
    MSG_BUDGET_100_NOTIFICATION,
    MSG_FEEDBACK_BUDGET_ALERT,
)
from bot.utils.feedback import build_feedback_keyboard, should_show_feedback
from bot.utils.formatters import format_amount

logger = logging.getLogger(__name__)


async def check_budget_after_expense(
    bot: Bot,
    session,
    family_id: int,
    category_id: int,
) -> None:
    limit = await crud.get_budget_limit_for_category(session, family_id, category_id)
    if not limit:
        return

    total = await crud.get_category_month_total(session, family_id, category_id)
    if limit.monthly_limit <= 0:
        return

    pct = int(total / limit.monthly_limit * 100)
    year_month = datetime.utcnow().strftime("%Y-%m")
    icon = limit.category.icon if limit.category else "📦"
    cat_name = limit.category.name if limit.category else "?"

    thresholds = []
    if pct >= 100 and limit.notify_at_100:
        thresholds.append(100)
    elif pct >= 80 and limit.notify_at_80:
        thresholds.append(80)

    if not thresholds:
        return

    for threshold in thresholds:
        already_sent = await crud.has_budget_notification_been_sent(
            session, limit.id, year_month, threshold
        )
        if already_sent:
            continue

        if threshold == 80:
            remaining = limit.monthly_limit - total
            text = MSG_BUDGET_80_NOTIFICATION.format(
                icon=icon,
                category=cat_name,
                spent=format_amount(total),
                limit=format_amount(limit.monthly_limit),
                pct=pct,
                remaining=format_amount(max(remaining, Decimal("0"))),
            )
            event_type = EVENT_BUDGET_80_TRIGGERED
        else:
            overspent = total - limit.monthly_limit
            text = MSG_BUDGET_100_NOTIFICATION.format(
                icon=icon,
                category=cat_name,
                spent=format_amount(total),
                limit=format_amount(limit.monthly_limit),
                pct=pct,
                overspent=format_amount(max(overspent, Decimal("0"))),
            )
            event_type = EVENT_BUDGET_100_TRIGGERED

        members = await crud.get_family_members(session, family_id)
        for user, _fm in members:
            try:
                await bot.send_message(
                    chat_id=user.telegram_id, text=text, parse_mode=HTML_PARSE_MODE
                )
                await crud.record_budget_notification(
                    session, limit.id, user.id, year_month, threshold, total
                )
                await track_event(session, user_id=user.id, event_type=event_type)

                if await should_show_feedback(
                    session, user.id, FEEDBACK_TRIGGER_BUDGET_ALERT
                ):
                    fb_keyboard = build_feedback_keyboard(FEEDBACK_TRIGGER_BUDGET_ALERT)
                    await bot.send_message(
                        chat_id=user.telegram_id,
                        text=MSG_FEEDBACK_BUDGET_ALERT,
                        parse_mode=HTML_PARSE_MODE,
                        reply_markup=fb_keyboard,
                    )
            except TelegramError:
                logger.warning("Failed to send budget notification to user %s", user.id)
            except Exception:
                logger.exception(
                    "Error sending budget notification to user %s", user.id
                )
