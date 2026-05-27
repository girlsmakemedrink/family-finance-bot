# Recurring Transactions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add recurring transactions that automatically log monthly expenses/incomes (subscriptions, rent, salary) on a configurable day of the month.

**Architecture:** A `RecurringTransaction` model stores the template (amount, category, day-of-month, next run date). The hourly scheduler queries all due transactions, creates corresponding `Expense`/`Income` records, sends notifications, and advances the next run date. A Telegram handler provides CRUD via inline keyboards and conversation flows.

**Tech Stack:** SQLAlchemy 2.0 async, Alembic, python-telegram-bot ConversationHandler, pytest (asyncio_mode=auto)

---

## File Structure

| Action | File | Responsibility |
|--------|------|----------------|
| Modify | `bot/database/models.py` | Add `RecurringTransaction` model |
| Modify | `bot/database/crud.py` | Add CRUD + scheduler query functions |
| Modify | `bot/utils/constants.py` | Add messages, limits, analytics events |
| Modify | `bot/utils/analytics.py` | Add event constants |
| Modify | `bot/utils/navigation.py` | Add `STATE_RECURRING` |
| Modify | `bot/handlers/navigation.py` | Add route entry |
| Modify | `bot/utils/keyboards.py` | Add to "Ещё..." menu |
| Create | `bot/handlers/recurring.py` | Handler: list, detail, create, edit, toggle, delete |
| Modify | `bot/scheduler.py` | Add `check_and_execute_recurring_transactions` |
| Modify | `bot/__init__.py` | Register handlers and `/recurring` command |
| Create | `alembic/versions/xxx_add_recurring_transactions.py` | Migration |
| Create | `tests/test_recurring.py` | All tests |

---

### Task 1: Add RecurringTransaction Model

**Files:**
- Modify: `bot/database/models.py`
- Test: `tests/test_recurring.py`

- [ ] **Step 1: Write model test**

Create `tests/test_recurring.py` with the first test class:

```python
"""Tests for recurring transactions feature."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    Category,
    CategoryTypeEnum,
    Family,
    RecurringTransaction,
    User,
)


class TestRecurringTransactionModel:
    async def test_create_recurring_expense(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = RecurringTransaction(
            family_id=test_family.id,
            created_by_user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
            next_run_date=date(2026, 6, 15),
        )
        test_session.add(rt)
        await test_session.flush()

        assert rt.id is not None
        assert rt.amount == Decimal("1500")
        assert rt.is_active is True
        assert rt.last_run_date is None
        assert rt.transaction_type == CategoryTypeEnum.EXPENSE

    async def test_create_recurring_income(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = RecurringTransaction(
            family_id=test_family.id,
            created_by_user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.INCOME,
            amount=Decimal("150000"),
            description="Зарплата",
            day_of_month=1,
            next_run_date=date(2026, 6, 1),
        )
        test_session.add(rt)
        await test_session.flush()

        assert rt.id is not None
        assert rt.transaction_type == CategoryTypeEnum.INCOME
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringTransactionModel -v`
Expected: FAIL — `ImportError: cannot import name 'RecurringTransaction'`

- [ ] **Step 3: Add the model to `bot/database/models.py`**

Add after the `BudgetNotification` class at the bottom of the file:

```python
class RecurringTransaction(Base):
    __tablename__ = "recurring_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    transaction_type: Mapped[CategoryTypeEnum] = mapped_column(
        Enum(
            CategoryTypeEnum,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
            native_enum=False,
        ),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    day_of_month: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    next_run_date: Mapped[date] = mapped_column(Date, nullable=False)
    last_run_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    family: Mapped["Family"] = relationship("Family")
    created_by: Mapped["User"] = relationship("User")
    category: Mapped["Category"] = relationship("Category")

    __table_args__ = (
        Index("ix_recurring_family", "family_id"),
        Index("ix_recurring_family_active", "family_id", "is_active"),
        Index("ix_recurring_next_run", "next_run_date", "is_active"),
    )
```

Also add the `Date` import at the top of the file alongside the existing imports:

```python
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ...
)
```

And import `date` from `datetime`:

```python
from datetime import date, datetime
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringTransactionModel -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add bot/database/models.py tests/test_recurring.py
git commit -m "feat: add RecurringTransaction model"
```

---

### Task 2: Add Constants, Analytics Events, and Navigation State

**Files:**
- Modify: `bot/utils/constants.py`
- Modify: `bot/utils/analytics.py`
- Modify: `bot/utils/navigation.py`

- [ ] **Step 1: Add constants to `bot/utils/constants.py`**

Add after the Budget Limits section at the end of the file:

```python
# ============================================================================
# Recurring Transactions
# ============================================================================

MAX_RECURRING_PER_FAMILY = 20
MAX_DAY_OF_MONTH = 28

MSG_RECURRING_TITLE = "🔄 <b>Автоплатежи</b>"
MSG_RECURRING_EMPTY = (
    "Автоплатежей пока нет.\nДобавь подписки и регулярные платежи! 🔄"
)
MSG_RECURRING_NO_FAMILY = (
    "Для автоплатежей нужна семья. Создай или присоединись к семье."
)
MSG_RECURRING_CREATED = (
    "✅ Автоплатёж создан: {amount} → {category} (каждый {day}-й)"
)
MSG_RECURRING_DELETED = "🗑 Автоплатёж «{description}» удалён."
MSG_RECURRING_PAUSED = "⏸ Автоплатёж «{description}» приостановлен."
MSG_RECURRING_RESUMED = "▶️ Автоплатёж «{description}» возобновлён."
MSG_RECURRING_EXECUTED = "🔄 Автоматически записано: {icon} {category}: {amount}"
MSG_RECURRING_EXECUTED_DESC = (
    "🔄 Автоматически записано: {icon} {category}: {amount} — {description}"
)
MSG_RECURRING_SELECT_TYPE = "Что записывать автоматически?"
MSG_RECURRING_SELECT_CATEGORY = "Выбери категорию:"
MSG_RECURRING_ENTER_AMOUNT = "Введи сумму:"
MSG_RECURRING_ENTER_DESCRIPTION = (
    "Введи описание (или нажми «Пропустить»):"
)
MSG_RECURRING_SELECT_DAY = "В какой день месяца записывать? (1–28)"
MSG_RECURRING_CONFIRM_DELETE = "Удалить автоплатёж «{description}»?"
MSG_RECURRING_LIMIT_REACHED = "Максимум {limit} автоплатежей на семью."
MSG_RECURRING_SELECT_FAMILY = "Выбери семью для автоплатежей:"
MSG_RECURRING_EDIT_CHOOSE = "Что изменить в «{description}»?"
MSG_RECURRING_UPDATED = "✅ Автоплатёж обновлён."
MSG_RECURRING_INVALID_DAY = "❌ Введи число от 1 до 28."
```

