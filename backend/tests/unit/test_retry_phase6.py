"""Tests for classified retry strategy (Phase 6 — Task 7.6)."""

import asyncio
from unittest.mock import AsyncMock, patch, call

import pytest

from app.services.retry import call_with_retry, _is_retryable


# --- Helpers: exception types named to match _RETRYABLE_NAMES / _NON_RETRYABLE_NAMES ---

class RateLimitError(Exception):
    pass

class APITimeoutError(Exception):
    pass

class APIConnectionError(Exception):
    pass

class HallucinationError(ValueError):
    pass

class APIStatusError(Exception):
    pass

class RetrievalHardFailError(RuntimeError):
    pass

class UnknownTransientError(Exception):
    pass


# --- _is_retryable classification ---

class TestIsRetryable:
    def test_rate_limit_error_is_retryable(self):
        assert _is_retryable(RateLimitError("rate limited")) is True

    def test_api_timeout_error_is_retryable(self):
        assert _is_retryable(APITimeoutError("timed out")) is True

    def test_api_connection_error_is_retryable(self):
        assert _is_retryable(APIConnectionError("connection reset")) is True

    def test_hallucination_error_is_not_retryable(self):
        assert _is_retryable(HallucinationError("fabricated ref")) is False

    def test_api_status_error_is_not_retryable(self):
        assert _is_retryable(APIStatusError("401 unauthorized")) is False

    def test_retrieval_hard_fail_is_not_retryable(self):
        assert _is_retryable(RetrievalHardFailError("qdrant down")) is False

    def test_quota_in_message_is_not_retryable(self):
        assert _is_retryable(Exception("APIQuotaExceeded: quota exhausted")) is False

    def test_unknown_error_is_not_retryable(self):
        assert _is_retryable(UnknownTransientError("something weird")) is False

    def test_timeout_in_name_is_retryable(self):
        class SomeTimeoutError(Exception):
            pass
        assert _is_retryable(SomeTimeoutError()) is True

    def test_rate_in_name_is_retryable(self):
        class TooManyRateError(Exception):
            pass
        assert _is_retryable(TooManyRateError()) is True


# --- call_with_retry integration ---

class TestCallWithRetry:
    @pytest.mark.asyncio
    async def test_success_on_first_attempt(self):
        fn = AsyncMock(return_value="ok")
        result = await call_with_retry(fn, "arg1", key="val")
        assert result == "ok"
        fn.assert_awaited_once_with("arg1", key="val")

    @pytest.mark.asyncio
    async def test_retries_on_rate_limit_then_succeeds(self):
        fn = AsyncMock(side_effect=[RateLimitError("rate limited"), "success"])
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await call_with_retry(fn, max_retries=3)
        assert result == "success"
        assert fn.await_count == 2
        mock_sleep.assert_awaited_once_with(1)  # First backoff: 1s

    @pytest.mark.asyncio
    async def test_exponential_backoff_sequence(self):
        # Fails twice with RateLimitError, succeeds on third attempt
        fn = AsyncMock(side_effect=[
            RateLimitError("first"),
            RateLimitError("second"),
            "done",
        ])
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await call_with_retry(fn, max_retries=3)
        assert result == "done"
        assert fn.await_count == 3
        assert mock_sleep.await_args_list == [call(1), call(2)]

    @pytest.mark.asyncio
    async def test_exhausts_retries_raises_last_exception(self):
        exc = RateLimitError("always rate limited")
        fn = AsyncMock(side_effect=exc)
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(RateLimitError):
                await call_with_retry(fn, max_retries=3)
        assert fn.await_count == 3

    @pytest.mark.asyncio
    async def test_fail_fast_on_hallucination_error(self):
        """Non-retryable errors must not trigger any sleep or retry."""
        fn = AsyncMock(side_effect=HallucinationError("fabricated node_id"))
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(HallucinationError):
                await call_with_retry(fn, max_retries=3)
        fn.assert_awaited_once()  # Called exactly once, no retries
        mock_sleep.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_fail_fast_on_api_status_error(self):
        fn = AsyncMock(side_effect=APIStatusError("400 bad request"))
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(APIStatusError):
                await call_with_retry(fn, max_retries=3)
        fn.assert_awaited_once()
        mock_sleep.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_sleep_on_last_attempt(self):
        """The last attempt should not sleep before raising."""
        fn = AsyncMock(side_effect=[
            RateLimitError("1"),
            RateLimitError("2"),
            RateLimitError("3"),
        ])
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(RateLimitError):
                await call_with_retry(fn, max_retries=3)
        # max_retries=3: attempts 0,1,2. Sleep after attempt 0 and 1 (not 2).
        assert mock_sleep.await_count == 2

    @pytest.mark.asyncio
    async def test_passes_args_and_kwargs_to_fn(self):
        fn = AsyncMock(return_value=42)
        result = await call_with_retry(fn, "a", "b", x=1, y=2)
        fn.assert_awaited_once_with("a", "b", x=1, y=2)
        assert result == 42

    @pytest.mark.asyncio
    async def test_custom_max_retries_respected(self):
        fn = AsyncMock(side_effect=RateLimitError("always"))
        with patch("app.services.retry.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(RateLimitError):
                await call_with_retry(fn, max_retries=1)
        fn.assert_awaited_once()  # max_retries=1 → only 1 attempt, no backoff
