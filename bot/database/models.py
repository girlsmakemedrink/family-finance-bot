"""Database models for the Family Finance Bot."""

import enum
import secrets
import string
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all database models."""

    pass


class RoleEnum(enum.Enum):
    """Enum for family member roles."""

    ADMIN = "admin"
    MEMBER = "member"


class CategoryTypeEnum(enum.Enum):
    """Enum for category type."""

    EXPENSE = "expense"
    INCOME = "income"


def generate_invite_code(length: int = 8) -> str:
    """Generate a random invite code for family.

    Args:
        length: Length of the invite code (default: 8)

    Returns:
        Random alphanumeric invite code
    """
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class User(Base):
    """User model representing a Telegram user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # User settings
    currency: Mapped[str] = mapped_column(String(3), default="₽", nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(50), default="Europe/Moscow", nullable=False
    )
    date_format: Mapped[str] = mapped_column(
        String(20), default="DD.MM.YYYY", nullable=False
    )
    monthly_summary_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    monthly_summary_time: Mapped[Optional[str]] = mapped_column(
        String(5), nullable=True
    )  # Format: HH:MM (when to send on 1st day)
    last_monthly_summary_sent: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )  # Date when last monthly summary was sent
    expense_notifications_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )  # Receive notifications when family members add expenses

    # Daily summary
    daily_summary_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    daily_summary_time: Mapped[Optional[int]] = mapped_column(
        Integer, default=21, nullable=True
    )

    # Premium
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    premium_activated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )

    # Referral tracking
    referred_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    referral_bonus_granted: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    # Relationships
    family_memberships: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember", back_populates="user", cascade="all, delete-orphan"
    )
    expenses: Mapped[list["Expense"]] = relationship(
        "Expense", back_populates="user", cascade="all, delete-orphan"
    )
    incomes: Mapped[list["Income"]] = relationship(
        "Income", back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<User(id={self.id}, telegram_id={self.telegram_id}, name={self.name})>"


class Family(Base):
    """Family model representing a group of users."""

    __tablename__ = "families"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    invite_code: Mapped[str] = mapped_column(
        String(16),
        unique=True,
        index=True,
        nullable=False,
        default=generate_invite_code,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # Relationships
    members: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember", back_populates="family", cascade="all, delete-orphan"
    )
    expenses: Mapped[list["Expense"]] = relationship(
        "Expense", back_populates="family", cascade="all, delete-orphan"
    )
    incomes: Mapped[list["Income"]] = relationship(
        "Income", back_populates="family", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Family(id={self.id}, name={self.name}, invite_code={self.invite_code})>"
        )


class FamilyMember(Base):
    """Association table for users and families with roles."""

    __tablename__ = "family_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[RoleEnum] = mapped_column(
        Enum(RoleEnum), default=RoleEnum.MEMBER, nullable=False
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="family_memberships")
    family: Mapped["Family"] = relationship("Family", back_populates="members")

    # Unique constraint for user_id + family_id combination
    __table_args__ = (
        UniqueConstraint("user_id", "family_id", name="uq_user_family"),
        Index("ix_family_members_user_family", "user_id", "family_id"),
    )

    def __repr__(self) -> str:
        return f"<FamilyMember(user_id={self.user_id}, family_id={self.family_id}, role={self.role.value})>"