- [ ] **Step 2: Add analytics events to `bot/utils/analytics.py`**

Add after the existing event constants:

```python
EVENT_RECURRING_CREATED = "recurring_created"
EVENT_RECURRING_EXECUTED = "recurring_executed"
```

- [ ] **Step 3: Add navigation state to `bot/utils/navigation.py`**

Add at the bottom of the file alongside the other `STATE_*` constants:

```python
STATE_RECURRING = "recurring"
```

- [ ] **Step 4: Run all tests to verify nothing is broken**

Run: `python3 -m pytest --tb=short -q`
Expected: All tests pass

- [ ] **Step 5: Commit**

```bash
git add bot/utils/constants.py bot/utils/analytics.py bot/utils/navigation.py
git commit -m "feat: add recurring transactions constants, analytics events, and nav state"
```

---

### Task 3: Add CRUD Functions

**Files:**
- Modify: `bot/database/crud.py`
- Test: `tests/test_recurring.py`

- [ ] **Step 1: Write CRUD tests**

Append to `tests/test_recurring.py`:

```python
from bot.database import crud


class TestRecurringCRUD:
    async def test_create_recurring_transaction(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
        )
        assert rt.id is not None
        assert rt.amount == Decimal("1500")
        assert rt.next_run_date is not None
        assert rt.next_run_date.day == 15
        assert rt.is_active is True

    async def test_get_recurring_transactions(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("500"),
            description="Spotify",
            day_of_month=1,
        )
        await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.INCOME,
            amount=Decimal("100000"),
            description="Зарплата",
            day_of_month=5,
        )
        items = await crud.get_recurring_transactions(test_session, test_family.id)
        assert len(items) == 2

    async def test_get_recurring_transaction_by_id(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("2000"),
            description="Gym",
            day_of_month=10,
        )
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        assert fetched is not None
        assert fetched.description == "Gym"

    async def test_update_recurring_transaction(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1000"),
            description="Old",
            day_of_month=20,
        )
        updated = await crud.update_recurring_transaction(
            test_session, rt.id, amount=Decimal("2000"), description="New"
        )
        assert updated.amount == Decimal("2000")
        assert updated.description == "New"

    async def test_delete_recurring_transaction(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("500"),
            description="Delete me",
            day_of_month=3,
        )
        result = await crud.delete_recurring_transaction(test_session, rt.id)
        assert result is True
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        assert fetched is None

    async def test_toggle_recurring_transaction(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("700"),
            description="Toggle me",
            day_of_month=8,
        )
        assert rt.is_active is True
        toggled = await crud.toggle_recurring_transaction(test_session, rt.id)
        assert toggled.is_active is False
        toggled2 = await crud.toggle_recurring_transaction(test_session, rt.id)
        assert toggled2.is_active is True

    async def test_get_due_recurring_transactions(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        today = date.today()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)

        # Due today
        rt1 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("100"),
            description="Due today",
            day_of_month=today.day if today.day <= 28 else 1,
        )
        # Override next_run_date to today
        rt1.next_run_date = today
        await test_session.flush()

        # Due yesterday (overdue)
        rt2 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("200"),
            description="Overdue",
            day_of_month=1,
        )
        rt2.next_run_date = yesterday
        await test_session.flush()

        # Due tomorrow (not yet)
        rt3 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("300"),
            description="Not yet",
            day_of_month=1,
        )
        rt3.next_run_date = tomorrow
        await test_session.flush()

        # Inactive (should not appear)
        rt4 = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("400"),
            description="Inactive",
            day_of_month=1,
        )
        rt4.next_run_date = today
        rt4.is_active = False
        await test_session.flush()

        due = await crud.get_due_recurring_transactions(test_session, today)
        assert len(due) == 2
        descriptions = {r.description for r in due}
        assert descriptions == {"Due today", "Overdue"}

    async def test_count_recurring_transactions(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        for i in range(3):
            await crud.create_recurring_transaction(
                test_session,
                family_id=test_family.id,
                user_id=test_user.id,
                category_id=test_category.id,
                transaction_type=CategoryTypeEnum.EXPENSE,
                amount=Decimal("100"),
                description=f"RT {i}",
                day_of_month=i + 1,
            )
        count = await crud.count_recurring_transactions(test_session, test_family.id)
        assert count == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringCRUD -v`
Expected: FAIL — `AttributeError: module 'bot.database.crud' has no attribute 'create_recurring_transaction'`

- [ ] **Step 3: Implement CRUD functions in `bot/database/crud.py`**

Add at the bottom of the file (after the Budget Limit CRUD section), importing `RecurringTransaction` in the model imports at the top of the file:

First, add `RecurringTransaction` to the imports at the top of `crud.py` where other models are imported (e.g., `from bot.database.models import ...`). Also add `from datetime import date` if not already imported, and `from sqlalchemy import Date` if needed.

Then add these functions at the bottom:

```python
# ============================================================================
# Recurring Transaction CRUD operations
# ============================================================================


def _compute_next_run_date(day_of_month: int) -> "date":
    """Compute the next run date for a recurring transaction.

    If today is before the target day this month, return this month's date.
    Otherwise, return next month's date.
    """
    from datetime import date as date_type

    today = date_type.today()
    try:
        candidate = today.replace(day=day_of_month)
    except ValueError:
        candidate = today.replace(day=28)
    if candidate <= today:
        month = today.month + 1
        year = today.year
        if month > 12:
            month = 1
            year += 1
        candidate = date_type(year, month, day_of_month)
    return candidate


def _advance_next_run_date(current: "date", day_of_month: int) -> "date":
    """Advance a run date by one month."""
    from datetime import date as date_type

    month = current.month + 1
    year = current.year
    if month > 12:
        month = 1
        year += 1
    return date_type(year, month, day_of_month)


async def create_recurring_transaction(
    session: AsyncSession,
    family_id: int,
    user_id: int,
    category_id: int,
    transaction_type: "CategoryTypeEnum",
    amount: Decimal,
    description: Optional[str],
    day_of_month: int,
) -> "RecurringTransaction":
    try:
        from bot.database.models import RecurringTransaction

        rt = RecurringTransaction(
            family_id=family_id,
            created_by_user_id=user_id,
            category_id=category_id,
            transaction_type=transaction_type,
            amount=Decimal(str(amount)),
            description=description,
            day_of_month=day_of_month,
            next_run_date=_compute_next_run_date(day_of_month),
        )
        session.add(rt)
        await session.flush()
        logger.info(f"Created recurring transaction id={rt.id}")
        return rt
    except Exception as e:
        logger.error(f"Error creating recurring transaction: {e}")
        raise


async def get_recurring_transactions(
    session: AsyncSession,
    family_id: int,
) -> List["RecurringTransaction"]:
    try:
        from bot.database.models import RecurringTransaction

        result = await session.execute(
            select(RecurringTransaction)
            .options(
                selectinload(RecurringTransaction.category),
                selectinload(RecurringTransaction.created_by),
            )
            .where(RecurringTransaction.family_id == family_id)
            .order_by(RecurringTransaction.day_of_month)
        )
        return list(result.scalars().all())
    except Exception as e:
        logger.error(f"Error getting recurring transactions: {e}")
        raise


async def get_recurring_transaction(
    session: AsyncSession,
    recurring_id: int,
) -> Optional["RecurringTransaction"]:
    try:
        from bot.database.models import RecurringTransaction

        result = await session.execute(
            select(RecurringTransaction)
            .options(
                selectinload(RecurringTransaction.category),
                selectinload(RecurringTransaction.created_by),
                selectinload(RecurringTransaction.family),
            )
            .where(RecurringTransaction.id == recurring_id)
        )
        return result.scalar_one_or_none()
    except Exception as e:
        logger.error(f"Error getting recurring transaction {recurring_id}: {e}")
        raise


async def update_recurring_transaction(
    session: AsyncSession,
    recurring_id: int,
    **kwargs,
) -> Optional["RecurringTransaction"]:
    try:
        rt = await get_recurring_transaction(session, recurring_id)
        if not rt:
            return None
        allowed = {"amount", "description", "category_id", "day_of_month"}
        for key, value in kwargs.items():
            if key in allowed:
                setattr(rt, key, value)
        if "day_of_month" in kwargs:
            rt.next_run_date = _compute_next_run_date(kwargs["day_of_month"])
        await session.flush()
        logger.info(f"Updated recurring transaction {recurring_id}: {kwargs}")
        return rt
    except Exception as e:
        logger.error(f"Error updating recurring transaction {recurring_id}: {e}")
        raise


async def delete_recurring_transaction(
    session: AsyncSession,
    recurring_id: int,
) -> bool:
    try:
        rt = await get_recurring_transaction(session, recurring_id)
        if not rt:
            return False
        await session.delete(rt)
        await session.flush()
        logger.info(f"Deleted recurring transaction {recurring_id}")
        return True
    except Exception as e:
        logger.error(f"Error deleting recurring transaction {recurring_id}: {e}")
        raise


async def toggle_recurring_transaction(
    session: AsyncSession,
    recurring_id: int,
) -> Optional["RecurringTransaction"]:
    try:
        rt = await get_recurring_transaction(session, recurring_id)
        if not rt:
            return None
        rt.is_active = not rt.is_active
        if rt.is_active:
            rt.next_run_date = _compute_next_run_date(rt.day_of_month)
        await session.flush()
        logger.info(
            f"Toggled recurring transaction {recurring_id}: "
            f"is_active={rt.is_active}"
        )
        return rt
    except Exception as e:
        logger.error(f"Error toggling recurring transaction {recurring_id}: {e}")
        raise


async def get_due_recurring_transactions(
    session: AsyncSession,
    today: "date",
) -> List["RecurringTransaction"]:
    try:
        from bot.database.models import RecurringTransaction

        result = await session.execute(
            select(RecurringTransaction)
            .options(
                selectinload(RecurringTransaction.category),
                selectinload(RecurringTransaction.created_by),
                selectinload(RecurringTransaction.family),
            )
            .where(
                RecurringTransaction.is_active == True,
                RecurringTransaction.next_run_date <= today,
            )
        )
        return list(result.scalars().all())
    except Exception as e:
        logger.error(f"Error getting due recurring transactions: {e}")
        raise


async def count_recurring_transactions(
    session: AsyncSession,
    family_id: int,
) -> int:
    from sqlalchemy import func

    try:
        from bot.database.models import RecurringTransaction

        result = await session.execute(
            select(func.count(RecurringTransaction.id)).where(
                RecurringTransaction.family_id == family_id,
            )
        )
        return result.scalar() or 0
    except Exception as e:
        logger.error(
            f"Error counting recurring transactions for family {family_id}: {e}"
        )
        raise
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringCRUD -v`
Expected: PASS (9 tests)

- [ ] **Step 5: Commit**

```bash
git add bot/database/crud.py tests/test_recurring.py
git commit -m "feat: add recurring transaction CRUD functions with tests"
```

---

### Task 4: Add Scheduler Execution

**Files:**
- Modify: `bot/scheduler.py`
- Test: `tests/test_recurring.py`

- [ ] **Step 1: Write scheduler test**

Append to `tests/test_recurring.py`:

```python
from unittest.mock import AsyncMock, MagicMock, patch

from bot.database.models import Expense, Income


class TestRecurringScheduler:
    async def test_execute_recurring_creates_expense(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category, test_family_member,
    ):
        """When a recurring expense is due, it should create an Expense record."""
        today = date.today()
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=today.day if today.day <= 28 else 1,
        )
        rt.next_run_date = today
        await test_session.flush()
        await test_session.commit()

        from bot.scheduler import execute_single_recurring

        mock_bot = AsyncMock()
        result = await execute_single_recurring(test_session, rt, today, mock_bot)
        assert result is True

        # Verify expense was created
        from sqlalchemy import select as sa_select
        expenses = (await test_session.execute(
            sa_select(Expense).where(
                Expense.family_id == test_family.id,
                Expense.description == "Netflix",
            )
        )).scalars().all()
        assert len(expenses) == 1
        assert expenses[0].amount == Decimal("1500")

        # Verify next_run_date was advanced
        await test_session.refresh(rt)
        assert rt.last_run_date == today
        assert rt.next_run_date > today

    async def test_execute_recurring_creates_income(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category, test_family_member,
    ):
        """When a recurring income is due, it should create an Income record."""
        today = date.today()
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.INCOME,
            amount=Decimal("100000"),
            description="Зарплата",
            day_of_month=today.day if today.day <= 28 else 1,
        )
        rt.next_run_date = today
        await test_session.flush()
        await test_session.commit()

        from bot.scheduler import execute_single_recurring

        mock_bot = AsyncMock()
        result = await execute_single_recurring(test_session, rt, today, mock_bot)
        assert result is True

        from sqlalchemy import select as sa_select
        incomes = (await test_session.execute(
            sa_select(Income).where(
                Income.family_id == test_family.id,
                Income.description == "Зарплата",
            )
        )).scalars().all()
        assert len(incomes) == 1
        assert incomes[0].amount == Decimal("100000")

    async def test_deduplication_skips_already_run(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category, test_family_member,
    ):
        """If last_run_date == today, skip execution."""
        today = date.today()
        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("500"),
            description="Already ran",
            day_of_month=1,
        )
        rt.next_run_date = today
        rt.last_run_date = today
        await test_session.flush()
        await test_session.commit()

        from bot.scheduler import execute_single_recurring

        mock_bot = AsyncMock()
        result = await execute_single_recurring(test_session, rt, today, mock_bot)
        assert result is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringScheduler -v`
