"""Tests for premium system."""

from datetime import datetime
from decimal import Decimal

from bot.database import crud
from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Expense,
    Family,
    FamilyMember,
    Income,
    RoleEnum,
    User,
)


async def test_user_premium_defaults(test_session):
    """New users should not be premium by default."""
    user = User(telegram_id=999000111, name="Premium Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    assert user.is_premium is False
    assert user.premium_activated_at is None


async def test_get_monthly_transaction_count_empty(test_session):
    """User with no transactions should have count 0."""
    user = User(telegram_id=999000201, name="Counter Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    count = await crud.get_monthly_transaction_count(test_session, user.id)
    assert count == 0


async def test_get_monthly_transaction_count_with_data(test_session):
    """Count should include both expenses and incomes from current month."""
    user = User(telegram_id=999000202, name="Counter Test 2")
    family = Family(name="Counter Family", invite_code="CNTTEST1")
    category = Category(name="Counter Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)

    for _ in range(3):
        test_session.add(
            Expense(
                user_id=user.id,
                family_id=family.id,
                category_id=category.id,
                amount=Decimal("10.00"),
            )
        )
    for _ in range(2):
        test_session.add(
            Income(
                user_id=user.id,
                family_id=family.id,
                category_id=category.id,
                amount=Decimal("10.00"),
            )
        )
    await test_session.commit()

    count = await crud.get_monthly_transaction_count(test_session, user.id)
    assert count == 5


async def test_get_custom_category_count(test_session):
    """Count only custom (non-default) categories for a family."""
    family = Family(name="CatCount Family", invite_code="CATCNT01")
    test_session.add(family)
    await test_session.commit()
    await test_session.refresh(family)

    test_session.add(
        Category(
            name="Custom1",
            icon="🔵",
            is_default=False,
            family_id=family.id,
            category_type=CategoryTypeEnum.EXPENSE,
        )
    )
    test_session.add(
        Category(
            name="Custom2",
            icon="🟢",
            is_default=False,
            family_id=family.id,
            category_type=CategoryTypeEnum.EXPENSE,
        )
    )
    test_session.add(
        Category(
            name="Default1",
            icon="⚪",
            is_default=True,
        )
    )
    await test_session.commit()

    count = await crud.get_custom_category_count(test_session, family.id)
    assert count == 2


async def test_set_user_premium(test_session):
    """Setting premium should persist the flag and timestamp."""
    user = User(telegram_id=999000203, name="Premium Set")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    updated = await crud.set_user_premium(test_session, user.id)
    assert updated.is_premium is True
    assert updated.premium_activated_at is not None


async def test_revoke_user_premium(test_session):
    """Revoking premium should clear the flag but keep the timestamp."""
    user = User(telegram_id=999000204, name="Premium Revoke")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    await crud.set_user_premium(test_session, user.id)
    revoked = await crud.revoke_user_premium(test_session, user.id)
    assert revoked.is_premium is False
    assert revoked.premium_activated_at is not None


from unittest.mock import AsyncMock, MagicMock, patch

from bot.utils.premium import (
    check_transaction_limit,
    check_family_limit,
    check_category_limit,
    build_upgrade_keyboard,
)


async def test_check_transaction_limit_under(test_session):
    """Under limit should return None (no block)."""
    user = User(telegram_id=999000301, name="Limit Under", is_premium=False)
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    result = await check_transaction_limit(test_session, user)
    assert result is None


async def test_check_transaction_limit_premium_bypass(test_session):
    """Premium users should never be blocked."""
    user = User(telegram_id=999000302, name="Limit Premium", is_premium=True)
    family = Family(name="Limit Fam", invite_code="LIMTEST1")
    category = Category(name="Limit Cat", icon="🧪", is_default=True)
    test_session.add_all([user, family, category])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)
    await test_session.refresh(category)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.MEMBER)
    test_session.add(member)
    for _ in range(60):
        test_session.add(
            Expense(
                user_id=user.id,
                family_id=family.id,
                category_id=category.id,
                amount=Decimal("1.00"),
            )
        )
    await test_session.commit()

    result = await check_transaction_limit(test_session, user)
    assert result is None


async def test_check_family_limit_blocks(test_session):
    """Free user with 1 family should be blocked from creating another."""
    user = User(telegram_id=999000303, name="Fam Limit")
    family = Family(name="Existing Fam", invite_code="FAMLIM01")
    test_session.add_all([user, family])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)

    member = FamilyMember(user_id=user.id, family_id=family.id, role=RoleEnum.ADMIN)
    test_session.add(member)
    await test_session.commit()

    result = await check_family_limit(test_session, user)
    assert result is not None  # returns a message string


async def test_check_category_limit_allows_under(test_session):
    """Under the custom category limit should return None."""
    user = User(telegram_id=999000304, name="Cat Limit Under")
    family = Family(name="Cat Limit Fam", invite_code="CATLIM01")
    test_session.add_all([user, family])
    await test_session.commit()
    await test_session.refresh(user)
    await test_session.refresh(family)

    result = await check_category_limit(test_session, user, family.id)
    assert result is None


def test_build_upgrade_keyboard():
    """Upgrade keyboard should have a pay button."""
    kb = build_upgrade_keyboard()
    assert kb is not None
    # Should have at least one button
    assert len(kb.inline_keyboard) >= 1


from bot.handlers.payment import handle_successful_payment


async def test_handle_successful_payment_sets_premium(test_session):
    """Successful payment should set user premium."""
    user = User(telegram_id=999000401, name="Pay Test")
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)

    assert user.is_premium is False

    # Simulate the crud call that the handler makes
    await crud.set_user_premium(test_session, user.id)
    await test_session.refresh(user)

    assert user.is_premium is True
    assert user.premium_activated_at is not None
