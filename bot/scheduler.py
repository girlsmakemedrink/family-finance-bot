"""Scheduler for sending monthly summaries and other periodic tasks."""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from telegram import Bot
from telegram.error import TelegramError

from bot.database import crud, get_db
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_RECURRING_EXECUTED,
    MSG_RECURRING_EXECUTED_DESC,
    TELEGRAM_MAX_MESSAGE_LENGTH,
)
from bot.utils.formatters import format_amount, format_month_year
from bot.utils.helpers import split_text_by_lines

logger = logging.getLogger(__name__)

INTER_PART_MESSAGE_DELAY_SECONDS = 0.1
SUMMARY_SEND_DELAY_SECONDS = 0.5
SCHEDULER_CHECK_INTERVAL_SECONDS = 3600
SCHEDULER_RETRY_INTERVAL_SECONDS = 60


async def send_long_message(
    bot: Bot, chat_id: int, text: str, parse_mode: str = HTML_PARSE_MODE
) -> None:
    """Send a message, splitting it into multiple messages if it exceeds Telegram's limit.

    Args:
        bot: Telegram bot instance
        chat_id: Chat ID to send to
        text: Message text
        parse_mode: Parse mode (default: HTML)
    """
    if len(text) <= TELEGRAM_MAX_MESSAGE_LENGTH:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode=parse_mode)
        return

    parts = split_text_by_lines(text, TELEGRAM_MAX_MESSAGE_LENGTH)

    # Send each part
    for part in parts:
        await bot.send_message(
            chat_id=chat_id, text=part.strip(), parse_mode=parse_mode
        )
        await asyncio.sleep(
            INTER_PART_MESSAGE_DELAY_SECONDS
        )  # Small delay between messages


async def send_monthly_summary(
    bot: Bot,
    user,
    summary_data: dict,
    month_name: str,
    family_name: Optional[str] = None,
    bot_username: Optional[str] = None,
) -> None:
    """Send monthly summary to user as HTML report file.

    Args:
        bot: Telegram bot instance
        user: User object
        summary_data: Dictionary with financial statistics (from get_period_financial_statistics)
        month_name: Name of the month (e.g., "Октябрь 2025")
        family_name: Name of the family (optional)
        bot_username: Bot username for deep links in the card (optional)
    """
    try:
        income_total = summary_data.get("income_total", Decimal("0"))
        expense_total = summary_data.get("expense_total", Decimal("0"))
        balance = summary_data.get("balance", income_total - expense_total)

        # If no income and no expenses, send only a simple text message
        if income_total == 0 and expense_total == 0:
            message = (
                f"📊 <b>Месячный отчет за {month_name}</b>\n\n"
                f"✨ В прошлом месяце не было операций!"
            )
            await bot.send_message(
                chat_id=user.telegram_id,
                text=message,
                parse_mode=HTML_PARSE_MODE,
            )
            logger.info(
                f"Sent monthly summary to user {user.id} ({user.telegram_id}) - no operations"
            )
            return

        # Generate and send HTML report
        from bot.utils.html_report_export import (
            export_monthly_report,
            generate_report_filename,
        )

        html_file = await export_monthly_report(
            family_name=family_name or "Семья",
            period_name=month_name,
            stats=summary_data,
        )

        filename = generate_report_filename(
            family_name=family_name or "monthly_report",
            period_name=month_name,
            is_personal=True,
        )

        # Build caption with income, expense and balance
        caption_lines = [f"📊 <b>Месячный отчет за {month_name}</b>\n"]

        if income_total > 0:
            caption_lines.append(f"📈 Доходы: {format_amount(income_total)}")
        if expense_total > 0:
            caption_lines.append(f"📉 Расходы: {format_amount(expense_total)}")

        balance_emoji = "💰" if balance >= 0 else "⚠️"
        caption_lines.append(f"{balance_emoji} Баланс: {format_amount(balance)}")
        caption_lines.append("\nОткрой файл в браузере для детального отчета")

        caption = "\n".join(caption_lines)

        await bot.send_document(
            chat_id=user.telegram_id,
            document=html_file,
            filename=filename,
            caption=caption,
            parse_mode=HTML_PARSE_MODE,
        )

        # Attach a shareable image card (best-effort; never block the report).
        try:
            from bot.utils.constants import MSG_MONTHLY_CARD_CAPTION
            from bot.utils.summary_card import generate_summary_card

            card = await asyncio.to_thread(
                generate_summary_card,
                family_name or "Семья",
                month_name,
                summary_data,
                bot_username or "",
            )
            await bot.send_photo(
                chat_id=user.telegram_id,
                photo=card,
                caption=MSG_MONTHLY_CARD_CAPTION,
                parse_mode=HTML_PARSE_MODE,
            )
        except Exception as card_err:
            logger.error(
                f"Failed to attach summary card for user {user.id}: {card_err}"
            )

        logger.info(
            f"Sent monthly summary HTML report to user {user.id} ({user.telegram_id})"
        )

    except TelegramError as e:
        logger.error(f"Failed to send monthly summary to user {user.id}: {e}")
    except Exception as e:
        logger.error(
            f"Error sending monthly summary to user {user.id}: {e}", exc_info=True
        )


