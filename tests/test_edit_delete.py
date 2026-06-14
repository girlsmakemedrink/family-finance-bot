"""Tests for edit/delete transaction CRUD operations."""

import os
import tempfile
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from bot.database.models import (
    Base,
    Category,
    CategoryTypeEnum,
    Expense,
    Family,
    FamilyMember,
    Income,
    RoleEnum,
    User,
)


@pytest_asyncio.fixture
async def second_category(test_session: AsyncSession) -> Category:
    """Create a second category for edit tests."""
    category = Category(
        name="Transport",
        icon="🚗",
        is_default=True,
        category_type=CategoryTypeEnum.EXPENSE,
    )
    test_session.add(category)
    await test_session.commit()
    await test_session.refresh(category)
    return category


@pytest_asyncio.fixture
async def income_category(test_session: AsyncSession) -> Category:
    """Create an income category."""
    category = Category(
        name="Salary",
        icon="💼",
        is_default=True,
        category_type=CategoryTypeEnum.INCOME,
    )
    test_session.add(category)
    await test_session.commit()
    await test_session.refresh(category)
    return category


@pytest_asyncio.fixture
async def test_income(
    test_session: AsyncSession,
    test_user: User,
    test_family: Family,
    income_category: Category,
) -> Income:
    """Create a test income."""
    income = Income(
        user_id=test_user.id,
        family_id=test_family.id,
        category_id=income_category.id,
        amount=Decimal("50000.00"),
        description="Test salary",
    )
    test_session.add(income)
    await test_session.commit()
    await test_session.refresh(income)
    return income


class TestGetByID:
    """Tests for get_expense_by_id and get_income_by_id."""

    @pytest.mark.asyncio
    async def test_get_expense_by_id_found(
        self, test_session: AsyncSession, test_expense: Expense
    ):
        from bot.database.crud import get_expense_by_id

        result = await get_expense_by_id(test_session, test_expense.id)
        assert result is not None
        assert result.id == test_expense.id
        assert result.amount == test_expense.amount

    @pytest.mark.asyncio
    async def test_get_expense_by_id_not_found(self, test_session: AsyncSession):
        from bot.database.crud import get_expense_by_id

        result = await get_expense_by_id(test_session, 99999)
        assert result is None

    @pytest.mark.asyncio
    async def test_get_income_by_id_found(
        self, test_session: AsyncSession, test_income: Income
    ):
        from bot.database.crud import get_income_by_id

        result = await get_income_by_id(test_session, test_income.id)
        assert result is not None
        assert result.id == test_income.id
        assert result.amount == Decimal("50000.00")

    @pytest.mark.asyncio
    async def test_get_income_by_id_not_found(self, test_session: AsyncSession):
        from bot.database.crud import get_income_by_id

        result = await get_income_by_id(test_session, 99999)
        assert result is None


class TestUpdate:
    """Tests for update_expense and update_income."""

    @pytest.mark.asyncio
    async def test_update_expense_amount(
        self, test_session: AsyncSession, test_expense: Expense
    ):
        from bot.database.crud import update_expense

        result = await update_expense(
            test_session, test_expense.id, amount=Decimal("200.00")
        )
        assert result is not None
        assert result.amount == Decimal("200.00")

    @pytest.mark.asyncio
    async def test_update_expense_description(
        self, test_session: AsyncSession, test_expense: Expense
    ):
        from bot.database.crud import update_expense

        result = await update_expense(
            test_session, test_expense.id, description="Updated desc"
        )
        assert result is not None
        assert result.description == "Updated desc"

    @pytest.mark.asyncio
    async def test_update_expense_category(
        self,
        test_session: AsyncSession,
        test_expense: Expense,
        second_category: Category,
    ):
        from bot.database.crud import update_expense

        result = await update_expense(
            test_session, test_expense.id, category_id=second_category.id
        )
        assert result is not None
        assert result.category_id == second_category.id

    @pytest.mark.asyncio
    async def test_update_expense_not_found(self, test_session: AsyncSession):
        from bot.database.crud import update_expense

        result = await update_expense(test_session, 99999, amount=Decimal("1.00"))
        assert result is None

    @pytest.mark.asyncio
    async def test_update_income_amount(
        self, test_session: AsyncSession, test_income: Income
    ):
        from bot.database.crud import update_income

        result = await update_income(
            test_session, test_income.id, amount=Decimal("60000.00")
        )
        assert result is not None
        assert result.amount == Decimal("60000.00")

    @pytest.mark.asyncio
    async def test_update_income_not_found(self, test_session: AsyncSession):
        from bot.database.crud import update_income

        result = await update_income(test_session, 99999, amount=Decimal("1.00"))
        assert result is None


class TestDelete:
    """Tests for delete_expense and delete_income."""

    @pytest.mark.asyncio
    async def test_delete_expense_success(
        self, test_session: AsyncSession, test_expense: Expense
    ):
        from bot.database.crud import delete_expense, get_expense_by_id

        result = await delete_expense(test_session, test_expense.id)
        assert result is True
        check = await get_expense_by_id(test_session, test_expense.id)
        assert check is None

    @pytest.mark.asyncio
    async def test_delete_expense_not_found(self, test_session: AsyncSession):
        from bot.database.crud import delete_expense

        result = await delete_expense(test_session, 99999)
        assert result is False

    @pytest.mark.asyncio
    async def test_delete_income_success(
        self, test_session: AsyncSession, test_income: Income
    ):
        from bot.database.crud import delete_income, get_income_by_id

        result = await delete_income(test_session, test_income.id)
        assert result is True
        check = await get_income_by_id(test_session, test_income.id)
        assert check is None

    @pytest.mark.asyncio
    async def test_delete_income_not_found(self, test_session: AsyncSession):
        from bot.database.crud import delete_income

        result = await delete_income(test_session, 99999)
        assert result is False


