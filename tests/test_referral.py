"""Tests for referral deep link system."""

from unittest.mock import AsyncMock, MagicMock, patch

from bot.database.models import User
from bot.handlers.start import _handle_referral_link


def test_user_model_has_referred_by():
    """User model must have referred_by field."""
    assert hasattr(User, "referred_by")


def test_user_model_has_referral_bonus_granted():
    """User model must have referral_bonus_granted field."""
    assert hasattr(User, "referral_bonus_granted")


def test_build_referral_link():
    """build_referral_link builds a ref_ deep link from username + internal id."""
    from bot.utils.helpers import build_referral_link

    assert build_referral_link("finbot", 42) == "https://t.me/finbot?start=ref_42"


async def test_handle_referral_link_valid(test_session):
    """Valid referral sets referred_by + grants bonus to BOTH sides; returns (msg, referrer)."""
    from bot.database import crud

    referrer = await crud.create_user(
        test_session, telegram_id=111, name="Referrer", username="ref"
    )
    new_user = await crud.create_user(
        test_session, telegram_id=222, name="NewUser", username="new"
    )
    await test_session.flush()

    result = await _handle_referral_link(test_session, new_user, str(referrer.id))
    assert result is not None
    message, returned_referrer = result
    assert "бонусных транзакций" in message
    assert returned_referrer.id == referrer.id
    # Joiner is linked and gets the bonus
    assert new_user.referred_by == referrer.id
    assert new_user.referral_bonus_granted is True
    # Referrer also gets the bonus (copy promises "вы оба получите")
    assert referrer.referral_bonus_granted is True


async def test_handle_referral_link_self_referral(test_session):
    """Self-referral returns None (silently ignored)."""
    from bot.database import crud

    user = await crud.create_user(
        test_session, telegram_id=111, name="Self", username="self"
    )
    await test_session.flush()

    result = await _handle_referral_link(test_session, user, str(user.id))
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


async def test_notify_referrer_sends_message():
    """notify_referrer messages the referrer's chat about the new join."""
    from bot.utils.helpers import notify_referrer

    bot = AsyncMock()
    referrer = MagicMock()
    referrer.telegram_id = 555

    await notify_referrer(bot, referrer, "Алиса")

    bot.send_message.assert_awaited_once()
    kwargs = bot.send_message.await_args.kwargs
    assert kwargs["chat_id"] == 555
    assert "присоединился" in kwargs["text"]


async def test_notify_referrer_swallows_send_errors():
    """If the referrer blocked the bot, notify_referrer must not raise."""
    from bot.utils.helpers import notify_referrer

    bot = AsyncMock()
    bot.send_message.side_effect = Exception("Forbidden: bot was blocked by the user")
    referrer = MagicMock()
    referrer.telegram_id = 555

    # Should not raise
    await notify_referrer(bot, referrer, "Боб")


@patch("bot.handlers.referral.get_db")
async def test_share_referral_callback_renders_link(mock_get_db):
    """The More-menu button renders the user's personal referral link."""
    from bot.handlers.referral import share_referral_callback

    mock_session = AsyncMock()

    async def _gen():
        yield mock_session

    mock_get_db.return_value = _gen()

    update = MagicMock()
    update.callback_query = AsyncMock()
    update.effective_user.id = 123
    context = MagicMock()
    context.bot = AsyncMock()
    context.bot.get_me = AsyncMock(return_value=MagicMock(username="finbot"))

    with patch("bot.handlers.referral.crud") as mock_crud:
        mock_crud.get_user_by_telegram_id = AsyncMock(return_value=MagicMock(id=7))
        await share_referral_callback(update, context)

    update.callback_query.edit_message_text.assert_awaited()
    text = update.callback_query.edit_message_text.await_args.args[0]
    assert "ref_7" in text
    assert "finbot" in text


@patch("bot.handlers.referral.get_db")
async def test_referral_command_renders_link(mock_get_db):
    """/invite renders the user's personal referral link."""
    from bot.handlers.referral import referral_command

    mock_session = AsyncMock()

    async def _gen():
        yield mock_session

    mock_get_db.return_value = _gen()

    update = MagicMock()
    update.callback_query = None
    update.message = AsyncMock()
    update.effective_user.id = 123
    context = MagicMock()
    context.bot = AsyncMock()
    context.bot.get_me = AsyncMock(return_value=MagicMock(username="finbot"))

    with patch("bot.handlers.referral.crud") as mock_crud:
        mock_crud.get_user_by_telegram_id = AsyncMock(return_value=MagicMock(id=7))
        await referral_command(update, context)

    update.message.reply_text.assert_awaited()
    text = update.message.reply_text.await_args.args[0]
    assert "ref_7" in text
    assert "finbot" in text
