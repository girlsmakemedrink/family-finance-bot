"""Tests for UX improvements — menu, errors, amount confirmation."""

from bot.utils.constants import (
    ERROR_NETWORK,
    ERROR_PERMISSION_DENIED,
)
from bot.utils.keyboards import get_main_menu_keyboard, get_more_menu_keyboard


def test_main_menu_has_families_has_max_5_rows():
    """Main menu for users with families should have at most 5 rows."""
    kb = get_main_menu_keyboard(has_families=True)
    assert len(kb.inline_keyboard) <= 5


def test_main_menu_has_families_first_row_is_expense_income():
    """First row must be the daily actions: add expense + add income."""
    kb = get_main_menu_keyboard(has_families=True)
    first_row = kb.inline_keyboard[0]
    callbacks = [btn.callback_data for btn in first_row]
    assert "add_expense" in callbacks
    assert "add_income" in callbacks


def test_main_menu_has_more_button():
    """Main menu must have a 'More...' button that leads to secondary menu."""
    kb = get_main_menu_keyboard(has_families=True)
    all_callbacks = [
        btn.callback_data
        for row in kb.inline_keyboard
        for btn in row
    ]
    assert "more_menu" in all_callbacks


def test_more_menu_has_rare_actions():
    """The secondary 'More' menu must contain the rarely-used actions."""
    kb = get_more_menu_keyboard()
    all_callbacks = [
        btn.callback_data
        for row in kb.inline_keyboard
        for btn in row
    ]
    assert "categories" in all_callbacks
    assert "settings" in all_callbacks
    assert "help" in all_callbacks
    assert "share_invite" in all_callbacks
    assert "join_family" in all_callbacks


def test_main_menu_no_families_unchanged():
    """No-families menu should still show create/join/help."""
    kb = get_main_menu_keyboard(has_families=False)
    all_callbacks = [
        btn.callback_data
        for row in kb.inline_keyboard
        for btn in row
    ]
    assert "create_family" in all_callbacks
    assert "join_family" in all_callbacks


def test_error_messages_have_recovery_cta():
    """Error messages must contain actionable recovery text."""
    assert "попробуйте" in ERROR_NETWORK.lower() or "повтор" in ERROR_NETWORK.lower()
    assert (
        "администратор" in ERROR_PERMISSION_DENIED.lower()
        or "админ" in ERROR_PERMISSION_DENIED.lower()
    )


def test_error_messages_not_generic():
    """New error constants must differ from the old generic message."""
    old_generic = "😔 Извините, произошла ошибка"
    assert ERROR_NETWORK != old_generic
    assert ERROR_PERMISSION_DENIED != old_generic


def test_amount_confirm_threshold_is_decimal():
    """Threshold must be a Decimal for safe comparison."""
    from bot.utils.constants import AMOUNT_CONFIRM_THRESHOLD
    from decimal import Decimal

    assert isinstance(AMOUNT_CONFIRM_THRESHOLD, Decimal)
    assert AMOUNT_CONFIRM_THRESHOLD == Decimal("10000")
