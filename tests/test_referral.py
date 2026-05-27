"""Tests for referral deep link system."""

from bot.database.models import User
from bot.handlers.start import _handle_referral_link


def test_user_model_has_referred_by():
    """User model must have referred_by field."""
    assert hasattr(User, "referred_by")


def test_user_model_has_referral_bonus_granted():
    """User model must have referral_bonus_granted field."""
    assert hasattr(User, "referral_bonus_granted")


async def test_handle_referral_link_valid(test_session):
    """Referral link with valid referrer creates referred_by link."""
    from bot.database import crud

    # Create referrer user
    referrer = await crud.create_user(
        test_session, telegram_id=111, name="Referrer", username="ref"
    )
    # Create new user
    new_user = await crud.create_user(
        test_session, telegram_id=222, name="NewUser", username="new"
    )
    await test_session.flush()

    result = await _handle_referral_link(
        test_session, new_user, str(referrer.id)
    )
    assert result is not None
    assert "бонусных транзакций" in result


async def test_handle_referral_link_self_referral(test_session):
    """Self-referral returns None (silently ignored)."""
    from bot.database import crud

    user = await crud.create_user(
        test_session, telegram_id=111, name="Self", username="self"
    )
    await test_session.flush()

    result = await _handle_referral_link(
        test_session, user, str(user.id)
    )
    assert result is None


async def test_handle_referral_link_invalid_id(test_session):
    """Invalid referrer ID returns None."""
    from bot.database import crud

    user = await crud.create_user(
        test_session, telegram_id=111, name="User", username="u"
    )
    await test_session.flush()

    result = await _handle_referral_link(test_session, user, "999999")
    assert result is None