Expected: FAIL — `ImportError: cannot import name 'execute_single_recurring'`

- [ ] **Step 3: Implement scheduler functions in `bot/scheduler.py`**

Add these functions before the existing `run_scheduler` function:

```python
async def execute_single_recurring(
    session, rt, today, bot: Bot
) -> bool:
    """Execute a single recurring transaction. Returns True if executed."""
    if rt.last_run_date == today:
        return False

    from bot.database.models import CategoryTypeEnum

    if rt.transaction_type == CategoryTypeEnum.EXPENSE:
        await crud.create_expense(
            session,
            user_id=rt.created_by_user_id,
            family_id=rt.family_id,
            category_id=rt.category_id,
            amount=float(rt.amount),
            description=rt.description,
        )
    else:
        await crud.create_income(
            session,
            user_id=rt.created_by_user_id,
            family_id=rt.family_id,
            category_id=rt.category_id,
            amount=float(rt.amount),
            description=rt.description,
        )

    # Advance dates
    from bot.database.crud import _advance_next_run_date

    rt.last_run_date = today
    rt.next_run_date = _advance_next_run_date(rt.next_run_date, rt.day_of_month)
    await session.flush()

    # Send notification
    icon = rt.category.icon if rt.category else "📦"
    cat_name = rt.category.name if rt.category else "?"
    if rt.description:
        text = MSG_RECURRING_EXECUTED_DESC.format(
            icon=icon,
            category=cat_name,
            amount=format_amount(rt.amount),
            description=rt.description,
        )
    else:
        text = MSG_RECURRING_EXECUTED.format(
            icon=icon,
            category=cat_name,
            amount=format_amount(rt.amount),
        )

    try:
        await bot.send_message(
            chat_id=rt.created_by.telegram_id,
            text=text,
            parse_mode=HTML_PARSE_MODE,
        )
    except TelegramError as e:
        logger.warning(f"Failed to notify user {rt.created_by_user_id}: {e}")

    # Check budget for expenses
    if rt.transaction_type == CategoryTypeEnum.EXPENSE:
        try:
            from bot.utils.budget_checker import check_budget_after_expense

            await check_budget_after_expense(
                bot, session, rt.family_id, rt.category_id
            )
        except Exception as e:
            logger.warning(f"Budget check failed for recurring {rt.id}: {e}")

    # Track analytics
    try:
        from bot.utils.analytics import EVENT_RECURRING_EXECUTED, track_event

        await track_event(
            session,
            user_id=rt.created_by_user_id,
            event_type=EVENT_RECURRING_EXECUTED,
        )
    except Exception:
        pass

    return True


async def check_and_execute_recurring_transactions(bot: Bot) -> None:
    """Check and execute all due recurring transactions."""
    from datetime import date as date_type

    today = date_type.today()
    logger.info(f"Checking recurring transactions for {today}")

    async for session in get_db():
        try:
            due = await crud.get_due_recurring_transactions(session, today)
            logger.info(f"Found {len(due)} due recurring transactions")

            executed = 0
            for rt in due:
                try:
                    result = await execute_single_recurring(session, rt, today, bot)
                    if result:
                        executed += 1
                except Exception as e:
                    logger.error(f"Error executing recurring {rt.id}: {e}")

            await session.commit()
            logger.info(f"Recurring transactions: executed {executed}/{len(due)}")
        except Exception as e:
            logger.error(
                f"Error in check_and_execute_recurring_transactions: {e}",
                exc_info=True,
            )
```

Also add the new imports at the top of `scheduler.py`:

```python
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MSG_RECURRING_EXECUTED,
    MSG_RECURRING_EXECUTED_DESC,
    TELEGRAM_MAX_MESSAGE_LENGTH,
)
```

And add the call in the `run_scheduler` loop (inside the `while True` block, after the daily digests call):

```python
await check_and_execute_recurring_transactions(bot)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringScheduler -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Run all tests**

Run: `python3 -m pytest --tb=short -q`
Expected: All pass

- [ ] **Step 6: Commit**

```bash
git add bot/scheduler.py tests/test_recurring.py
git commit -m "feat: add scheduler execution for recurring transactions"
```

---

### Task 5: Create Handler Module

**Files:**
- Create: `bot/handlers/recurring.py`
- Test: `tests/test_recurring.py`

- [ ] **Step 1: Write handler test for list rendering**

Append to `tests/test_recurring.py`:

```python
class TestRecurringHandler:
    async def test_build_recurring_list_text_empty(self):
        from bot.handlers.recurring import _build_recurring_list_text

        text = _build_recurring_list_text([], "Test Family")
        assert "Автоплатежи" in text
        assert "Автоплатежей пока нет" in text

    async def test_build_recurring_list_text_with_items(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        from bot.handlers.recurring import _build_recurring_list_text

        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
        )
        # Eagerly load category
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        text = _build_recurring_list_text([fetched], "Test Family")
        assert "Netflix" in text
        assert "1 500" in text or "1500" in text
        assert "15" in text

    async def test_build_recurring_detail_text(
        self, test_session: AsyncSession, test_user: User, test_family: Family,
        test_category: Category,
    ):
        from bot.handlers.recurring import _build_recurring_detail_text

        rt = await crud.create_recurring_transaction(
            test_session,
            family_id=test_family.id,
            user_id=test_user.id,
            category_id=test_category.id,
            transaction_type=CategoryTypeEnum.EXPENSE,
            amount=Decimal("1500"),
            description="Netflix",
            day_of_month=15,
        )
        fetched = await crud.get_recurring_transaction(test_session, rt.id)
        text = _build_recurring_detail_text(fetched)
        assert "Netflix" in text
        assert "15" in text
        assert "Расход" in text or "расход" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringHandler -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'bot.handlers.recurring'`

- [ ] **Step 3: Create `bot/handlers/recurring.py`**

```python
"""Recurring transactions handlers for the Family Finance Bot.

Covers: listing recurring transactions, creating (conversation flow),
viewing details, editing (conversation flow), toggling active/paused,
and deleting.
"""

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
from bot.utils.analytics import EVENT_RECURRING_CREATED, track_event
from bot.utils.constants import (
    HTML_PARSE_MODE,
    MAX_DAY_OF_MONTH,
    MAX_RECURRING_PER_FAMILY,
    MSG_RECURRING_CONFIRM_DELETE,
    MSG_RECURRING_CREATED,
    MSG_RECURRING_DELETED,
    MSG_RECURRING_EDIT_CHOOSE,
    MSG_RECURRING_EMPTY,
    MSG_RECURRING_ENTER_AMOUNT,
    MSG_RECURRING_ENTER_DESCRIPTION,
    MSG_RECURRING_INVALID_DAY,
    MSG_RECURRING_LIMIT_REACHED,
    MSG_RECURRING_NO_FAMILY,
    MSG_RECURRING_PAUSED,
    MSG_RECURRING_RESUMED,
    MSG_RECURRING_SELECT_CATEGORY,
    MSG_RECURRING_SELECT_DAY,
    MSG_RECURRING_SELECT_FAMILY,
    MSG_RECURRING_SELECT_TYPE,
    MSG_RECURRING_TITLE,
    MSG_RECURRING_UPDATED,
)
from bot.utils.formatters import format_amount
from bot.utils.helpers import (
    end_conversation_and_route,
    end_conversation_silently,
    get_user_id,
    safe_html,
)
from bot.utils.keyboards import HOME_BUTTON, build_inline_keyboard
from bot.utils.message_utils import MessageHandler as MsgHandler, ValidationHelper
from bot.utils.navigation import NavigationManager, STATE_RECURRING