async def check_and_send_monthly_summaries(bot: Bot) -> None:
    """Check if today is 1st day of month and send summaries to users."""
    now = datetime.utcnow()

    # Check if today is 1st day of month (UTC)
    if now.day != 1:
        logger.debug(
            f"Today is not 1st day of month (day={now.day}), skipping monthly summaries"
        )
        return

    logger.info("Today is 1st day of month, checking for monthly summaries to send")

    try:
        bot_username = (await bot.get_me()).username
    except Exception as e:
        logger.warning(f"Could not fetch bot username for summary cards: {e}")
        bot_username = None

    # Calculate previous month range
    first_day_of_current_month = now.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    last_day_of_previous_month = first_day_of_current_month - timedelta(days=1)
    first_day_of_previous_month = last_day_of_previous_month.replace(day=1)

    # Format month name
    month_name = format_month_year(
        last_day_of_previous_month.month, last_day_of_previous_month.year
    )

    current_hour = now.hour
    current_minute = now.minute
    current_time = f"{current_hour:02d}:{current_minute:02d}"

    logger.info(
        f"Processing monthly summaries for {month_name} "
        f"(period: {first_day_of_previous_month.date()} to {last_day_of_previous_month.date()})"
    )

    sent_count = 0
    error_count = 0

    async for session in get_db():
        try:
            # Get all users with monthly summary enabled
            from sqlalchemy import select
            from bot.database.models import User

            result = await session.execute(
                select(User).where(User.monthly_summary_enabled == True)  # noqa: E712
            )
            users = result.scalars().all()

            logger.info(f"Found {len(users)} users with monthly summary enabled")

            for user in users:
                # Check if already sent today
                if user.last_monthly_summary_sent:
                    last_sent_date = user.last_monthly_summary_sent.date()
                    today_date = now.date()
                    if last_sent_date == today_date:
                        logger.debug(
                            f"Skipping user {user.id}: "
                            f"already sent today ({last_sent_date})"
                        )
                        continue

                # Check if it's time to send (exact hour match)
                if user.monthly_summary_time:
                    target_hour = int(user.monthly_summary_time.split(":")[0])
                    if current_hour != target_hour:
                        logger.debug(
                            f"Skipping user {user.id}: current time {current_time}, "
                            f"target time {user.monthly_summary_time}"
                        )
                        continue

                # Get user's families
                families = await crud.get_user_families(session, user.id)

                if not families:
                    logger.debug(f"User {user.id} has no families, skipping")
                    continue

                # For each family, get summary for previous month (with income and expenses)
                for family in families:
                    try:
                        summary = await crud.get_period_financial_statistics(
                            session,
                            family.id,
                            start_date=first_day_of_previous_month,
                            end_date=last_day_of_previous_month,
                            is_family=True,
                        )

                        # Send summary with HTML report
                        await send_monthly_summary(
                            bot,
                            user,
                            summary,
                            month_name,
                            family.name,
                            bot_username=bot_username,
                        )

                        sent_count += 1

                        # Small delay to avoid rate limiting
                        await asyncio.sleep(SUMMARY_SEND_DELAY_SECONDS)

                    except Exception as e:
                        logger.error(
                            f"Error processing monthly summary for user {user.id}, "
                            f"family {family.id}: {e}"
                        )
                        error_count += 1

                # Commit once after all families for this user
                user.last_monthly_summary_sent = now
                await session.commit()

            logger.info(
                f"Monthly summaries processing complete: "
                f"sent={sent_count}, errors={error_count}"
            )

        except Exception as e:
            logger.error(
                f"Error in check_and_send_monthly_summaries: {e}", exc_info=True
            )


async def check_and_send_daily_digests(bot: Bot) -> None:
    """Check and send daily digests to eligible users."""
    now = datetime.utcnow()
    current_hour = now.hour
    today = now.date()

    logger.debug(f"Checking daily digests, current hour={current_hour}")

    async for session in get_db():
        try:
            from sqlalchemy import select

            from bot.database.models import User

            result = await session.execute(
                select(User).where(User.daily_summary_enabled == True)  # noqa: E712
            )
            users = result.scalars().all()

            logger.info(f"Found {len(users)} users with daily digest enabled")

            sent_count = 0
            for user in users:
                target_hour = user.daily_summary_time or 21
                if current_hour != target_hour:
                    continue
                try:
                    summary = await crud.get_user_daily_summary_data(
                        session, user.id, today
                    )

                    from bot.utils.formatters import format_daily_digest

                    message = format_daily_digest(
                        date=now,
                        expenses_by_category=summary["expenses_by_category"],
                        expense_total=summary["expense_total"],
                        income_total=summary["income_total"],
                        month_balance=summary["month_balance"],
                        currency=user.currency,
                    )
                    if message is None:
                        continue

                    await bot.send_message(
                        chat_id=user.telegram_id,
                        text=message,
                        parse_mode=HTML_PARSE_MODE,
                    )
                    sent_count += 1
                    await asyncio.sleep(SUMMARY_SEND_DELAY_SECONDS)
                except TelegramError as e:
                    logger.error(f"Failed to send daily digest to user {user.id}: {e}")
                except Exception as e:
                    logger.error(
                        f"Error processing daily digest for user {user.id}: {e}",
                        exc_info=True,
                    )

            logger.info(f"Daily digest: sent {sent_count} messages")
        except Exception as e:
            logger.error(f"Error in check_and_send_daily_digests: {e}", exc_info=True)


