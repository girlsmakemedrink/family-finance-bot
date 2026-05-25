"""Tests for premium system."""

from datetime import datetime
from decimal import Decimal

from bot.database.models import User


async def test_user_premium_defaults(test_session):
    """New users should not be premium by default."""
    user = User(telegram_id=999000111, name="Premium Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    assert user.is_premium is False
    assert user.premium_activated_at is None
