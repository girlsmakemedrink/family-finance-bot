"""Tests for the in-memory per-user rate limiter."""

from unittest.mock import MagicMock, patch

from bot.utils.rate_limiter import RateLimiter, get_rate_limiter, should_rate_limit


class TestRateLimiter:
    def test_allows_up_to_max_requests(self):
        limiter = RateLimiter(max_requests=3, time_window=60)
        assert limiter.is_allowed(1) == (True, 0)
        assert limiter.is_allowed(1) == (True, 0)
        assert limiter.is_allowed(1) == (True, 0)

    def test_blocks_request_over_max(self):
        limiter = RateLimiter(max_requests=3, time_window=60)
        for _ in range(3):
            limiter.is_allowed(1)
        allowed, wait = limiter.is_allowed(1)
        assert allowed is False
        assert wait > 0

    def test_limits_are_per_user(self):
        limiter = RateLimiter(max_requests=2, time_window=60)
        limiter.is_allowed(1)
        limiter.is_allowed(1)
        assert limiter.is_allowed(1)[0] is False
        assert limiter.is_allowed(2)[0] is True

    def test_window_expiry_allows_again(self):
        limiter = RateLimiter(max_requests=2, time_window=60)
        with patch("bot.utils.rate_limiter.time") as mock_time:
            mock_time.time.return_value = 1000.0
            assert limiter.is_allowed(1)[0] is True
            assert limiter.is_allowed(1)[0] is True
            assert limiter.is_allowed(1)[0] is False
            mock_time.time.return_value = 1061.0
            assert limiter.is_allowed(1)[0] is True

    def test_reset_user_clears_budget(self):
        limiter = RateLimiter(max_requests=1, time_window=60)
        assert limiter.is_allowed(1)[0] is True
        assert limiter.is_allowed(1)[0] is False
        limiter.reset_user(1)
        assert limiter.is_allowed(1)[0] is True

    def test_cleanup_removes_stale_users(self):
        limiter = RateLimiter(max_requests=5, time_window=60)
        with patch("bot.utils.rate_limiter.time") as mock_time:
            mock_time.time.return_value = 1000.0
            limiter.is_allowed(1)
            mock_time.time.return_value = 1000.0 + 60 * 2 + 1
            limiter.cleanup_old_entries()
        assert 1 not in limiter.requests

    def test_global_limiter_default_budget(self):
        limiter = get_rate_limiter()
        assert limiter.max_requests == 20
        assert limiter.time_window == 60


class TestShouldRateLimit:
    def test_button_tap_callback_is_exempt(self):
        update = MagicMock()
        update.callback_query = MagicMock()
        assert should_rate_limit(update) is False

    def test_text_message_is_limited(self):
        update = MagicMock()
        update.callback_query = None
        assert should_rate_limit(update) is True
