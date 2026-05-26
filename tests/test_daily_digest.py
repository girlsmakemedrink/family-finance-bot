"""Tests for daily digest formatting and data retrieval."""
from datetime import datetime
from decimal import Decimal

from bot.database import crud
from bot.database.models import Expense


class TestFormatDailyDigest:
    def test_format_with_expenses(self):
        from bot.utils.formatters import format_daily_digest

        expenses_by_category = [
            {"icon": "🛒", "name": "Продукты", "total": Decimal("1800")},
            {"icon": "🚗", "name": "Транспорт", "total": Decimal("850")},
            {"icon": "🎮", "name": "Развлечения", "total": Decimal("550")},
        ]
        result = format_daily_digest(
            date=datetime(2026, 5, 26),
            expenses_by_category=expenses_by_category,
            expense_total=Decimal("3200"),
            income_total=Decimal("0"),
            month_balance=Decimal("46800"),
            currency="₽",
        )
        assert "26 мая" in result
        assert "3 200" in result
        assert "Продукты" in result
        assert "Транспорт" in result

    def test_format_no_expenses_returns_none(self):
        from bot.utils.formatters import format_daily_digest

        result = format_daily_digest(
            date=datetime(2026, 5, 26),
            expenses_by_category=[],
            expense_total=Decimal("0"),
            income_total=Decimal("0"),
            month_balance=Decimal("0"),
            currency="₽",
        )
        assert result is None


class TestGetUserDailySummaryData:
    async def test_returns_expenses_grouped_by_category(
        self,
        test_session,
        test_user,
        test_family,
        test_family_member,
        test_category,
        mock_settings,
    ):
        expense = Expense(
            user_id=test_user.id,
            family_id=test_family.id,
            category_id=test_category.id,
            amount=Decimal("500.00"),
            description="test",
            date=datetime.utcnow(),
        )
        test_session.add(expense)
        await test_session.commit()
        result = await crud.get_user_daily_summary_data(
            test_session, test_user.id, datetime.utcnow().date()
        )
        assert result["expense_total"] == Decimal("500.00")
        assert len(result["expenses_by_category"]) == 1
