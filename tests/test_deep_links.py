"""Tests for deep link family invitation flow."""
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