async def execute_single_recurring(session, rt, today, bot: Bot) -> bool:
    if rt.last_run_date == today:
        return False

    from bot.database.models import CategoryTypeEnum

    if rt.transaction_type == CategoryTypeEnum.EXPENSE:
        await crud.create_expense(
            session,
            user_id=rt.created_by_user_id,
            family_id=rt.family_id,
            category_id=rt.category_id,
            amount=float(rt.amount),
            description=rt.description,
        )
    else:
        await crud.create_income(
            session,
            user_id=rt.created_by_user_id,
            family_id=rt.family_id,
            category_id=rt.category_id,
            amount=float(rt.amount),
            description=rt.description,
        )

    from bot.database.crud import _advance_next_run_date

    rt.last_run_date = today
    rt.next_run_date = _advance_next_run_date(rt.next_run_date, rt.day_of_month)
    await session.flush()

    icon = rt.category.icon if rt.category else "📦"
    cat_name = rt.category.name if rt.category else "?"
    if rt.description:
        text = MSG_RECURRING_EXECUTED_DESC.format(
            icon=icon,
            category=cat_name,
            amount=format_amount(rt.amount),
            description=rt.description,
        )
    else:
        text = MSG_RECURRING_EXECUTED.format(
            icon=icon,
            category=cat_name,
            amount=format_amount(rt.amount),
        )

    try:
        await bot.send_message(
            chat_id=rt.created_by.telegram_id,
            text=text,
            parse_mode=HTML_PARSE_MODE,
        )
    except TelegramError as e:
        logger.warning(f"Failed to notify user {rt.created_by_user_id}: {e}")

    if rt.transaction_type == CategoryTypeEnum.EXPENSE:
        try:
            from bot.utils.budget_checker import check_budget_after_expense

            await check_budget_after_expense(bot, session, rt.family_id, rt.category_id)
        except Exception as e:
            logger.warning(f"Budget check failed for recurring {rt.id}: {e}")

    try:
        from bot.utils.analytics import EVENT_RECURRING_EXECUTED, track_event

        await track_event(
            session,
            user_id=rt.created_by_user_id,
            event_type=EVENT_RECURRING_EXECUTED,
        )
    except Exception:
        pass

    return True


async def check_and_execute_recurring_transactions(bot: Bot) -> None:
    from datetime import date as date_type

    today = date_type.today()
    logger.info(f"Checking recurring transactions for {today}")

    async for session in get_db():
        try:
            due = await crud.get_due_recurring_transactions(session, today)
            logger.info(f"Found {len(due)} due recurring transactions")

            executed = 0
            for rt in due:
                try:
                    result = await execute_single_recurring(session, rt, today, bot)
                    if result:
                        executed += 1
                except Exception as e:
                    logger.error(f"Error executing recurring {rt.id}: {e}")

            await session.commit()
            logger.info(f"Recurring transactions: executed {executed}/{len(due)}")
        except Exception as e:
            logger.error(
                f"Error in check_and_execute_recurring_transactions: {e}",
                exc_info=True,
            )


async def run_scheduler(bot: Bot) -> None:
    """Run the scheduler loop.

    Checks every hour if monthly summaries need to be sent.

    Args:
        bot: Telegram bot instance
    """
    logger.info("Scheduler started")

    while True:
        try:
            await check_and_send_monthly_summaries(bot)
            await check_and_send_daily_digests(bot)
            await check_and_execute_recurring_transactions(bot)

            await asyncio.sleep(SCHEDULER_CHECK_INTERVAL_SECONDS)

        except Exception as e:
            logger.error(f"Error in scheduler loop: {e}", exc_info=True)
            await asyncio.sleep(SCHEDULER_RETRY_INTERVAL_SECONDS)


async def start_scheduler(bot: Bot) -> asyncio.Task:
    """Start the scheduler in background.

    Args:
        bot: Telegram bot instance

    Returns:
        Asyncio task for the scheduler
    """
    task = asyncio.create_task(run_scheduler(bot))
    logger.info("Scheduler task created")
    return task
