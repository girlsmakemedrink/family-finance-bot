"""Tests for deep link family invitation flow."""
from unittest.mock import AsyncMock, MagicMock

from bot.database import crud


class TestDeepLinkJoin:
    async def test_join_family_via_deep_link(
        self, test_session, test_user, test_family, mock_settings
    ):
        from bot.handlers.start import _handle_deep_link_join

        result = await _handle_deep_link_join(
            test_session, test_user, test_family.invite_code
        )
        assert result is not None
        family, already_member = result
        assert family.id == test_family.id
        assert already_member is False
        is_member = await crud.is_user_in_family(
            test_session, test_user.id, test_family.id
        )
        assert is_member is True

    async def test_deep_link_already_member(
        self, test_session, test_user, test_family, test_family_member, mock_settings
    ):
        from bot.handlers.start import _handle_deep_link_join

        result = await _handle_deep_link_join(
            test_session, test_user, test_family.invite_code
        )
        assert result is not None
        family, already_member = result
        assert already_member is True

    async def test_deep_link_invalid_code(self, test_session, test_user, mock_settings):
        from bot.handlers.start import _handle_deep_link_join

        result = await _handle_deep_link_join(test_session, test_user, "INVALID_CODE")
        assert result is None


class TestJoinNotification:
    async def test_notify_member_joined_family(
        self, test_session, test_user, test_family, test_family_member, mock_settings
    ):
        from bot.utils.helpers import notify_member_joined_family

        other_user = MagicMock()
        other_user.id = 999
        other_user.name = "Other User"
        other_user.telegram_id = 987654321

        family_members = [(test_user, test_family_member), (other_user, MagicMock())]

        bot = AsyncMock()
        new_member_name = "New Member"
        await notify_member_joined_family(bot, new_member_name, test_family, family_members)

        assert bot.send_message.call_count == 2
        call_args = bot.send_message.call_args_list[0]
        assert "New Member" in call_args.kwargs["text"]
        assert test_family.name in call_args.kwargs["text"]

    async def test_notify_skips_joining_member(
        self, test_session, test_user, test_family, test_family_member, mock_settings
    ):
        from bot.utils.helpers import notify_member_joined_family

        family_members = [(test_user, test_family_member)]
        bot = AsyncMock()

        await notify_member_joined_family(bot, test_user.name, test_family, family_members)

        bot.send_message.assert_not_called()
