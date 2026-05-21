"""Classified retry strategy for LLM calls.

Retryable: RateLimitError, APITimeoutError, TransientNetworkError
  → exponential backoff: 1s → 2s → 4s, max 3 retries

Non-retryable (fail fast):
  MalformedJSONResponse, APIQuotaExceeded, HallucinationError,
  QdrantConnectionError (for high-risk features)
"""

import asyncio
from typing import Callable

import structlog

_log = structlog.get_logger()

# Retryable error type names (checked by class name to avoid heavy imports)
_RETRYABLE_NAMES = {"RateLimitError", "APITimeoutError", "APIConnectionError"}
# Non-retryable error type names
_NON_RETRYABLE_NAMES = {"APIStatusError", "HallucinationError", "RetrievalHardFailError"}

_BACKOFF_SECONDS = [1, 2, 4]  # Exponential backoff sequence


def _is_retryable(exc: Exception) -> bool:
    """Classify exception as retryable or non-retryable."""
    exc_name = type(exc).__name__
    # Check explicit retryable list
    if exc_name in _RETRYABLE_NAMES:
        return True
    # Rate limit errors from OpenAI SDK are RateLimitError
    if "rate" in exc_name.lower() or "timeout" in exc_name.lower():
        return True
    # Non-retryable: malformed JSON, quota, hallucination
    if exc_name in _NON_RETRYABLE_NAMES:
        return False
    if "quota" in str(exc).lower() or "malformed" in exc_name.lower():
        return False
    # Default: don't retry unknown errors
    return False


async def call_with_retry(fn: Callable, *args, max_retries: int = 3, **kwargs):
    """Call an async function with classified retry logic.

    Retryable errors get exponential backoff (1s → 2s → 4s).
    Non-retryable errors fail immediately.
    """
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            if not _is_retryable(exc):
                raise  # Non-retryable: fail fast
            last_exc = exc
            if attempt < max_retries - 1:
                wait = _BACKOFF_SECONDS[min(attempt, len(_BACKOFF_SECONDS) - 1)]
                _log.warning(
                    "retryable_error_backoff",
                    error=type(exc).__name__,
                    attempt=attempt + 1,
                    wait_s=wait,
                )
                await asyncio.sleep(wait)
    raise last_exc  # type: ignore[misc]
