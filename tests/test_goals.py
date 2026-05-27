"""Tests for savings goals feature."""

from decimal import Decimal

from bot.utils.formatters import format_progress_bar


class TestFormatProgressBar:
    def test_zero_progress(self):
        result = format_progress_bar(Decimal("0"), Decimal("100"))
        assert result == "░" * 20

    def test_half_progress(self):
        result = format_progress_bar(Decimal("50"), Decimal("100"))
        assert result == "█" * 10 + "░" * 10

    def test_full_progress(self):
        result = format_progress_bar(Decimal("100"), Decimal("100"))
        assert result == "█" * 20

    def test_over_target(self):
        result = format_progress_bar(Decimal("150"), Decimal("100"))
        assert result == "█" * 20

    def test_zero_target(self):
        result = format_progress_bar(Decimal("50"), Decimal("0"))
        assert result == "░" * 20

    def test_custom_width(self):
        result = format_progress_bar(Decimal("50"), Decimal("100"), width=10)
        assert result == "█" * 5 + "░" * 5
