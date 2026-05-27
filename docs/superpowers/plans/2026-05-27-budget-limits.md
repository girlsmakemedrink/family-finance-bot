# Budget Limits Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add monthly budget limits per category with 80%/100% push notifications to all family members.

**Architecture:** New `BudgetLimit` and `BudgetNotification` models, CRUD layer, a `budget_checker` utility called after every expense creation, and a `budgets` handler for the user-facing CRUD UI. Follows the existing goals handler pattern.

**Tech Stack:** Python 3.11+, SQLAlchemy 2.0 async, python-telegram-bot >=21.1, Alembic, pytest (asyncio_mode=auto)

---

## File Map

| Action | File | Responsibility |
|--------|------|---------------|
| Modify | `bot/database/models.py` | Add `BudgetLimit` and `BudgetNotification` models |
| Modify | `bot/database/crud.py` | Add budget limit CRUD functions |
| Create | `bot/utils/budget_checker.py` | Post-expense budget check + notification logic |
| Create | `bot/handlers/budgets.py` | List, create, detail, edit, delete handlers |
| Modify | `bot/utils/constants.py` | Budget-related message strings and limits |
| Modify | `bot/utils/analytics.py` | Budget analytics event constants |
| Modify | `bot/utils/navigation.py` | `STATE_BUDGETS` constant |
| Modify | `bot/handlers/navigation.py` | Route entry for budgets |
| Modify | `bot/utils/keyboards.py` | Add "Лимиты" to More menu |
| Modify | `bot/__init__.py` | Register budget handlers |
| Modify | `bot/handlers/expenses.py` | Hook budget check after expense creation |
| Modify | `bot/handlers/text_expense.py` | Hook budget check after text expense creation |
| Modify | `bot/handlers/screenshot.py` | Hook budget check after scanned expense |
| Modify | `bot/handlers/inline_expense.py` | Hook budget check after inline expense |
| Create | `alembic/versions/*_add_budget_limits.py` | Migration for new tables |
| Create | `tests/test_budget_limits.py` | Tests for CRUD, checker, handlers |

---

### Task 1: Models — BudgetLimit and BudgetNotification

**Files:**
- Modify: `bot/database/models.py` (append after `SavingsDeposit` class, ~line 469)
- Test: `tests/test_budget_limits.py`

- [ ] **Step 1: Write the failing test for BudgetLimit model creation**

```python
# tests/test_budget_limits.py
"""Tests for budget limits feature."""

from decimal import Decimal

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    BudgetLimit,
    BudgetNotification,
    Category,
    Family,
    User,
)


class TestBudgetLimitModel:
    async def test_create_budget_limit(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = BudgetLimit(
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("10000"),
            created_by_user_id=test_user.id,
        )
        test_session.add(limit)
        await test_session.flush()
        assert limit.id is not None
        assert limit.is_active is True
        assert limit.notify_at_80 is True
        assert limit.notify_at_100 is True

    async def test_create_budget_notification(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = BudgetLimit(
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("10000"),
            created_by_user_id=test_user.id,
        )
        test_session.add(limit)
        await test_session.flush()

        notification = BudgetNotification(
            budget_limit_id=limit.id,
            user_id=test_user.id,
            year_month="2026-05",
            threshold_pct=80,
            spent_amount=Decimal("8000"),
        )
        test_session.add(notification)
        await test_session.flush()
        assert notification.id is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_budget_limits.py -v`
Expected: `ImportError: cannot import name 'BudgetLimit'`

- [ ] **Step 3: Add BudgetLimit and BudgetNotification models**

Append to `bot/database/models.py` after the `SavingsDeposit` class (after line 469):

```python
class BudgetLimit(Base):
    __tablename__ = "budget_limits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    monthly_limit: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    created_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_at_80: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_at_100: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    family: Mapped["Family"] = relationship("Family")
    category: Mapped["Category"] = relationship("Category")
    created_by: Mapped["User"] = relationship("User")
    notifications: Mapped[list["BudgetNotification"]] = relationship(
        "BudgetNotification", back_populates="budget_limit", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("family_id", "category_id", name="uq_budget_family_category"),
        Index("ix_budget_limits_family", "family_id"),
        Index("ix_budget_limits_family_active", "family_id", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<BudgetLimit(id={self.id}, family_id={self.family_id}, category_id={self.category_id}, limit={self.monthly_limit})>"


class BudgetNotification(Base):
    __tablename__ = "budget_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    budget_limit_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("budget_limits.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    year_month: Mapped[str] = mapped_column(String(7), nullable=False)
    threshold_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    spent_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    budget_limit: Mapped["BudgetLimit"] = relationship("BudgetLimit", back_populates="notifications")
    user: Mapped["User"] = relationship("User")

    __table_args__ = (
        UniqueConstraint(
            "budget_limit_id", "user_id", "year_month", "threshold_pct",
            name="uq_budget_notification_dedup",
        ),
        Index("ix_budget_notifications_limit_month", "budget_limit_id", "year_month"),
    )

    def __repr__(self) -> str:
        return f"<BudgetNotification(id={self.id}, limit_id={self.budget_limit_id}, pct={self.threshold_pct})>"
```

Also add `BudgetLimit` and `BudgetNotification` to the import in `bot/database/crud.py` (line ~17, the `from .models import` block):

```python
from .models import (
    BudgetLimit,
    BudgetNotification,
    Category,
    CategoryTypeEnum,
    Expense,
    ExpenseTemplate,
    Family,
    FamilyMember,
    Income,
    SavingsDeposit,
    SavingsGoal,
    User,
)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_budget_limits.py -v`
Expected: 2 tests PASS

- [ ] **Step 5: Commit**

```bash
git add bot/database/models.py bot/database/crud.py tests/test_budget_limits.py
git commit -m "feat: add BudgetLimit and BudgetNotification models"
```

---

### Task 2: Constants and Analytics Events

**Files:**
- Modify: `bot/utils/constants.py` (append budget section after savings goals section, ~line 440)
- Modify: `bot/utils/analytics.py` (add 3 event constants after line 35)
- Modify: `bot/utils/navigation.py` (add STATE_BUDGETS after line 135)

- [ ] **Step 1: Add constants to `bot/utils/constants.py`**

Append after the Savings Goals section (after line 440):

