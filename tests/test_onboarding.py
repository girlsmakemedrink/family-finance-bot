"""Tests for frictionless onboarding — auto-family creation on /start."""
from unittest.mock import MagicMock
from bot.database import crud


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
