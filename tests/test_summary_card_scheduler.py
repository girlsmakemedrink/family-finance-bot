"""Tests for attaching a summary card to the monthly summary."""

import asyncio
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import scheduler


def _user():
    return SimpleNamespace(id=1, telegram_id=555)


def _stats(expense_total, income_total):
    et, it = Decimal(str(expense_total)), Decimal(str(income_total))
    return {
        "expense_total": et,
        "income_total": it,
        "balance": it - et,
        "expense_by_category": [{"category_name": "Кофе", "amount": et}],
    }


def _bot():
    return SimpleNamespace(
        send_document=AsyncMock(),
        send_message=AsyncMock(),
        send_photo=AsyncMock(),
    )


def test_monthly_summary_attaches_card_when_expenses_exist():
    bot = _bot()
    with patch(
        "bot.utils.html_report_export.export_monthly_report",
        AsyncMock(return_value=b"<html/>"),
    ), patch(
        "bot.utils.html_report_export.generate_report_filename", return_value="r.html"
    ):
        asyncio.run(
            scheduler.send_monthly_summary(
                bot,
                _user(),
                _stats(500, 1000),
                "Май 2026",
                family_name="Семья",
                bot_username="familyfinancebot",
            )
        )
    assert bot.send_photo.await_count == 1


def test_monthly_summary_skips_card_when_no_expenses():
    bot = _bot()
    asyncio.run(
        scheduler.send_monthly_summary(
            bot,
            _user(),
            _stats(0, 0),
            "Май 2026",
            family_name="Семья",
            bot_username="familyfinancebot",
        )
    )
    # no operations -> plain text only, no photo
    assert bot.send_photo.await_count == 0


def test_monthly_summary_survives_card_error():
    bot = _bot()
    with patch(
        "bot.utils.html_report_export.export_monthly_report",
        AsyncMock(return_value=b"<html/>"),
    ), patch(
        "bot.utils.html_report_export.generate_report_filename", return_value="r.html"
    ), patch(
        "bot.utils.summary_card.generate_summary_card", side_effect=RuntimeError("boom")
    ):
        asyncio.run(
            scheduler.send_monthly_summary(
                bot,
                _user(),
                _stats(500, 1000),
                "Май 2026",
                family_name="Семья",
                bot_username="familyfinancebot",
            )
        )
    # report still delivered despite card failure
    assert bot.send_document.await_count == 1