```python
# ============================================================================
# Budget Limits
# ============================================================================

MAX_BUDGET_LIMITS_PER_FAMILY = 20

MSG_BUDGETS_TITLE = "📊 <b>Лимиты расходов</b>"
MSG_BUDGETS_EMPTY = "Лимитов пока нет.\nУстанови лимит, чтобы контролировать расходы! 📊"
MSG_BUDGETS_NO_FAMILY = "Для лимитов нужна семья. Создай или присоединись к семье."
MSG_BUDGET_CREATED = "✅ Лимит {limit} на «{category}» установлен!"
MSG_BUDGET_UPDATED = "✅ Лимит на «{category}» обновлён: {limit}"
MSG_BUDGET_DELETED = "🗑 Лимит на «{category}» удалён."
MSG_BUDGET_CONFIRM_DELETE = "Удалить лимит на «{category}»?"
MSG_BUDGET_SELECT_FAMILY = "Выбери семью для лимитов:"
MSG_BUDGET_SELECT_CATEGORY = "Выбери категорию расходов:"
MSG_BUDGET_ENTER_AMOUNT = "Введи месячный лимит для «{category}»:"
MSG_BUDGET_ENTER_NEW_AMOUNT = "Введи новый лимит для «{category}»:"
MSG_BUDGET_NO_CATEGORIES = "Нет доступных категорий для лимита."
MSG_BUDGET_LIMIT_REACHED = "Максимум {limit} лимитов на семью."
MSG_BUDGET_80_NOTIFICATION = (
    "⚠️ <b>Лимит почти исчерпан</b>\n\n"
    "{icon} {category}: {spent} / {limit} ({pct}%)\n"
    "Осталось: {remaining}"
)
MSG_BUDGET_100_NOTIFICATION = (
    "🚫 <b>Лимит превышен!</b>\n\n"
    "{icon} {category}: {spent} / {limit} ({pct}%)\n"
    "Превышение: {overspent}"
)
```

- [ ] **Step 2: Add analytics events to `bot/utils/analytics.py`**

Add after `EVENT_GOAL_COMPLETED = "goal_completed"` (line 35):

```python
EVENT_BUDGET_CREATED = "budget_created"
EVENT_BUDGET_80_TRIGGERED = "budget_80_triggered"
EVENT_BUDGET_100_TRIGGERED = "budget_100_triggered"
```

- [ ] **Step 3: Add STATE_BUDGETS to `bot/utils/navigation.py`**

Add after `STATE_GOALS = "goals"` (line 135):

```python
STATE_BUDGETS = "budgets"
```

- [ ] **Step 4: Run full test suite to verify no regressions**

Run: `pytest tests/ -v`
Expected: All existing tests PASS

- [ ] **Step 5: Commit**

```bash
git add bot/utils/constants.py bot/utils/analytics.py bot/utils/navigation.py
git commit -m "feat: add budget limits constants, analytics events, nav state"
```

---

### Task 3: CRUD Functions for Budget Limits

**Files:**
- Modify: `bot/database/crud.py` (append after `count_active_goals`, ~line 838)
- Test: `tests/test_budget_limits.py` (add TestBudgetLimitCRUD class)

- [ ] **Step 1: Write failing tests for CRUD**

Append to `tests/test_budget_limits.py`:

```python
from bot.database import crud


class TestBudgetLimitCRUD:
    async def test_create_budget_limit(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal("10000"),
            created_by_user_id=test_user.id,
        )
        assert limit.id is not None
        assert limit.monthly_limit == Decimal("10000")
        assert limit.is_active is True

    async def test_get_family_budget_limits(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        limits = await crud.get_family_budget_limits(test_session, test_family.id)
        assert len(limits) == 1
        assert limits[0].category.name == "Test Category"

    async def test_get_budget_limit_by_id(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        fetched = await crud.get_budget_limit_by_id(test_session, limit.id)
        assert fetched is not None
        assert fetched.monthly_limit == Decimal("5000")

    async def test_get_budget_limit_by_id_not_found(self, test_session: AsyncSession):
        fetched = await crud.get_budget_limit_by_id(test_session, 99999)
        assert fetched is None

    async def test_get_budget_limit_for_category(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        limit = await crud.get_budget_limit_for_category(
            test_session, test_family.id, test_category.id
        )
        assert limit is not None
        assert limit.monthly_limit == Decimal("5000")

    async def test_get_budget_limit_for_category_not_found(
        self, test_session: AsyncSession, test_family: Family, test_category: Category
    ):
        limit = await crud.get_budget_limit_for_category(
            test_session, test_family.id, test_category.id
        )
        assert limit is None

    async def test_update_budget_limit(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        updated = await crud.update_budget_limit(test_session, limit.id, monthly_limit=Decimal("8000"))
        assert updated.monthly_limit == Decimal("8000")

    async def test_delete_budget_limit(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        result = await crud.delete_budget_limit(test_session, limit.id)
        assert result is True
        fetched = await crud.get_budget_limit_by_id(test_session, limit.id)
        assert fetched is None

    async def test_delete_budget_limit_not_found(self, test_session: AsyncSession):
        result = await crud.delete_budget_limit(test_session, 99999)
        assert result is False

    async def test_count_family_budget_limits(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        count = await crud.count_family_budget_limits(test_session, test_family.id)
        assert count == 1

    async def test_get_category_month_total(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        from bot.database.models import Expense, FamilyMember, RoleEnum
        member = FamilyMember(user_id=test_user.id, family_id=test_family.id, role=RoleEnum.ADMIN)
        test_session.add(member)
        await test_session.flush()

        expense = Expense(
            user_id=test_user.id, family_id=test_family.id,
            category_id=test_category.id, amount=Decimal("3000"),
        )
        test_session.add(expense)
        await test_session.flush()

        total = await crud.get_category_month_total(
            test_session, test_family.id, test_category.id
        )
        assert total == Decimal("3000")

    async def test_get_category_month_total_empty(
        self, test_session: AsyncSession, test_family: Family, test_category: Category
    ):
        total = await crud.get_category_month_total(
            test_session, test_family.id, test_category.id
        )
        assert total == Decimal("0")

    async def test_has_budget_notification_been_sent(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        sent = await crud.has_budget_notification_been_sent(
            test_session, limit.id, "2026-05", 80
        )
        assert sent is False

    async def test_record_budget_notification(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        limit = await crud.create_budget_limit(
            test_session, family_id=test_family.id, category_id=test_category.id,
            monthly_limit=Decimal("5000"), created_by_user_id=test_user.id,
        )
        await crud.record_budget_notification(
            test_session, limit.id, test_user.id, "2026-05", 80, Decimal("4000"),
        )
        sent = await crud.has_budget_notification_been_sent(
            test_session, limit.id, "2026-05", 80
        )
        assert sent is True
```