class Category(Base):
    """Category model for expense categorization."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    icon: Mapped[str] = mapped_column(String(10), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    category_type: Mapped[CategoryTypeEnum] = mapped_column(
        Enum(
            CategoryTypeEnum,
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
            native_enum=False,
        ),
        default=CategoryTypeEnum.EXPENSE,
        nullable=False,
    )
    family_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=True
    )

    # Relationships
    expenses: Mapped[list["Expense"]] = relationship(
        "Expense", back_populates="category"
    )
    incomes: Mapped[list["Income"]] = relationship("Income", back_populates="category")
    family: Mapped[Optional["Family"]] = relationship(
        "Family", backref="custom_categories"
    )

    # Unique constraint for family_id + name combination
    __table_args__ = (
        UniqueConstraint(
            "family_id", "name", "category_type", name="uq_family_category_name_type"
        ),
        Index("ix_categories_family", "family_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<Category(id={self.id}, name={self.name}, icon={self.icon}, "
            f"type={self.category_type.value}, is_default={self.is_default}, "
            f"family_id={self.family_id})>"
        )


class Expense(Base):
    """Expense model for tracking family expenses."""

    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    date: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    receipt_photo_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="expenses")
    family: Mapped["Family"] = relationship("Family", back_populates="expenses")
    category: Mapped["Category"] = relationship("Category", back_populates="expenses")

    # Indexes for better query performance
    __table_args__ = (
        Index("ix_expenses_user_family", "user_id", "family_id"),
        Index("ix_expenses_family_date", "family_id", "date"),
        Index("ix_expenses_category", "category_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<Expense(id={self.id}, user_id={self.user_id}, "
            f"family_id={self.family_id}, amount={self.amount})>"
        )


class Income(Base):
    """Income model for tracking family income."""

    __tablename__ = "incomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    date: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="incomes")
    family: Mapped["Family"] = relationship("Family", back_populates="incomes")
    category: Mapped["Category"] = relationship("Category", back_populates="incomes")

    # Indexes for better query performance
    __table_args__ = (
        Index("ix_incomes_user_family", "user_id", "family_id"),
        Index("ix_incomes_family_date", "family_id", "date"),
        Index("ix_incomes_category", "category_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<Income(id={self.id}, user_id={self.user_id}, "
            f"family_id={self.family_id}, amount={self.amount})>"
        )


class ExpenseTemplate(Base):
    """Template model for quick expense entry."""

    __tablename__ = "expense_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship("User")
    family: Mapped["Family"] = relationship("Family")
    category: Mapped["Category"] = relationship("Category")

    # Indexes for better query performance
    __table_args__ = (
        Index("ix_expense_templates_user_family", "user_id", "family_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<ExpenseTemplate(id={self.id}, name={self.name}, "
            f"user_id={self.user_id}, amount={self.amount})>"
        )


class AnalyticsEvent(Base):
    """Lightweight event tracking for growth analytics."""

    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False, index=True
    )

    __table_args__ = (
        Index("ix_analytics_user_event", "user_id", "event_type"),
        Index("ix_analytics_created", "created_at"),
    )


class SavingsGoal(Base):
    """Savings goal model for tracking family savings targets."""

    __tablename__ = "savings_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    family_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("families.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    current_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False, default=Decimal("0")
    )
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    family: Mapped["Family"] = relationship("Family")
    created_by: Mapped["User"] = relationship("User")
    deposits: Mapped[list["SavingsDeposit"]] = relationship(
        "SavingsDeposit", back_populates="goal", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_savings_goals_family", "family_id"),
        Index("ix_savings_goals_family_active", "family_id", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<SavingsGoal(id={self.id}, name={self.name}, target={self.target_amount})>"


class SavingsDeposit(Base):
    """Savings deposit model for tracking deposits to savings goals."""

    __tablename__ = "savings_deposits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("savings_goals.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=12, scale=2), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    goal: Mapped["SavingsGoal"] = relationship("SavingsGoal", back_populates="deposits")
    user: Mapped["User"] = relationship("User")

    __table_args__ = (
        Index("ix_savings_deposits_goal", "goal_id"),
        Index("ix_savings_deposits_goal_created", "goal_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<SavingsDeposit(id={self.id}, goal_id={self.goal_id}, amount={self.amount})>"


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
        "BudgetNotification",
        back_populates="budget_limit",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("family_id", "category_id", name="uq_budget_family_category"),
        Index("ix_budget_limits_family", "family_id"),
        Index("ix_budget_limits_family_active", "family_id", "is_active"),
    )

    def __repr__(self) -> str:
        return (
            f"<BudgetLimit(id={self.id}, family_id={self.family_id}, "
            f"category_id={self.category_id}, limit={self.monthly_limit})>"
        )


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

    budget_limit: Mapped["BudgetLimit"] = relationship(
        "BudgetLimit", back_populates="notifications"
    )
    user: Mapped["User"] = relationship("User")

    __table_args__ = (
        UniqueConstraint(
            "budget_limit_id",
            "user_id",
            "year_month",
            "threshold_pct",
            name="uq_budget_notification_dedup",
        ),
        Index("ix_budget_notifications_limit_month", "budget_limit_id", "year_month"),
    )

    def __repr__(self) -> str:
        return (
            f"<BudgetNotification(id={self.id}, "
            f"limit_id={self.budget_limit_id}, pct={self.threshold_pct})>"
        )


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


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    trigger_type: Mapped[str] = mapped_column(String(50), nullable=False)
    trigger_entity_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_positive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    complaint_category: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    user: Mapped["User"] = relationship("User")

    __table_args__ = (
        UniqueConstraint(
            "user_id", "trigger_type", "trigger_entity_id",
            name="uq_feedback_user_trigger",
        ),
        Index("ix_feedback_user_trigger", "user_id", "trigger_type"),
        Index("ix_feedback_created", "created_at"),
    )
