from bot.utils.keyboards import (
    get_first_launch_keyboard,
    get_first_expense_celebration_keyboard,
    get_more_menu_keyboard,
)


class TestOnboardingKeyboards:
    def test_first_launch_keyboard_has_cta(self):
        keyboard = get_first_launch_keyboard()
        buttons = keyboard.inline_keyboard
        assert len(buttons) >= 2
        cta_button = buttons[0][0]
        assert "первый расход" in cta_button.text.lower()
        assert cta_button.callback_data == "add_expense"

    def test_first_launch_keyboard_has_full_menu(self):
        keyboard = get_first_launch_keyboard()
        buttons = keyboard.inline_keyboard
        all_callbacks = [btn.callback_data for row in buttons for btn in row]
        assert "add_expense" in all_callbacks
        assert "add_income" in all_callbacks
        assert "stats_start" in all_callbacks
        assert "more_menu" in all_callbacks

    def test_first_expense_celebration_keyboard(self):
        keyboard = get_first_expense_celebration_keyboard()
        buttons = keyboard.inline_keyboard
        assert buttons[0][0].callback_data == "add_income"
        all_callbacks = [btn.callback_data for row in buttons for btn in row]
        assert "start" in all_callbacks
        assert "add_expense" in all_callbacks

    def test_more_menu_has_referral_invite(self):
        keyboard = get_more_menu_keyboard()
        all_callbacks = [
            btn.callback_data for row in keyboard.inline_keyboard for btn in row
        ]
        assert "share_referral" in all_callbacks