- [ ] **Step 2: Run test to verify they fail**

Run: `pytest tests/test_budget_limits.py::TestBudgetLimitCRUD -v`
Expected: `AttributeError: module 'bot.database.crud' has no attribute 'create_budget_limit'`

- [ ] **Step 3: Implement CRUD functions**

Append to `bot/database/crud.py` after `count_active_goals` (after ~line 838):

```python
# ============================================================================
# Budget Limit CRUD operations
# ============================================================================


async def create_budget_limit(
    session: AsyncSession,
    family_id: int,
    category_id: int,
    monthly_limit: Decimal,
    created_by_user_id: int,
) -> BudgetLimit:
    limit = BudgetLimit(
        family_id=family_id,
        category_id=category_id,
        monthly_limit=Decimal(str(monthly_limit)),
        created_by_user_id=created_by_user_id,
    )
    session.add(limit)
    await session.flush()
    return limit


async def get_family_budget_limits(
    session: AsyncSession, family_id: int, active_only: bool = True
) -> List[BudgetLimit]:
    stmt = (
        select(BudgetLimit)
        .options(selectinload(BudgetLimit.category), selectinload(BudgetLimit.created_by))
        .where(BudgetLimit.family_id == family_id)
    )
    if active_only:
        stmt = stmt.where(BudgetLimit.is_active == True)
    stmt = stmt.order_by(BudgetLimit.created_at)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_budget_limit_by_id(
    session: AsyncSession, limit_id: int
) -> Optional[BudgetLimit]:
    stmt = (
        select(BudgetLimit)
        .options(
            selectinload(BudgetLimit.category),
            selectinload(BudgetLimit.created_by),
            selectinload(BudgetLimit.family),
        )
        .where(BudgetLimit.id == limit_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_budget_limit_for_category(
    session: AsyncSession, family_id: int, category_id: int
) -> Optional[BudgetLimit]:
    stmt = (
        select(BudgetLimit)
        .options(selectinload(BudgetLimit.category))
        .where(
            BudgetLimit.family_id == family_id,
            BudgetLimit.category_id == category_id,
            BudgetLimit.is_active == True,
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def update_budget_limit(
    session: AsyncSession, limit_id: int, **kwargs
) -> Optional[BudgetLimit]:
    stmt = select(BudgetLimit).where(BudgetLimit.id == limit_id)
    result = await session.execute(stmt)
    limit = result.scalar_one_or_none()
    if not limit:
        return None
    for key, value in kwargs.items():
        setattr(limit, key, value)
    await session.flush()
    return limit


async def delete_budget_limit(session: AsyncSession, limit_id: int) -> bool:
    stmt = select(BudgetLimit).where(BudgetLimit.id == limit_id)
    result = await session.execute(stmt)
    limit = result.scalar_one_or_none()
    if not limit:
        return False
    await session.delete(limit)
    await session.flush()
    return True


async def count_family_budget_limits(
    session: AsyncSession, family_id: int
) -> int:
    from sqlalchemy import func
    stmt = (
        select(func.count())
        .select_from(BudgetLimit)
        .where(BudgetLimit.family_id == family_id, BudgetLimit.is_active == True)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def get_category_month_total(
    session: AsyncSession, family_id: int, category_id: int
) -> Decimal:
    from sqlalchemy import func
    now = datetime.utcnow()
    first_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(func.coalesce(func.sum(Expense.amount), 0))
        .where(
            Expense.family_id == family_id,
            Expense.category_id == category_id,
            Expense.date >= first_of_month,
        )
    )
    result = await session.execute(stmt)
    return Decimal(str(result.scalar_one()))


async def has_budget_notification_been_sent(
    session: AsyncSession, budget_limit_id: int, year_month: str, threshold_pct: int
) -> bool:
    from sqlalchemy import func
    stmt = (
        select(func.count())
        .select_from(BudgetNotification)
        .where(
            BudgetNotification.budget_limit_id == budget_limit_id,
            BudgetNotification.year_month == year_month,
            BudgetNotification.threshold_pct == threshold_pct,
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one() > 0


async def record_budget_notification(
    session: AsyncSession,
    budget_limit_id: int,
    user_id: int,
    year_month: str,
    threshold_pct: int,
    spent_amount: Decimal,
) -> BudgetNotification:
    notification = BudgetNotification(
        budget_limit_id=budget_limit_id,
        user_id=user_id,
        year_month=year_month,
        threshold_pct=threshold_pct,
        spent_amount=Decimal(str(spent_amount)),
    )
    session.add(notification)
    await session.flush()
    return notification
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_budget_limits.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add bot/database/crud.py tests/test_budget_limits.py
git commit -m "feat: add budget limit CRUD functions with tests"
```

---

### Task 4: Budget Checker Utility

**Files:**
- Create: `bot/utils/budget_checker.py`
- Test: `tests/test_budget_limits.py` (add TestBudgetChecker class)

- [ ] **Step 1: Write failing tests for the budget checker**