logger = logging.getLogger(__name__)

# Conversation states
(
    RC_SELECT_FAMILY,
    RC_SELECT_TYPE,
    RC_SELECT_CATEGORY,
    RC_ENTER_AMOUNT,
    RC_ENTER_DESCRIPTION,
    RC_SELECT_DAY,
) = range(6)

EDIT_WAITING_VALUE = 0

MAIN_NAV_PATTERN = (
    "^(start|categories|settings|help|add_expense|add_income|my_expenses|"
    "family_expenses|my_families|create_family|join_family|family_settings|"
    "stats_start|quick_expense|search|goals|budgets_list|recurring_list)$"
)


# ===========================================================================
# Helper functions
# ===========================================================================


def _build_recurring_list_text(items: list, family_name: str) -> str:
    if not items:
        return (
            f"{MSG_RECURRING_TITLE}\n"
            f"<b>{safe_html(family_name)}</b>\n\n"
            f"{MSG_RECURRING_EMPTY}"
        )

    lines = [f"{MSG_RECURRING_TITLE}\n<b>{safe_html(family_name)}</b>\n"]

    for rt in items:
        icon = rt.category.icon if rt.category else "📦"
        cat_name = rt.category.name if rt.category else "?"
        desc = f" — {safe_html(rt.description)}" if rt.description else ""
        status = "⏸" if not rt.is_active else ""
        type_icon = "💸" if rt.transaction_type == CategoryTypeEnum.EXPENSE else "💰"
        lines.append(
            f"{type_icon} {icon} <b>{safe_html(cat_name)}</b>: "
            f"{format_amount(rt.amount)}{desc} "
            f"(каждый {rt.day_of_month}-й) {status}"
        )

    return "\n".join(lines)


def _build_recurring_list_keyboard(items: list, family_id: int):
    buttons = []
    for rt in items:
        icon = rt.category.icon if rt.category else "📦"
        desc = rt.description or rt.category.name if rt.category else "?"
        label = f"{icon} {desc}: {format_amount(rt.amount)}"
        if len(label) > 40:
            label = label[:37] + "..."
        buttons.append([(label, f"recurring_{rt.id}")])

    buttons.append([("➕ Новый автоплатёж", f"recurring_create_{family_id}")])
    buttons.append([HOME_BUTTON])
    return build_inline_keyboard(buttons)


def _build_recurring_detail_text(rt) -> str:
    icon = rt.category.icon if rt.category else "📦"
    cat_name = rt.category.name if rt.category else "?"
    type_str = "Расход" if rt.transaction_type == CategoryTypeEnum.EXPENSE else "Доход"
    status_str = "⏸ Приостановлен" if not rt.is_active else "✅ Активен"
    desc = safe_html(rt.description) if rt.description else "—"
    created_by = safe_html(rt.created_by.name) if rt.created_by else "—"
    family_name = safe_html(rt.family.name) if rt.family else "—"
    next_run = rt.next_run_date.strftime("%d.%m.%Y") if rt.next_run_date else "—"
    last_run = rt.last_run_date.strftime("%d.%m.%Y") if rt.last_run_date else "—"

    return (
        f"🔄 <b>{icon} {safe_html(cat_name)}</b>\n\n"
        f"📋 Тип: {type_str}\n"
        f"💰 Сумма: <b>{format_amount(rt.amount)}</b>\n"
        f"📝 Описание: {desc}\n"
        f"📅 День месяца: <b>{rt.day_of_month}</b>\n"
        f"📊 Статус: {status_str}\n"
        f"👤 Создал: {created_by}\n"
        f"👨‍👩‍👧‍👦 Семья: {family_name}\n\n"
        f"▶️ Следующий запуск: {next_run}\n"
        f"✅ Последний запуск: {last_run}"
    )


def _build_recurring_detail_keyboard(rt):
    buttons = []
    if rt.is_active:
        buttons.append([("✏️ Изменить", f"recurring_edit_{rt.id}")])
        buttons.append([("⏸ Приостановить", f"recurring_toggle_{rt.id}")])
    else:
        buttons.append([("▶️ Возобновить", f"recurring_toggle_{rt.id}")])

    buttons.append([("🗑 Удалить", f"recurring_delete_{rt.id}")])
    buttons.append([("◀️ Назад", "recurring_list"), HOME_BUTTON])
    return build_inline_keyboard(buttons)


# ===========================================================================
# List handlers
# ===========================================================================


async def recurring_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    user_id = await get_user_id(update, context)
    if not user_id:
        await MsgHandler.send_or_edit(update, MSG_RECURRING_NO_FAMILY)
        return

    async for session in get_db():
        families = await crud.get_user_families(session, user_id)

        if not families:
            await MsgHandler.send_or_edit(update, MSG_RECURRING_NO_FAMILY)
            return

        if len(families) == 1:
            context.user_data["recurring_family_id"] = families[0].id
            await _show_recurring(update, context, families[0].id)
        else:
            buttons = [
                [(safe_html(fam.name), f"recurring_fam_{fam.id}")]
                for fam in families
            ]
            buttons.append([HOME_BUTTON])
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update, MSG_RECURRING_SELECT_FAMILY, reply_markup=keyboard
            )


async def recurring_list_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()

    family_id = context.user_data.get("recurring_family_id")
    if not family_id:
        await recurring_command(update, context)
        return

    await _show_recurring(update, context, family_id)


