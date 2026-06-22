"""Report retrieval endpoints."""

import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.models.report import GapReport
from app.services.job_store import job_store
from app.services.translator import translate_report

router = APIRouter(tags=["reports"])

_SUPPORTED_LOCALES = {"en", "zh-Hant"}

# Per-(job, locale) locks so two simultaneous ?lang= misses don't both translate
# (double LLM spend — design Decision 6). The registry itself is guarded by
# _locks_guard; the per-key lock serializes translation for that pair.
_translation_locks: dict[tuple[str, str], asyncio.Lock] = {}
_locks_guard = asyncio.Lock()


async def _lock_for(job_id: str, locale: str) -> asyncio.Lock:
    async with _locks_guard:
        key = (job_id, locale)
        lock = _translation_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            _translation_locks[key] = lock
        return lock


@router.get("/reports/{job_id}", response_model=GapReport)
async def get_report(job_id: str, lang: Optional[str] = Query(default=None)):
    """
    Retrieve the completed compliance gap analysis report.

    Should only be called after WebSocket indicates job status is DONE.

    When ``lang`` is supplied and differs from the report's generation locale,
    a machine-translated copy is returned (translated on first request, cached
    on the job thereafter). Omitting ``lang`` returns the original report
    (back-compat).
    """
    if lang is not None and lang not in _SUPPORTED_LOCALES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported lang '{lang}'. Supported: {sorted(_SUPPORTED_LOCALES)}",
        )

    job = await job_store.get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=404,
            detail=f"Job '{job_id}' not found.",
        )

    if not job.report:
        if job.report_unreadable:
            raise HTTPException(
                status_code=500,
                detail=f"Job '{job_id}' has a stored report that could not be read "
                "(format error). The analysis completed but the report is corrupt.",
            )
        if job.status.value == "FAILED":
            raise HTTPException(
                status_code=500,
                detail=f"Job '{job_id}' failed: {job.error}",
            )
        raise HTTPException(
            status_code=202,
            detail=f"Job '{job_id}' is still processing.",
        )

    report = job.report

    # No locale requested, or it matches the generation locale → original.
    if lang is None or lang == report.language:
        return report

    # Cache hit → cached translated copy (no LLM).
    cached = await job_store.get_translation(job_id, lang)
    if cached is not None:
        return cached

    # Miss → translate + cache, serialized per (job, locale).
    lock = await _lock_for(job_id, lang)
    async with lock:
        # Re-check inside the lock — a concurrent request may have just filled it.
        cached = await job_store.get_translation(job_id, lang)
        if cached is not None:
            return cached
        translated = await translate_report(report, lang)
        # translate_report returns the original (machine_translated=False) on
        # failure; only cache genuine translated copies so a transient failure
        # is retried on the next request.
        if translated.machine_translated:
            await job_store.set_translation(job_id, lang, translated)
        return translated