Append to `tests/test_budget_limits.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch
from bot.database.models import Expense, FamilyMember, RoleEnum


class TestBudgetChecker:
    async def _setup_family_with_limit(
        self, test_session, test_user, test_family, test_category, limit_amount="10000"
    ):
        member = FamilyMember(
            user_id=test_user.id, family_id=test_family.id, role=RoleEnum.ADMIN
        )
        test_session.add(member)
        await test_session.flush()

        limit = await crud.create_budget_limit(
            test_session,
            family_id=test_family.id,
            category_id=test_category.id,
            monthly_limit=Decimal(limit_amount),
            created_by_user_id=test_user.id,
        )
        return limit

    async def test_no_notification_below_80(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(test_session, test_user, test_family, test_category)

        expense = Expense(
            user_id=test_user.id, family_id=test_family.id,
            category_id=test_category.id, amount=Decimal("5000"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(bot, test_session, test_family.id, test_category.id)
        bot.send_message.assert_not_called()

    async def test_notification_at_80(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(test_session, test_user, test_family, test_category)

        expense = Expense(
            user_id=test_user.id, family_id=test_family.id,
            category_id=test_category.id, amount=Decimal("8500"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(bot, test_session, test_family.id, test_category.id)
        bot.send_message.assert_called_once()
        call_kwargs = bot.send_message.call_args[1]
        assert "Лимит почти исчерпан" in call_kwargs["text"]

    async def test_notification_at_100(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(test_session, test_user, test_family, test_category)

        expense = Expense(
            user_id=test_user.id, family_id=test_family.id,
            category_id=test_category.id, amount=Decimal("10500"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(bot, test_session, test_family.id, test_category.id)
        assert bot.send_message.call_count == 1
        call_kwargs = bot.send_message.call_args[1]
        assert "Лимит превышен" in call_kwargs["text"]

    async def test_no_duplicate_notification(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        await self._setup_family_with_limit(test_session, test_user, test_family, test_category)

        expense = Expense(
            user_id=test_user.id, family_id=test_family.id,
            category_id=test_category.id, amount=Decimal("8500"),
        )
        test_session.add(expense)
        await test_session.flush()

        bot = AsyncMock()
        await check_budget_after_expense(bot, test_session, test_family.id, test_category.id)
        assert bot.send_message.call_count == 1

        bot.reset_mock()
        await check_budget_after_expense(bot, test_session, test_family.id, test_category.id)
        bot.send_message.assert_not_called()

    async def test_no_limit_no_notification(
        self, test_session: AsyncSession, test_user: User, test_family: Family, test_category: Category
    ):
        from bot.utils.budget_checker import check_budget_after_expense

        bot = AsyncMock()
        await check_budget_after_expense(bot, test_session, test_family.id, test_category.id)
        bot.send_message.assert_not_called()
```

- [ ] **Step 2: Run test to verify they fail**

Run: `pytest tests/test_budget_limits.py::TestBudgetChecker -v`
Expected: `ModuleNotFoundError: No module named 'bot.utils.budget_checker'`

- [ ] **Step 3: Implement budget_checker.py**

Create `bot/utils/budget_checker.py`:

```python
import logging
from datetime import datetime
from decimal import Decimal

from telegram import Bot
from telegram.error import TelegramError

from bot.database import crud
from bot.utils.analytics import (
    EVENT_BUDGET_80_TRIGGERED,
    EVENT_BUDGET_100_TRIGGERED,
    track_event,
)
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_BUDGET_80_NOTIFICATION,
    MSG_BUDGET_100_NOTIFICATION,
)
from bot.utils.formatters import format_amount

logger = logging.getLogger(__name__)


async def check_budget_after_expense(
    bot: Bot,
    session,
    family_id: int,
    category_id: int,
) -> None:
    limit = await crud.get_budget_limit_for_category(session, family_id, category_id)
    if not limit:
        return

    total = await crud.get_category_month_total(session, family_id, category_id)
    if limit.monthly_limit <= 0:
        return

    pct = int(total / limit.monthly_limit * 100)
    year_month = datetime.utcnow().strftime("%Y-%m")
    icon = limit.category.icon if limit.category else "📦"
    cat_name = limit.category.name if limit.category else "?"

    thresholds = []
    if pct >= 100 and limit.notify_at_100:
        thresholds.append(100)
    elif pct >= 80 and limit.notify_at_80:
        thresholds.append(80)

    if not thresholds:
        return

    for threshold in thresholds:
        already_sent = await crud.has_budget_notification_been_sent(
            session, limit.id, year_month, threshold
        )
        if already_sent:
            continue

        if threshold == 80:
            remaining = limit.monthly_limit - total
            text = MSG_BUDGET_80_NOTIFICATION.format(
                icon=icon,
                category=cat_name,
                spent=format_amount(total),
                limit=format_amount(limit.monthly_limit),
                pct=pct,
                remaining=format_amount(max(remaining, Decimal("0"))),
            )
            event_type = EVENT_BUDGET_80_TRIGGERED
        else:
            overspent = total - limit.monthly_limit
            text = MSG_BUDGET_100_NOTIFICATION.format(
                icon=icon,
                category=cat_name,
                spent=format_amount(total),
                limit=format_amount(limit.monthly_limit),
                pct=pct,
                overspent=format_amount(max(overspent, Decimal("0"))),
            )
            event_type = EVENT_BUDGET_100_TRIGGERED

        members = await crud.get_family_members(session, family_id)
        for member in members:
            try:
                user = await crud.get_user_by_id(session, member.user_id)
                if user:
                    await bot.send_message(
                        chat_id=user.telegram_id, text=text, parse_mode=HTML_PARSE_MODE
                    )
                    await crud.record_budget_notification(
                        session, limit.id, user.id, year_month, threshold, total
                    )
                    await track_event(session, user_id=user.id, event_type=event_type)
            except TelegramError:
                logger.warning(
                    "Failed to send budget notification to user %s", member.user_id
                )
            except Exception:
                logger.exception(
                    "Error sending budget notification to user %s", member.user_id
                )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_budget_limits.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add bot/utils/budget_checker.py tests/test_budget_limits.py
git commit -m "feat: add budget checker utility with threshold notifications"
```

---

### Task 5: Hook Budget Check into Expense Creation Points

**Files:**
- Modify: `bot/handlers/expenses.py` (~line 466, inside `create_expense_and_load_related_data`)
- Modify: `bot/handlers/text_expense.py` (~line 183, inside `_save_and_reply`)
- Modify: `bot/handlers/screenshot.py` (~line 710, after `create_expense` inner function)
- Modify: `bot/handlers/inline_expense.py` (~line 251, after `crud.create_expense`)

- [ ] **Step 1: Hook into `expenses.py`**

In `bot/handlers/expenses.py`, inside the `create_expense_operation` function (within `create_expense_and_load_related_data`), after the `await track_event(...)` call (~line 485), add:

```python
        from bot.utils.budget_checker import check_budget_after_expense
        await check_budget_after_expense(
            context.bot, session, expense_data.family_id, expense_data.category_id
        )
```

- [ ] **Step 2: Hook into `text_expense.py`**

In `bot/handlers/text_expense.py`, inside `_save_and_reply`, after `await notify_expense_to_family(context.bot, expense, family_members)` in the else branch (~line 183), add:

```python
        from bot.utils.budget_checker import check_budget_after_expense
        await check_budget_after_expense(context.bot, session, family_id, category_id)
```

- [ ] **Step 3: Hook into `screenshot.py`**