@pytest_asyncio.fixture
async def handler_db():
    """Point db_manager (used by handlers' get_db()) at a temp FILE SQLite DB.

    A file DB (not :memory:) is required so the handler's session and a separate
    verification session see the same data. Verification uses a *fresh* session,
    which only sees changes that were actually committed — this is what catches
    the "early return inside `async for get_db()` skips the generator's commit" bug.
    """
    from bot.database.database import db_manager

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    url = f"sqlite+aiosqlite:///{path}"
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    old_engine = db_manager.engine
    old_factory = db_manager.session_factory
    db_manager.engine = engine
    db_manager.session_factory = factory

    yield factory

    db_manager.engine = old_engine
    db_manager.session_factory = old_factory
    await engine.dispose()
    os.unlink(path)


async def _seed_expense(factory):
    """Seed a user/family/category/expense; return (user_id, expense_id)."""
    async with factory() as s:
        user = User(telegram_id=555000, name="Handler User", username="h")
        s.add(user)
        await s.flush()
        fam = Family(name="Handler Family", invite_code="HCODE")
        s.add(fam)
        await s.flush()
        s.add(FamilyMember(user_id=user.id, family_id=fam.id, role=RoleEnum.ADMIN))
        cat = Category(
            name="Food",
            icon="🍔",
            is_default=True,
            category_type=CategoryTypeEnum.EXPENSE,
        )
        s.add(cat)
        await s.flush()
        exp = Expense(
            user_id=user.id,
            family_id=fam.id,
            category_id=cat.id,
            amount=Decimal("100.00"),
            description="orig",
        )
        s.add(exp)
        await s.commit()
        return user.id, exp.id


class TestHandlerPersistence:
    """Handler-level tests: changes must be COMMITTED, not just flushed.

    These exercise the real handlers through get_db() and verify with a fresh
    session, so they fail if the handler returns before the session commits.
    """

    async def test_confirm_delete_persists(self, handler_db):
        from bot.handlers.edit_delete import confirm_delete

        user_id, exp_id = await _seed_expense(handler_db)

        query = MagicMock()
        query.data = f"cdel_e_{exp_id}"
        query.answer = AsyncMock()
        query.edit_message_text = AsyncMock()
        update = MagicMock()
        update.callback_query = query
        context = MagicMock()
        context.user_data = {"user_id": user_id}

        await confirm_delete(update, context)

        async with handler_db() as s:
            assert await s.get(Expense, exp_id) is None

    async def test_receive_new_value_persists_amount(self, handler_db):
        from bot.handlers.edit_delete import receive_new_value

        user_id, exp_id = await _seed_expense(handler_db)

        message = MagicMock()
        message.text = "250.00"
        message.reply_text = AsyncMock()
        update = MagicMock()
        update.message = message
        update.callback_query = None
        context = MagicMock()
        context.user_data = {
            "user_id": user_id,
            "pending_edit": {"type": "expense", "id": exp_id, "field": "amount"},
        }

        await receive_new_value(update, context)

        async with handler_db() as s:
            check = await s.get(Expense, exp_id)
            assert check is not None
            assert check.amount == Decimal("250.00")

    async def test_receive_new_value_persists_description(self, handler_db):
        from bot.handlers.edit_delete import receive_new_value

        user_id, exp_id = await _seed_expense(handler_db)

        message = MagicMock()
        message.text = "new description"
        message.reply_text = AsyncMock()
        update = MagicMock()
        update.message = message
        update.callback_query = None
        context = MagicMock()
        context.user_data = {
            "user_id": user_id,
            "pending_edit": {"type": "expense", "id": exp_id, "field": "description"},
        }

        await receive_new_value(update, context)

        async with handler_db() as s:
            check = await s.get(Expense, exp_id)
            assert check is not None
            assert check.description == "new description"


class TestPermissions:
    """Tests for can_modify_operation permission check."""

    @pytest.mark.asyncio
    async def test_creator_can_modify(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_expense: Expense,
    ):
        from bot.database.crud import can_modify_operation

        result = await can_modify_operation(
            test_session,
            user_id=test_user.id,
            op_user_id=test_expense.user_id,
            family_id=test_expense.family_id,
        )
        assert result is True

    @pytest.mark.asyncio
    async def test_admin_can_modify_others(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
        test_family_member: FamilyMember,
    ):
        from bot.database.crud import can_modify_operation

        other_user = User(telegram_id=999888777, name="Other", username="other")
        test_session.add(other_user)
        await test_session.flush()

        result = await can_modify_operation(
            test_session,
            user_id=test_user.id,
            op_user_id=other_user.id,
            family_id=test_family.id,
        )
        assert result is True

    @pytest.mark.asyncio
    async def test_member_cannot_modify_others(
        self,
        test_session: AsyncSession,
        test_user: User,
        test_family: Family,
    ):
        from bot.database.crud import can_modify_operation

        other_user = User(telegram_id=111222333, name="Member", username="member")
        test_session.add(other_user)
        await test_session.flush()

        member = FamilyMember(
            user_id=other_user.id,
            family_id=test_family.id,
            role=RoleEnum.MEMBER,
        )
        test_session.add(member)
        await test_session.flush()

        result = await can_modify_operation(
            test_session,
            user_id=other_user.id,
            op_user_id=test_user.id,
            family_id=test_family.id,
        )
        assert result is False