async def _show_recurring(
    update: Update, context: ContextTypes.DEFAULT_TYPE, family_id: int
) -> None:
    NavigationManager.push_state(context, STATE_RECURRING)
    context.user_data["recurring_family_id"] = family_id

    async for session in get_db():
        family = await crud.get_family_by_id(session, family_id)
        if not family:
            await MsgHandler.send_or_edit(update, MSG_RECURRING_NO_FAMILY)
            return

        items = await crud.get_recurring_transactions(session, family_id)
        text = _build_recurring_list_text(items, family.name)

        if not items:
            buttons = [
                [("➕ Создать автоплатёж", f"recurring_create_{family_id}")],
                [HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
        else:
            keyboard = _build_recurring_list_keyboard(items, family_id)

        await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def recurring_family_select(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        family_id = int(query.data.replace("recurring_fam_", ""))
        context.user_data["recurring_family_id"] = family_id
        await _show_recurring(update, context, family_id)


# ===========================================================================
# Detail handler
# ===========================================================================


async def recurring_detail(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_", ""))

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return

            text = _build_recurring_detail_text(rt)
            keyboard = _build_recurring_detail_keyboard(rt)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


# ===========================================================================
# Toggle handler
# ===========================================================================


async def recurring_toggle(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_toggle_", ""))

        async for session in get_db():
            rt = await crud.toggle_recurring_transaction(session, recurring_id)
            await session.commit()

            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return

            desc = safe_html(rt.description or "?")
            if rt.is_active:
                notice = MSG_RECURRING_RESUMED.format(description=desc)
            else:
                notice = MSG_RECURRING_PAUSED.format(description=desc)

            text = _build_recurring_detail_text(rt)
            keyboard = _build_recurring_detail_keyboard(rt)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


# ===========================================================================
# Delete handlers
# ===========================================================================


async def recurring_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_delete_", ""))

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return

            desc = safe_html(rt.description or "?")
            text = MSG_RECURRING_CONFIRM_DELETE.format(description=desc)
            buttons = [
                [
                    ("✅ Да, удалить", f"recurring_confirm_delete_{recurring_id}"),
                    ("❌ Отмена", f"recurring_{recurring_id}"),
                ]
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)


async def recurring_confirm_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_confirm_delete_", ""))

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            desc = safe_html(rt.description or "?") if rt else "?"
            deleted = await crud.delete_recurring_transaction(session, recurring_id)
            await session.commit()

            if deleted:
                family_id = context.user_data.get("recurring_family_id")
                if family_id:
                    await _show_recurring(update, context, family_id)
            else:
                await query.edit_message_text("❌ Автоплатёж не найден.")


# ===========================================================================
# Create ConversationHandler flow
# ===========================================================================


async def create_recurring_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        match = re.search(r"recurring_create_(\d+)", query.data)
        if match:
            family_id = int(match.group(1))
            context.user_data["new_recurring_family_id"] = family_id
            context.user_data["recurring_family_id"] = family_id

            # Check limit
            async for session in get_db():
                count = await crud.count_recurring_transactions(session, family_id)
                if count >= MAX_RECURRING_PER_FAMILY:
                    await MsgHandler.send_or_edit(
                        update,
                        MSG_RECURRING_LIMIT_REACHED.format(
                            limit=MAX_RECURRING_PER_FAMILY
                        ),
                    )
                    return ConversationHandler.END

            buttons = [
                [("💸 Расход", "recurring_type_expense")],
                [("💰 Доход", "recurring_type_income")],
                [("❌ Отмена", "recurring_list")],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(
                update, MSG_RECURRING_SELECT_TYPE, reply_markup=keyboard
            )
            return RC_SELECT_TYPE

    return ConversationHandler.END


async def create_type_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        if query.data == "recurring_type_expense":
            context.user_data["new_recurring_type"] = CategoryTypeEnum.EXPENSE
            cat_type = CategoryTypeEnum.EXPENSE
        else:
            context.user_data["new_recurring_type"] = CategoryTypeEnum.INCOME
            cat_type = CategoryTypeEnum.INCOME

        family_id = context.user_data.get("new_recurring_family_id")
        async for session in get_db():
            from bot.database.models import Category
            from sqlalchemy import select, or_

            result = await session.execute(
                select(Category).where(
                    Category.category_type == cat_type,
                    or_(
                        Category.family_id == family_id,
                        Category.is_default == True,
                    ),
                ).order_by(Category.name)
            )
            categories = list(result.scalars().all())

        if not categories:
            await MsgHandler.send_or_edit(update, "❌ Нет доступных категорий.")
            return ConversationHandler.END

        buttons = []
        for cat in categories:
            buttons.append(
                [(f"{cat.icon} {cat.name}", f"recurring_cat_{cat.id}")]
            )
        buttons.append([("❌ Отмена", "recurring_list")])
        keyboard = build_inline_keyboard(buttons)
        await MsgHandler.send_or_edit(
            update, MSG_RECURRING_SELECT_CATEGORY, reply_markup=keyboard
        )
        return RC_SELECT_CATEGORY

    return ConversationHandler.END


async def create_category_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        category_id = int(query.data.replace("recurring_cat_", ""))
        context.user_data["new_recurring_category_id"] = category_id
        await MsgHandler.send_or_edit(update, MSG_RECURRING_ENTER_AMOUNT)
        return RC_ENTER_AMOUNT

    return ConversationHandler.END


async def create_amount_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    text = update.message.text.strip() if update.message else ""
    is_valid, error_msg, amount = ValidationHelper.validate_amount(text)

    if not is_valid:
        await update.message.reply_text(error_msg, parse_mode=HTML_PARSE_MODE)
        return RC_ENTER_AMOUNT

    context.user_data["new_recurring_amount"] = amount
    buttons = [[("⏭ Пропустить", "recurring_skip_desc")]]
    keyboard = build_inline_keyboard(buttons)
    await update.message.reply_text(
        MSG_RECURRING_ENTER_DESCRIPTION,
        parse_mode=HTML_PARSE_MODE,
        reply_markup=keyboard,
    )
    return RC_ENTER_DESCRIPTION


async def create_description_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    text = update.message.text.strip() if update.message else ""
    context.user_data["new_recurring_description"] = text
    await update.message.reply_text(
        MSG_RECURRING_SELECT_DAY, parse_mode=HTML_PARSE_MODE
    )
    return RC_SELECT_DAY


async def create_skip_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query:
        await query.answer()
    context.user_data["new_recurring_description"] = None
    await MsgHandler.send_or_edit(update, MSG_RECURRING_SELECT_DAY)
    return RC_SELECT_DAY


async def create_day_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    text = update.message.text.strip() if update.message else ""
    try:
        day = int(text)
    except ValueError:
        await update.message.reply_text(
            MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE
        )
        return RC_SELECT_DAY

    if day < 1 or day > MAX_DAY_OF_MONTH:
        await update.message.reply_text(
            MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE
        )
        return RC_SELECT_DAY

    user_id = await get_user_id(update, context)
    family_id = context.user_data.get("new_recurring_family_id")
    category_id = context.user_data.get("new_recurring_category_id")
    amount = context.user_data.get("new_recurring_amount", Decimal("0"))
    description = context.user_data.get("new_recurring_description")
    txn_type = context.user_data.get("new_recurring_type", CategoryTypeEnum.EXPENSE)

    if not user_id or not family_id or not category_id:
        await update.message.reply_text(
            "❌ Произошла ошибка. Попробуй снова.", parse_mode=HTML_PARSE_MODE
        )
        return ConversationHandler.END

    async for session in get_db():
        rt = await crud.create_recurring_transaction(
            session,
            family_id=family_id,
            user_id=user_id,
            category_id=category_id,
            transaction_type=txn_type,
            amount=amount,
            description=description,
            day_of_month=day,
        )
        await track_event(
            session, user_id=user_id, event_type=EVENT_RECURRING_CREATED
        )
        await session.commit()

        cat_name = rt.category.name if rt.category else "?"
        text = MSG_RECURRING_CREATED.format(
            amount=format_amount(amount),
            category=safe_html(cat_name),
            day=day,
        )
        buttons = [
            [("◀️ К автоплатежам", "recurring_list"), HOME_BUTTON],
        ]
        keyboard = build_inline_keyboard(buttons)
        await update.message.reply_text(
            text, parse_mode=HTML_PARSE_MODE, reply_markup=keyboard
        )

    for key in (
        "new_recurring_family_id",
        "new_recurring_type",
        "new_recurring_category_id",
        "new_recurring_amount",
        "new_recurring_description",
    ):
        context.user_data.pop(key, None)

    return ConversationHandler.END


async def cancel_create_recurring(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    for key in (
        "new_recurring_family_id",
        "new_recurring_type",
        "new_recurring_category_id",
        "new_recurring_amount",
        "new_recurring_description",
    ):
        context.user_data.pop(key, None)

    if update.message:
        keyboard = build_inline_keyboard(
            [[("◀️ К автоплатежам", "recurring_list"), HOME_BUTTON]]
        )
        await update.message.reply_text(
            "❌ Создание автоплатежа отменено.",
            parse_mode=HTML_PARSE_MODE,
            reply_markup=keyboard,
        )
    return ConversationHandler.END


# ===========================================================================
# Edit ConversationHandler flow
# ===========================================================================


async def edit_recurring_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        recurring_id = int(query.data.replace("recurring_edit_", ""))
        context.user_data["edit_recurring_id"] = recurring_id

        async for session in get_db():
            rt = await crud.get_recurring_transaction(session, recurring_id)
            if not rt:
                await query.edit_message_text("❌ Автоплатёж не найден.")
                return ConversationHandler.END

            desc = safe_html(rt.description or "?")
            text = MSG_RECURRING_EDIT_CHOOSE.format(description=desc)
            buttons = [
                [("💰 Сумма", "edit_recurring_field_amount")],
                [("📝 Описание", "edit_recurring_field_description")],
                [("📅 День месяца", "edit_recurring_field_day")],
                [("❌ Отмена", f"recurring_{recurring_id}"), HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await MsgHandler.send_or_edit(update, text, reply_markup=keyboard)
            return EDIT_WAITING_VALUE

    return ConversationHandler.END


async def edit_field_selected(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query:
        return EDIT_WAITING_VALUE

    await query.answer()
    data = query.data

    if data == "edit_recurring_field_amount":
        context.user_data["edit_recurring_field"] = "amount"
        await MsgHandler.send_or_edit(update, "💰 Введи новую сумму:")
        return EDIT_WAITING_VALUE
    elif data == "edit_recurring_field_description":
        context.user_data["edit_recurring_field"] = "description"
        await MsgHandler.send_or_edit(update, "📝 Введи новое описание:")
        return EDIT_WAITING_VALUE
    elif data == "edit_recurring_field_day":
        context.user_data["edit_recurring_field"] = "day_of_month"
        await MsgHandler.send_or_edit(update, MSG_RECURRING_SELECT_DAY)
        return EDIT_WAITING_VALUE

    return EDIT_WAITING_VALUE


async def edit_value_received(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    text = update.message.text.strip() if update.message else ""
    recurring_id = context.user_data.get("edit_recurring_id")
    field = context.user_data.get("edit_recurring_field")

    if not recurring_id or not field:
        await update.message.reply_text(
            "❌ Произошла ошибка. Начни заново.", parse_mode=HTML_PARSE_MODE
        )
        return ConversationHandler.END

    update_kwargs = {}

    if field == "amount":
        is_valid, error_msg, amount = ValidationHelper.validate_amount(text)
        if not is_valid:
            await update.message.reply_text(error_msg, parse_mode=HTML_PARSE_MODE)
            return EDIT_WAITING_VALUE
        update_kwargs["amount"] = amount
    elif field == "description":
        update_kwargs["description"] = text
    elif field == "day_of_month":
        try:
            day = int(text)
        except ValueError:
            await update.message.reply_text(
                MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE
            )
            return EDIT_WAITING_VALUE
        if day < 1 or day > MAX_DAY_OF_MONTH:
            await update.message.reply_text(
                MSG_RECURRING_INVALID_DAY, parse_mode=HTML_PARSE_MODE
            )
            return EDIT_WAITING_VALUE
        update_kwargs["day_of_month"] = day

    async for session in get_db():
        rt = await crud.update_recurring_transaction(
            session, recurring_id, **update_kwargs
        )
        await session.commit()

        if rt:
            buttons = [
                [("◀️ К автоплатежу", f"recurring_{recurring_id}"), HOME_BUTTON],
            ]
            keyboard = build_inline_keyboard(buttons)
            await update.message.reply_text(
                MSG_RECURRING_UPDATED,
                parse_mode=HTML_PARSE_MODE,
                reply_markup=keyboard,
            )
        else:
            await update.message.reply_text(
                "❌ Не удалось обновить.", parse_mode=HTML_PARSE_MODE
            )

    context.user_data.pop("edit_recurring_id", None)
    context.user_data.pop("edit_recurring_field", None)
    return ConversationHandler.END


# ===========================================================================
# Handler definitions
# ===========================================================================

recurring_command_handler = CommandHandler("recurring", recurring_command)

recurring_list_handler = CallbackQueryHandler(
    recurring_list_callback, pattern=r"^recurring_list$"
)

recurring_family_select_handler = CallbackQueryHandler(
    recurring_family_select, pattern=r"^recurring_fam_\d+$"
)

recurring_detail_handler = CallbackQueryHandler(
    recurring_detail, pattern=r"^recurring_\d+$"
)

recurring_toggle_handler = CallbackQueryHandler(
    recurring_toggle, pattern=r"^recurring_toggle_\d+$"
)

recurring_delete_handler = CallbackQueryHandler(
    recurring_delete, pattern=r"^recurring_delete_\d+$"
)

recurring_confirm_delete_handler = CallbackQueryHandler(
    recurring_confirm_delete, pattern=r"^recurring_confirm_delete_\d+$"
)

create_recurring_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(
            create_recurring_start, pattern=r"^recurring_create_\d+$"
        ),
    ],
    states={
        RC_SELECT_TYPE: [
            CallbackQueryHandler(
                create_type_selected,
                pattern=r"^recurring_type_(expense|income)$",
            ),
        ],
        RC_SELECT_CATEGORY: [
            CallbackQueryHandler(
                create_category_selected, pattern=r"^recurring_cat_\d+$"
            ),
        ],
        RC_ENTER_AMOUNT: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_amount_received
            ),
        ],
        RC_ENTER_DESCRIPTION: [
            CallbackQueryHandler(
                create_skip_description, pattern=r"^recurring_skip_desc$"
            ),
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_description_received
            ),
        ],
        RC_SELECT_DAY: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, create_day_received
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_recurring),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)

edit_recurring_handler = ConversationHandler(
    entry_points=[
        CallbackQueryHandler(
            edit_recurring_start, pattern=r"^recurring_edit_\d+$"
        ),
    ],
    states={
        EDIT_WAITING_VALUE: [
            CallbackQueryHandler(
                edit_field_selected,
                pattern=r"^edit_recurring_field_(amount|description|day)$",
            ),
            MessageHandler(
                filters.TEXT & ~filters.COMMAND, edit_value_received
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_create_recurring),
        CallbackQueryHandler(end_conversation_silently, pattern=r"^nav_back$"),
        CallbackQueryHandler(
            end_conversation_and_route, pattern=MAIN_NAV_PATTERN
        ),
    ],
    per_message=False,
    allow_reentry=True,
    persistent=False,
)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_recurring.py::TestRecurringHandler -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/recurring.py tests/test_recurring.py
git commit -m "feat: add recurring transactions handler with list, detail, create, edit, delete"
```

---

### Task 6: Wire Into Navigation, Menus, and Handler Registration

**Files:**
- Modify: `bot/handlers/navigation.py`
- Modify: `bot/utils/keyboards.py`
- Modify: `bot/__init__.py`

- [ ] **Step 1: Add navigation route in `bot/handlers/navigation.py`**

Add to `NAVIGATION_ROUTES` dict:

```python
"recurring": ("bot.handlers.recurring", "recurring_list_callback"),
```

- [ ] **Step 2: Add to "Ещё..." menu in `bot/utils/keyboards.py`**

In `get_more_menu_keyboard()`, add a new row after the budgets row:

```python
[("🔄 Автоплатежи", "recurring_list")],
```

The resulting `get_more_menu_keyboard` should look like:

```python
def get_more_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [("🏷️ Категории", "categories"), ("🎯 Цели", "goals_list")],
        [("📊 Лимиты", "budgets_list"), ("🔄 Автоплатежи", "recurring_list")],
        [("👨‍👩‍👧‍👦 Мои семьи", "my_families"), ("📤 Пригласить", "share_invite")],
        [("🔗 Присоединиться", "join_family")],
        [("⚙️ Настройки", "settings"), ("❓ Помощь", "help")],
        [HOME_BUTTON],
    ]
    return build_inline_keyboard(buttons)
```

- [ ] **Step 3: Register handlers and command in `bot/__init__.py`**

Add imports after the budgets imports:

```python
from bot.handlers.recurring import (
    create_recurring_handler,
    edit_recurring_handler,
    recurring_command_handler,
    recurring_confirm_delete_handler,
    recurring_delete_handler,
    recurring_detail_handler,
    recurring_family_select_handler,
    recurring_list_handler,
    recurring_toggle_handler,
)
```

Register the command handler alongside the others (add `recurring_command_handler` to the `register_handlers` call that includes `budgets_command_handler`):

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
    recurring_command_handler,
)
```

Register the conversation handlers (add alongside the existing ones — after `edit_budget_handler`):

```python
register_handlers(
    ...
    create_budget_handler,
    edit_budget_handler,
    create_recurring_handler,
    edit_recurring_handler,
)
```

Register the callback handlers (add after the budget callback handlers section):

```python
# Register recurring transaction callback handlers
app.add_handler(recurring_list_handler)
app.add_handler(recurring_family_select_handler)
app.add_handler(recurring_detail_handler)
app.add_handler(recurring_toggle_handler)
app.add_handler(recurring_delete_handler)
app.add_handler(recurring_confirm_delete_handler)
```

Also add `/recurring` to the BotFather commands in `start()`:

```python
BotCommand("recurring", "Автоплатежи"),
```

- [ ] **Step 4: Run all tests**

Run: `python3 -m pytest --tb=short -q`
Expected: All pass

- [ ] **Step 5: Commit**

```bash
git add bot/handlers/navigation.py bot/utils/keyboards.py bot/__init__.py
git commit -m "feat: wire recurring transactions into navigation, menus, and handler registration"
```

---

### Task 7: Create Alembic Migration

**Files:**
- Create: `alembic/versions/xxx_add_recurring_transactions.py`

- [ ] **Step 1: Generate the migration**

Run: `python3 -m alembic revision --autogenerate -m "add recurring_transactions table"`

- [ ] **Step 2: Verify the migration file was created and contains the expected table**

Check that it creates the `recurring_transactions` table with all columns and indexes.

- [ ] **Step 3: Run the migration**

Run: `python3 -m alembic upgrade head`
Expected: No errors

- [ ] **Step 4: Commit**

```bash
git add alembic/versions/
git commit -m "migration: add recurring_transactions table"
```

---

### Task 8: Run Full Test Suite and Lint

- [ ] **Step 1: Run all tests**

Run: `python3 -m pytest -v`
Expected: All pass (294+ tests including new ones)

- [ ] **Step 2: Run lint**

Run: `python3 -m flake8 bot/handlers/recurring.py bot/database/models.py bot/database/crud.py bot/scheduler.py --max-line-length=100`

Fix any issues.

- [ ] **Step 3: Run formatter**

Run: `python3 -m black bot/handlers/recurring.py bot/database/models.py bot/database/crud.py bot/scheduler.py tests/test_recurring.py`

- [ ] **Step 4: Commit any lint fixes**

```bash
git add -u
git commit -m "fix: lint fixes for recurring transactions"
```

---

### Task 9: Update Project Plan

**Files:**
- Modify: `docs/PROJECT_PLAN.md`

- [ ] **Step 1: Mark recurring transactions as DONE in the project plan**

Update the Month 1–2 entry for recurring transactions:

```markdown
- [x] [MEDIUM] [Backend] [KPI: UX] Add recurring transactions (auto-log monthly bills)
      Status: DONE (2026-05-28)
      Target impact: −30% manual entry, reduced churn
```

Update the "Next action" line to reflect the next item.

- [ ] **Step 2: Commit**

```bash
git add docs/PROJECT_PLAN.md
git commit -m "docs: mark recurring transactions as complete in project plan"
```