In `bot/handlers/screenshot.py`, the `create_expense` inner function (~line 694) returns `(expense, category, family_members)`. After the `result = await handle_db_operation(create_expense, ...)` call succeeds and before the reply message (~line 716), add a new DB operation:

```python
    if result is not None:
        from bot.utils.budget_checker import check_budget_after_expense
        async for session in get_db():
            await check_budget_after_expense(
                context.bot, session, scan_data.family_id, scan_data.category_id
            )
```

Note: this needs `get_db` imported at the top of screenshot.py — check if it's already imported; if not, add `from bot.database import get_db`.

- [ ] **Step 4: Hook into `inline_expense.py`**

In `bot/handlers/inline_expense.py`, after `await crud.create_expense(...)` in the else branch (~line 250), add:

```python
            from bot.utils.budget_checker import check_budget_after_expense
            await check_budget_after_expense(
                bot_instance, session, data["family_id"], data["category_id"]
            )
```

The `bot_instance` variable may need to be obtained — check how the inline handler gets access to the bot. It likely receives `context` via the handler signature; if `context.bot` is available, use that. If not, it's `update.get_bot()`. Verify the actual parameter name before implementing.

- [ ] **Step 5: Run full test suite**

Run: `pytest tests/ -v`
Expected: All tests PASS (the hooks only add calls that are benign during tests since no budget limits exist)

- [ ] **Step 6: Commit**

```bash
git add bot/handlers/expenses.py bot/handlers/text_expense.py bot/handlers/screenshot.py bot/handlers/inline_expense.py
git commit -m "feat: hook budget check into all expense creation points"
```

---

### Task 6: Budget Limits Handler — List and Detail

**Files:**
- Create: `bot/handlers/budgets.py`
- Test: `tests/test_budget_limits.py` (add handler text/keyboard tests)

- [ ] **Step 1: Write failing tests for handler formatting functions**

Append to `tests/test_budget_limits.py`:

```python
from unittest.mock import MagicMock
from bot.utils.constants import MSG_BUDGETS_TITLE


class TestBudgetListText:
    def test_build_budgets_list_text_empty(self):
        from bot.handlers.budgets import _build_budgets_list_text
        text = _build_budgets_list_text([], {}, "Семья")
        assert MSG_BUDGETS_TITLE in text
        assert "Семья" in text

    def test_build_budgets_list_text_with_limits(self):
        from bot.handlers.budgets import _build_budgets_list_text
        limit = MagicMock()
        limit.id = 1
        limit.monthly_limit = Decimal("10000")
        limit.category = MagicMock()
        limit.category.icon = "🛒"
        limit.category.name = "Продукты"
        limit.category.id = 5

        totals = {5: Decimal("8000")}
        text = _build_budgets_list_text([limit], totals, "Семья")
        assert "Продукты" in text
        assert "80%" in text


class TestBudgetListKeyboard:
    def test_keyboard_with_limits(self):
        from bot.handlers.budgets import _build_budgets_list_keyboard
        limit = MagicMock()
        limit.id = 1
        limit.category = MagicMock()
        limit.category.icon = "🛒"
        limit.category.name = "Продукты"

        keyboard = _build_budgets_list_keyboard([limit], family_id=3)
        callbacks = [
            btn.callback_data
            for row in keyboard.inline_keyboard
            for btn in row
        ]
        assert "budget_1" in callbacks
        assert "create_budget_3" in callbacks


class TestBudgetDetailText:
    def test_build_detail_text(self):
        from bot.handlers.budgets import _build_budget_detail_text
        limit = MagicMock()
        limit.id = 1
        limit.monthly_limit = Decimal("10000")
        limit.category = MagicMock()
        limit.category.icon = "🛒"
        limit.category.name = "Продукты"
        limit.created_by = MagicMock()
        limit.created_by.name = "Кирилл"
        limit.family = MagicMock()
        limit.family.name = "Семья"

        text = _build_budget_detail_text(limit, Decimal("8000"))
        assert "Продукты" in text
        assert "80%" in text
        assert "Кирилл" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_budget_limits.py::TestBudgetListText -v`
Expected: `ModuleNotFoundError: No module named 'bot.handlers.budgets'`

- [ ] **Step 3: Create `bot/handlers/budgets.py` with list and detail handlers**

