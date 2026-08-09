"""Regression tests for the statistics period-selection flow.

Covers the free-user period filter in ``stats_select_period_type``, which used to
unpack ``(year, month, count)`` / ``(year, count)`` while
``crud.get_available_periods`` returns ``(year, month)`` tuples and plain ``int``
years -- crashing every non-premium user who opened statistics.
"""

from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from bot.database import crud
from bot.database.models import (
    Category,
    Expense,
    Family,
    FamilyMember,
    Income,
    RoleEnum,
    User,
)
from bot.handlers import statistics
from bot.handlers.statistics import (
    ConversationState,
    StatsType,
    stats_select_period_type,
)


# ---------------------------------------------------------------------------
# Contract: what crud.get_available_periods actually returns
# ---------------------------------------------------------------------------


async def test_get_available_periods_shape(test_session):
    """months are (year, month) 2-tuples and years are plain ints."""
    user = User(telegram_id=999100001, name="Periods Shape")
    family = Family(name="Periods Family", invite_code="PERSHP01")
    category = Category(name="Periods Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    test_session.add(
        FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    )
    test_session.add(
        Expense(
            user_id=user.id,
            family_id=family.id,
            category_id=category.id,
            amount=Decimal("10.00"),
            date=datetime(2026, 3, 15),
        )
    )
    test_session.add(
        Income(
            user_id=user.id,
            family_id=family.id,
            category_id=category.id,
            amount=Decimal("20.00"),
            date=datetime(2026, 4, 20),
        )
    )
    await test_session.commit()

    periods = await crud.get_available_periods(test_session, user.id, is_family=False)

    assert periods["months"] == [(2026, 3), (2026, 4)]
    assert periods["years"] == [2026]


# ---------------------------------------------------------------------------
# Handler: the free-user filter must consume that exact shape
# ---------------------------------------------------------------------------


def _make_update_context(callback_data: str):
    query = MagicMock()
    query.data = callback_data
    query.answer = AsyncMock()
    query.edit_message_text = AsyncMock()

    update = MagicMock()
    update.callback_query = query

    context = MagicMock()
    context.user_data = {
        "user_id": 15,
        "stats_type": StatsType.PERSONAL,
        "stats_family_id": 17,
        "nav_history": ["statistics", "stats_select_period_type"],
    }
    return update, context


def _patch_db(monkeypatch, periods, is_premium):
    async def fake_handle_db_operation(operation, error_message: str):
        if "periods" in error_message:
            return {k: list(v) for k, v in periods.items()}
        return is_premium

    monkeypatch.setattr(statistics, "handle_db_operation", fake_handle_db_operation)
    monkeypatch.setattr(statistics, "get_user_id", AsyncMock(return_value=15))


def _button_callbacks(markup):
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


@pytest.mark.parametrize("is_premium", [False, True])
async def test_select_month_period_type_lists_months(monkeypatch, is_premium):
    """Choosing "по месяцам" renders month buttons for free and premium users."""
    now = datetime.utcnow()
    periods = {
        "months": [(now.year - 1, 5), (now.year, now.month)],
        "years": [now.year - 1, now.year],
    }
    _patch_db(monkeypatch, periods, is_premium)
    update, context = _make_update_context("stats_period_type_month")

    state = await stats_select_period_type(update, context)

    assert state == ConversationState.SELECT_PERIOD
    update.callback_query.edit_message_text.assert_awaited_once()
    markup = update.callback_query.edit_message_text.await_args.kwargs["reply_markup"]
    callbacks = _button_callbacks(markup)

    assert f"stats_month_{now.year}_{now.month}" in callbacks
    # Free users only get the current month; premium keeps the history.
    assert (f"stats_month_{now.year - 1}_5" in callbacks) is is_premium


@pytest.mark.parametrize("is_premium", [False, True])
async def test_select_year_period_type_lists_years(monkeypatch, is_premium):
    """Choosing "по годам" renders year buttons for free and premium users."""
    now = datetime.utcnow()
    periods = {
        "months": [(now.year - 1, 5), (now.year, now.month)],
        "years": [now.year - 1, now.year],
    }
    _patch_db(monkeypatch, periods, is_premium)
    update, context = _make_update_context("stats_period_type_year")

    state = await stats_select_period_type(update, context)

    assert state == ConversationState.SELECT_PERIOD
    update.callback_query.edit_message_text.assert_awaited_once()
    markup = update.callback_query.edit_message_text.await_args.kwargs["reply_markup"]
    callbacks = _button_callbacks(markup)

    assert f"stats_year_{now.year}" in callbacks
    assert (f"stats_year_{now.year - 1}" in callbacks) is is_premium


async def test_free_user_without_current_period_gets_upgrade_offer(monkeypatch):
    """Free user whose only data is in past periods sees the upgrade offer."""
    now = datetime.utcnow()
    periods = {"months": [(now.year - 1, 5)], "years": [now.year - 1]}
    _patch_db(monkeypatch, periods, is_premium=False)
    update, context = _make_update_context("stats_period_type_month")

    from telegram.ext import ConversationHandler

    state = await stats_select_period_type(update, context)

    assert state == ConversationHandler.END
    update.callback_query.edit_message_text.assert_awaited_once()
    assert "Premium" in update.callback_query.edit_message_text.await_args.args[0]
