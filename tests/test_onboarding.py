"""Tests for frictionless onboarding — auto-family creation on /start."""
import json
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import select

from bot.database import crud
from bot.database.models import AnalyticsEvent
from bot.utils.analytics import EVENT_FAMILY_CREATED
from bot.utils.constants import (
    MSG_FIRST_EXPENSE_CELEBRATION,
    MSG_FIRST_EXPENSE_CELEBRATION_TEXT,
)


async def _get_family_created_event(session):
    result = await session.execute(
        select(AnalyticsEvent).where(AnalyticsEvent.event_type == EVENT_FAMILY_CREATED)
    )
    return result.scalar_one()


class TestFamilyCreatedAnalytics:
    async def test_auto_family_creation_tracks_event(self, test_session, mock_settings):
        from bot.handlers.start import _get_or_create_user_with_family

        user, is_new, family = await _get_or_create_user_with_family(
            test_session,
            telegram_id=555444333,
            full_name="Авто Юзер",
            username="autouser",
        )

        event = await _get_family_created_event(test_session)
        assert event.user_id == user.id
        data = json.loads(event.metadata_json)
        assert data["family_id"] == family.id
        assert data["via"] == "auto"

    async def test_existing_user_no_family_created_event(
        self, test_session, test_user, mock_settings
    ):
        from bot.handlers.start import _get_or_create_user_with_family

        await _get_or_create_user_with_family(
            test_session,
            telegram_id=test_user.telegram_id,
            full_name=test_user.name,
            username=test_user.username,
        )

        result = await test_session.execute(
            select(AnalyticsEvent).where(
                AnalyticsEvent.event_type == EVENT_FAMILY_CREATED
            )
        )
        assert result.first() is None

    async def test_manual_family_creation_tracks_event(
        self, test_session, test_user, mock_settings
    ):
        from bot.handlers.family import _create_family_in_db

        family = await _create_family_in_db(test_session, "Семья Тест", test_user.id)

        event = await _get_family_created_event(test_session)
        assert event.user_id == test_user.id
        data = json.loads(event.metadata_json)
        assert data["family_id"] == family.id
        assert data["via"] == "manual"


class TestAutoFamilyCreation:
    async def test_new_user_gets_auto_family(self, test_session, mock_settings):
        from bot.handlers.start import _get_or_create_user_with_family

        user, is_new, family = await _get_or_create_user_with_family(
            test_session,
            telegram_id=999888777,
            full_name="Новый Юзер",
            username="newuser",
        )
        assert is_new is True
        assert user is not None
        families = await crud.get_user_families(test_session, user.id)
        assert len(families) == 1
        assert families[0].name == "Мои финансы"
        is_admin = await crud.is_family_admin(test_session, user.id, families[0].id)
        assert is_admin is True

    async def test_existing_user_no_duplicate_family(
        self, test_session, test_user, mock_settings
    ):
        from bot.handlers.start import _get_or_create_user_with_family

        user, is_new, family = await _get_or_create_user_with_family(
            test_session,
            telegram_id=test_user.telegram_id,
            full_name=test_user.name,
            username=test_user.username,
        )
        assert is_new is False
        assert family is None


class TestTextExpenseTip:
    def test_should_show_tip_first_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip

        context = MagicMock()
        context.user_data = {}
        assert should_show_text_expense_tip(context) is True

    def test_should_show_tip_second_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip

        context = MagicMock()
        context.user_data = {"tips_shown": 1}
        assert should_show_text_expense_tip(context) is True

    def test_should_show_tip_third_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip

        context = MagicMock()
        context.user_data = {"tips_shown": 2}
        assert should_show_text_expense_tip(context) is True

    def test_should_not_show_tip_fourth_time(self):
        from bot.handlers.expenses import should_show_text_expense_tip

        context = MagicMock()
        context.user_data = {"tips_shown": 3}
        assert should_show_text_expense_tip(context) is False

    def test_increment_tip_counter(self):
        from bot.handlers.expenses import increment_tip_counter

        context = MagicMock()
        context.user_data = {}
        increment_tip_counter(context)
        assert context.user_data["tips_shown"] == 1

    def test_increment_tip_counter_existing(self):
        from bot.handlers.expenses import increment_tip_counter

        context = MagicMock()
        context.user_data = {"tips_shown": 2}
        increment_tip_counter(context)
        assert context.user_data["tips_shown"] == 3


class TestNewUserOnboardingBalance:
    @patch(
        "bot.handlers.start.crud.get_user_expense_count",
        new_callable=AsyncMock,
        return_value=0,
    )
    async def test_new_user_no_balance_block(self, mock_count):
        from bot.handlers.start import _should_show_balance_block

        assert await _should_show_balance_block(AsyncMock(), 1) is False

    @patch(
        "bot.handlers.start.crud.get_user_expense_count",
        new_callable=AsyncMock,
        return_value=1,
    )
    async def test_returning_user_sees_balance_block(self, mock_count):
        from bot.handlers.start import _should_show_balance_block

        assert await _should_show_balance_block(AsyncMock(), 1) is True


class TestFirstExpenseCelebration:
    def test_celebration_message_contains_celebration(self):
        result = MSG_FIRST_EXPENSE_CELEBRATION.format(
            expense_details="📝 кофе\n💰 500 ₽\n🏷 Продукты"
        )
        assert "🎉" in result
        assert "Первый расход" in result
        assert "+50000 зарплата" in result
        assert "кофе" in result


class TestFirstExpenseCelebrationText:
    def test_text_celebration_message_format(self):
        result = MSG_FIRST_EXPENSE_CELEBRATION_TEXT.format(
            expense_line="✅ ☕ Продукты: 500 ₽ — кофе"
        )
        assert "🎉" in result
        assert "Первый расход" in result
        assert "+50000 зарплата" in result
        assert "Продукты" in result


class TestOnboardingFlow:
    async def test_new_user_has_zero_expenses(self, test_session, test_user):
        count = await crud.get_user_expense_count(test_session, test_user.id)
        assert count == 0

    async def test_after_first_expense_count_is_one(
        self, test_session, test_user, test_family, test_category
    ):
        await crud.create_expense(
            test_session,
            test_user.id,
            test_family.id,
            test_category.id,
            Decimal("500"),
            description="кофе",
        )
        count = await crud.get_user_expense_count(test_session, test_user.id)
        assert count == 1

    async def test_after_second_expense_count_is_two(
        self, test_session, test_user, test_family, test_category
    ):
        await crud.create_expense(
            test_session,
            test_user.id,
            test_family.id,
            test_category.id,
            Decimal("500"),
        )
        await crud.create_expense(
            test_session,
            test_user.id,
            test_family.id,
            test_category.id,
            Decimal("300"),
        )
        count = await crud.get_user_expense_count(test_session, test_user.id)
        assert count == 2