```python
import logging
import re
from decimal import Decimal
from typing import Optional

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from bot.database import crud, get_db
from bot.database.models import CategoryTypeEnum
from bot.utils.analytics import EVENT_BUDGET_CREATED, track_event
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MAX_BUDGET_LIMITS_PER_FAMILY,
    MSG_BUDGET_CONFIRM_DELETE,
    MSG_BUDGET_CREATED,
    MSG_BUDGET_DELETED,
    MSG_BUDGET_ENTER_AMOUNT,
    MSG_BUDGET_ENTER_NEW_AMOUNT,
    MSG_BUDGET_LIMIT_REACHED,
    MSG_BUDGET_NO_CATEGORIES,
    MSG_BUDGET_SELECT_CATEGORY,
    MSG_BUDGET_SELECT_FAMILY,
    MSG_BUDGET_UPDATED,
    MSG_BUDGETS_EMPTY,
    MSG_BUDGETS_NO_FAMILY,
    MSG_BUDGETS_TITLE,
)
from bot.utils.formatters import format_amount, format_progress_bar
from bot.utils.helpers import (
    end_conversation_and_route,
    end_conversation_silently,
    get_user_id,
    safe_html,
)
from bot.utils.keyboards import HOME_BUTTON, build_inline_keyboard
from bot.utils.message_utils import MessageHandler as MsgHandler, ValidationHelper
from bot.utils.navigation import NavigationManager, STATE_BUDGETS

logger = logging.getLogger(__name__)

BUDGET_SELECT_FAMILY, BUDGET_SELECT_CATEGORY, BUDGET_ENTER_AMOUNT = range(3)

MAIN_NAV_PATTERN_BUDGETS = (
    "^(start|categories|settings|help|add_expense|add_income|my_expenses|"
    "family_expenses|my_families|create_family|join_family|family_settings|"
    "stats_start|quick_expense|search|goals|budgets_list)$"
)


def _build_budgets_list_text(limits: list, totals: dict, family_name: str) -> str:
    lines = [f"{MSG_BUDGETS_TITLE}\n<b>{safe_html(family_name)}</b>\n"]
    for limit in limits:
        cat_id = limit.category.id if limit.category else 0
        spent = totals.get(cat_id, Decimal("0"))
        pct = 0
        if limit.monthly_limit > 0:
            pct = min(int(spent / limit.monthly_limit * 100), 999)
        bar = format_progress_bar(spent, limit.monthly_limit, width=15)
        icon = limit.category.icon if limit.category else "📦"
        name = limit.category.name if limit.category else "?"
        lines.append(
            f"{icon} <b>{safe_html(name)}</b>: {format_amount(spent)} / "
            f"{format_amount(limit.monthly_limit)} ({pct}%)\n"
            f"<code>{bar}</code>\n"
        )
    return "\n".join(lines)


def _build_budgets_list_keyboard(limits: list, family_id: int):
    buttons = []
    for limit in limits:
        icon = limit.category.icon if limit.category else "📦"
        name = limit.category.name if limit.category else "?"
        buttons.append([(f"{icon} {name}", f"budget_{limit.id}")])
    buttons.append([("➕ Новый лимит", f"create_budget_{family_id}")])
    buttons.append([HOME_BUTTON])
    return build_inline_keyboard(buttons)


def _build_budget_detail_text(limit, spent: Decimal) -> str:
    pct = 0
    if limit.monthly_limit > 0:
        pct = min(int(spent / limit.monthly_limit * 100), 999)
    bar = format_progress_bar(spent, limit.monthly_limit, width=20)
    icon = limit.category.icon if limit.category else "📦"
    name = safe_html(limit.category.name) if limit.category else "?"
    created_by = safe_html(limit.created_by.name) if limit.created_by else "—"
    family_name = safe_html(limit.family.name) if limit.family else "—"

    remaining = limit.monthly_limit - spent
    if remaining > 0:
        remaining_line = f"💚 Осталось: {format_amount(remaining)}"
    else:
        remaining_line = f"🔴 Превышение: {format_amount(abs(remaining))}"

    return (
        f"{icon} <b>{name}</b>\n\n"
        f"👨‍👩‍👧‍👦 Семья: {family_name}\n"
        f"👤 Установил: {created_by}\n"
        f"📊 Лимит: {format_amount(limit.monthly_limit)}\n"
        f"💰 Потрачено: {format_amount(spent)} ({pct}%)\n"
        f"<code>{bar}</code>\n"
        f"{remaining_line}"
    )


def _build_budget_detail_keyboard(limit):
    buttons = [
        [("✏️ Изменить лимит", f"edit_budget_{limit.id}")],
        [("🗑 Удалить", f"budget_delete_{limit.id}")],
        [("◀️ Назад", "budgets_list"), HOME_BUTTON],
    ]
    return build_inline_keyboard(buttons)


async def budgets_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = await get_user_id(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)
        if not families:
            await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
            return

        if len(families) == 1:
            context.user_data["budgets_family_id"] = families[0].id
            await _show_budgets(update, context, families[0].id)
        else:
            buttons = [
                [(safe_html(fam.name), f"budgets_fam_{fam.id}")] for fam in families
            ]
            buttons.append([HOME_BUTTON])
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update, MSG_BUDGET_SELECT_FAMILY, reply_markup=keyboard
            )


async def budgets_list_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query:
        await query.answer()
    family_id = context.user_data.get("budgets_family_id")
    if not family_id:
        await budgets_command(update, context)
        return
    await _show_budgets(update, context, family_id)


async def _show_budgets(update: Update, context: ContextTypes.DEFAULT_TYPE, family_id: int) -> None:
    NavigationManager.push_state(context, STATE_BUDGETS)
    context.user_data["budgets_family_id"] = family_id

    async for session in get_db():
        family = await crud.get_family_by_id(session, family_id)
        if not family:
            await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
            return

        limits = await crud.get_family_budget_limits(session, family_id)
        if not limits:
            buttons = [
                [("➕ Установить лимит", f"create_budget_{family_id}")],
                [HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update,
                f"{MSG_BUDGETS_TITLE}\n<b>{safe_html(family.name)}</b>\n\n{MSG_BUDGETS_EMPTY}",
                reply_markup=keyboard,
            )
            return

        totals = {}
        for limit in limits:
            cat_id = limit.category.id if limit.category else 0
            totals[cat_id] = await crud.get_category_month_total(session, family_id, cat_id)

        text = _build_budgets_list_text(limits, totals, family.name)
        keyboard = _build_budgets_list_keyboard(limits, family_id)
        await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def budgets_family_select(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        family_id = int(query.data.replace("budgets_fam_", ""))
        context.user_data["budgets_family_id"] = family_id
        await _show_budgets(update, context, family_id)


async def budget_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        limit_id = int(query.data.replace("budget_", ""))
        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            if not limit:
                await query.edit_message_text("❌ Лимит не найден.")
                return
            spent = await crud.get_category_month_total(
                session, limit.family_id, limit.category_id
            )
            text = _build_budget_detail_text(limit, spent)
            keyboard = _build_budget_detail_keyboard(limit)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


# ---------------------------------------------------------------------------
# Delete handlers
# ---------------------------------------------------------------------------

async def budget_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        limit_id = int(query.data.replace("budget_delete_", ""))
        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            if not limit:
                await query.edit_message_text("❌ Лимит не найден.")
                return
            cat_name = safe_html(limit.category.name) if limit.category else "?"
            text = MSG_BUDGET_CONFIRM_DELETE.format(category=cat_name)
            buttons = [
                [
                    ("✅ Да, удалить", f"budget_confirm_delete_{limit_id}"),
                    ("❌ Отмена", f"budget_{limit_id}"),
                ]
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def budget_confirm_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        limit_id = int(query.data.replace("budget_confirm_delete_", ""))
        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            cat_name = safe_html(limit.category.name) if limit else "?"
            deleted = await crud.delete_budget_limit(session, limit_id)
            await session.commit()
            if deleted:
                family_id = context.user_data.get("budgets_family_id")
                notice = MSG_BUDGET_DELETED.format(category=cat_name)
                if query:
                    try:
                        await query.edit_message_text(notice, parse_mode=HTML_PARSE_MODE)
                    except Exception:
                        pass
                if family_id:
                    await _show_budgets(update, context, family_id)
            else:
                await query.edit_message_text("❌ Лимит не найден или уже удалён.")


# ---------------------------------------------------------------------------
# Create budget ConversationHandler
# ---------------------------------------------------------------------------

async def create_budget_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        match = re.search(r"create_budget_(\d+)", query.data)
        if match:
            family_id = int(match.group(1))
            context.user_data["new_budget_family_id"] = family_id
            context.user_data["budgets_family_id"] = family_id
            return await _show_category_picker(update, context, family_id)

    user_id = await get_user_id(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
        return ConversationHandler.END

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)

    if not families:
        await MsgHandler.send_or_edit(update, MSG_BUDGETS_NO_FAMILY)
        return ConversationHandler.END

    if len(families) == 1:
        context.user_data["new_budget_family_id"] = families[0].id
        context.user_data["budgets_family_id"] = families[0].id
        return await _show_category_picker(update, context, families[0].id)

    buttons = [
        [(safe_html(fam.name), f"new_budget_fam_{fam.id}")] for fam in families
    ]
    buttons.append([HOME_BUTTON])
    keyboard = build_inline_keyboard(buttons)
    await MsgHandler.send_or_edit(update, MSG_BUDGET_SELECT_FAMILY, reply_markup=keyboard)
    return BUDGET_SELECT_FAMILY


async def _show_category_picker(update, context, family_id: int) -> int:
    async for session in get_db():
        count = await crud.count_family_budget_limits(session, family_id)
        if count >= MAX_BUDGET_LIMITS_PER_FAMILY:
            await MsgHandler.send_or_edit(
                update, MSG_BUDGET_LIMIT_REACHED.format(limit=MAX_BUDGET_LIMITS_PER_FAMILY)
            )
            return ConversationHandler.END

        categories = await crud.get_family_categories(session, family_id)
        expense_categories = [c for c in categories if c.category_type == CategoryTypeEnum.EXPENSE]

        existing_limits = await crud.get_family_budget_limits(session, family_id)
        existing_cat_ids = {l.category_id for l in existing_limits}
        available = [c for c in expense_categories if c.id not in existing_cat_ids]

        if not available:
            await MsgHandler.send_or_edit(update, MSG_BUDGET_NO_CATEGORIES)
            return ConversationHandler.END

        buttons = [
            [(f"{c.icon} {c.name}", f"budget_cat_{c.id}")] for c in available
        ]
        buttons.append([HOME_BUTTON])
        keyboard = build_inline_keyboard(buttons)
        await MsgHandler.send_or_edit(
            update, MSG_BUDGET_SELECT_CATEGORY, reply_markup=keyboard
        )
        return BUDGET_SELECT_CATEGORY


async def create_budget_family_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        family_id = int(query.data.replace("new_budget_fam_", ""))
        context.user_data["new_budget_family_id"] = family_id
        context.user_data["budgets_family_id"] = family_id
        return await _show_category_picker(update, context, family_id)
    return ConversationHandler.END


async def create_budget_category_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        category_id = int(query.data.replace("budget_cat_", ""))
        context.user_data["new_budget_category_id"] = category_id

        async for session in get_db():
            category = await crud.get_category_by_id(session, category_id)
            cat_name = safe_html(category.name) if category else "?"

        await MsgHandler.send_or_edit(
            update, MSG_BUDGET_ENTER_AMOUNT.format(category=cat_name)
        )
        return BUDGET_ENTER_AMOUNT
    return ConversationHandler.END


async def create_budget_amount_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip() if update.message else ""
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
    if not is_valid:
        await update.message.reply_text(error_msg, parse_mode=HTML_PARSE_MODE)
        return BUDGET_ENTER_AMOUNT

    user_id = await get_user_id(update, context)
    family_id = context.user_data.get("new_budget_family_id")
    category_id = context.user_data.get("new_budget_category_id")

    if not user_id or not family_id or not category_id:
        await MsgHandler.send_or_edit(update, "❌ Произошла ошибка. Попробуй снова.")
        return ConversationHandler.END

    async for session in get_db():
        limit = await crud.create_budget_limit(
            session,
            family_id=family_id,
            category_id=category_id,
            monthly_limit=amount,
            created_by_user_id=user_id,
        )
        await track_event(session, user_id=user_id, event_type=EVENT_BUDGET_CREATED)
        category = await crud.get_category_by_id(session, category_id)
        await session.commit()

        cat_name = safe_html(category.name) if category else "?"
        text = MSG_BUDGET_CREATED.format(
            limit=format_amount(amount), category=cat_name
        )
        buttons = [
            [("◀️ К лимитам", "budgets_list"), HOME_BUTTON],
        ]
        keyboard = build_inline_keyboard(buttons)
        await update.message.reply_text(text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard)

    for key in ("new_budget_family_id", "new_budget_category_id"):
        context.user_data.pop(key, None)
    return ConversationHandler.END


async def cancel_create_budget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    for key in ("new_budget_family_id", "new_budget_category_id"):
        context.user_data.pop(key, None)
    if update.message:
        keyboard = build_inline_keyboard([[("◀️ К лимитам", "budgets_list"), HOME_BUTTON]])
        await update.message.reply_text(
            "❌ Создание лимита отменено.", parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
        )
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# Edit budget (simple: re-enter amount)
# ---------------------------------------------------------------------------

EDIT_BUDGET_AMOUNT = 0


async def edit_budget_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        limit_id = int(query.data.replace("edit_budget_", ""))
        context.user_data["edit_budget_id"] = limit_id

        async for session in get_db():
            limit = await crud.get_budget_limit_by_id(session, limit_id)
            if not limit:
                await query.edit_message_text("❌ Лимит не найден.")
                return ConversationHandler.END
            cat_name = safe_html(limit.category.name) if limit.category else "?"

        await MsgHandler.send_or_edit(
            update, MSG_BUDGET_ENTER_NEW_AMOUNT.format(category=cat_name)
        )
        return EDIT_BUDGET_AMOUNT
    return ConversationHandler.END


async def edit_budget_amount_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip() if update.message else ""
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
    if not is_valid:
        await update.message.reply_text(error_msg, parse_mode=HTML_PARSE_MODE)
        return EDIT_BUDGET_AMOUNT

    limit_id = context.user_data.get("edit_budget_id")
    if not limit_id:
        await update.message.reply_text(
            "❌ Произошла ошибка. Начни заново.", parse_mode=HTML_PARSE_MODE
        )
        return ConversationHandler.END

    async for session in get_db():
        limit = await crud.update_budget_limit(session, limit_id, monthly_limit=amount)
        await session.commit()
        if limit:
            cat_name = safe_html(limit.category.name) if limit.category else "?"
            text_msg = MSG_BUDGET_UPDATED.format(
                category=cat_name, limit=format_amount(amount)
            )
            buttons = [[("◀️ К лимиту", f"budget_{limit_id}"), HOME_BUTTON]]
            keyboard = build_inline_keyboard(buttons)
            await update.message.reply_text(
                text_msg, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
            )
        else:
            await update.message.reply_text(
                "❌ Не удалось обновить лимит.", parse_mode=HTML_PARSE_MODE
            )

    context.user_data.pop("edit_budget_id", None)
    return ConversationHandler.END


# ===========================================================================
# Handler definitions
# ===========================================================================

budgets_command_handler = CommandHandler("budgets", budgets_command)

budgets_list_handler = CallbackQueryHandler(budgets_list_callback, pattern=r"^budgets_list$")

budgets_family_select_handler = CallbackQueryHandler(
    budgets_family_select, pattern=r"^budgets_fam_\d+$"
)

budget_detail_handler = CallbackQueryHandler(budget_detail, pattern=r"^budget_\d+$")

budget_delete_handler = CallbackQueryHandler(budget_delete, pattern=r"^budget_delete_\d+$")

budget_confirm_delete_handler = CallbackQueryHandler(
    budget_confirm_delete, pattern=r"^budget_confirm_delete_\d+$"
)

create_budget_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(create_budget_start, pattern=r"^create_budget_\d+$"),
    ],
    states={
        BUDGET_SELECT_FAMILY: [
            CallbackQueryHandler(
                create_budget_family_selected, pattern=r"^new_budget_fam_\d+$"
            ),
        ],
        BUDGET_SELECT_CATEGORY: [
            CallbackQueryHandler(
                create_budget_category_selected, pattern=r"^budget_cat_\d+$"
            ),
        ],
        BUDGET_ENTER_AMOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, create_budget_amount_received),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_budget),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(end_conversation_and_route, pattern=MAIN_NAV_PATTERN_BUDGETS),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)

edit_budget_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(edit_budget_start, pattern=r"^edit_budget_\d+$"),
    ],
    states={
        EDIT_BUDGET_AMOUNT: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, edit_budget_amount_received),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_budget),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(end_conversation_and_route, pattern=MAIN_NAV_PATTERN_BUDGETS),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_budget_limits.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/budgets.py tests/test_budget_limits.py
git commit -m "feat: add budget limits handler with list, detail, create, edit, delete"
```

---

### Task 7: Wire Budget Limits into Navigation, Menus, and Handler Registration

**Files:**
- Modify: `bot/handlers/navigation.py` (~line 34, add route)
- Modify: `bot/utils/keyboards.py` (~line 128, add to More menu)
- Modify: `bot/__init__.py` (register handlers)

- [ ] **Step 1: Add navigation route**

In `bot/handlers/navigation.py`, add to the `NAVIGATION_ROUTES` dict (after the `"goals"` entry, ~line 33):

```python
    "budgets": ("bot.handlers.budgets", "budgets_list_callback"),
```

- [ ] **Step 2: Add "Лимиты" to More menu**

In `bot/utils/keyboards.py`, in `get_more_menu_keyboard()`, add a budget button. Change line 128 from:

```python
        [("🏷️ Категории", "categories"), ("🎯 Цели", "goals_list")],
```

to:

```python
        [("🏷️ Категории", "categories"), ("🎯 Цели", "goals_list")],
        [("📊 Лимиты", "budgets_list")],
```

- [ ] **Step 3: Register handlers in `bot/__init__.py`**

Add the import (after the goals imports, ~line 137):

```python
        from bot.handlers.budgets import (
            budget_confirm_delete_handler,
            budget_delete_handler,
            budget_detail_handler,
            budgets_command_handler,
            budgets_family_select_handler,
            budgets_list_handler,
            create_budget_handler,
            edit_budget_handler,
        )
```

Register the command handler (add `budgets_command_handler` to the command handlers block, ~line 227):

```python
        register_handlers(
            start_handler,
            help_handler,
            settings_handler,
            family_settings_handler_cmd,
            about_handler,
            categories_handler,
            recent_operations_command_handler,
            goals_command_handler,
            budgets_command_handler,
        )
```

Register conversation handlers (add after `edit_goal_handler` in the conversation handlers block, ~line 248):

```python
            create_budget_handler,
            edit_budget_handler,
```

Register callback handlers (add after the goals callback handlers block, ~line 344):

```python
        # Register budget limits callback handlers
        app.add_handler(budgets_list_handler)
        app.add_handler(budgets_family_select_handler)
        app.add_handler(budget_detail_handler)
        app.add_handler(budget_delete_handler)
        app.add_handler(budget_confirm_delete_handler)
```

Also add `/budgets` to the BotFather commands in the `start()` method (~line 389):

```python
                    BotCommand("budgets", "Лимиты расходов"),
```

- [ ] **Step 4: Run full test suite**

Run: `pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/navigation.py bot/utils/keyboards.py bot/__init__.py
git commit -m "feat: wire budget limits into navigation, menus, and handler registration"
```

---

### Task 8: Alembic Migration

**Files:**
- Create: `alembic/versions/*_add_budget_limits.py`

- [ ] **Step 1: Generate the migration**

Run: `cd "/Users/kirillterskih/finance calculator" && make migrate MSG="add budget limits tables"`

- [ ] **Step 2: Verify the migration file was created**

Run: `ls -la alembic/versions/ | grep budget`
Expected: A new migration file ending with `_add_budget_limits_tables.py`

- [ ] **Step 3: Review the migration**

Read the generated file and verify it creates:
- `budget_limits` table with correct columns, unique constraint, and indexes
- `budget_notifications` table with correct columns, unique constraint, and indexes

- [ ] **Step 4: Run the migration**

Run: `make upgrade`
Expected: Migration applied successfully

- [ ] **Step 5: Commit**

```bash
git add alembic/versions/
git commit -m "migration: add budget_limits and budget_notifications tables"
```

---

### Task 9: Final Integration Test and Full Suite

- [ ] **Step 1: Run the full test suite**

Run: `pytest tests/ -v`
Expected: All tests PASS (both new and existing)

- [ ] **Step 2: Run lint and format**

Run: `make format && make lint`
Expected: No errors

- [ ] **Step 3: Fix any lint issues**

If `flake8` or `mypy` flag issues, fix them.

- [ ] **Step 4: Commit any fixes**

```bash
git add -A
git commit -m "fix: lint and formatting fixes for budget limits"
```
