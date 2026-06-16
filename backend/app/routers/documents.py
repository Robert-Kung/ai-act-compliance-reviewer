"""Document upload and analysis trigger endpoints."""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

import structlog
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.models import DocumentUploadResponse, JobStatus, JobStatusResponse, JobSummary
from app.models.debug import JobDebugSnapshot
from app.services.job_store import job_store
from app.services.orchestrator import run_compliance_job

logger = structlog.get_logger()
router = APIRouter(tags=["documents"])


async def _extract_text(content: bytes, filename: str) -> str:
    """Extract text from uploaded file bytes based on extension."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "pdf":
        # Use pypdf for PDF extraction
        import io
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return text
    elif ext in ("md", "txt"):
        return content.decode("utf-8", errors="replace")
    elif ext == "docx":
        import io
        from docx import Document

        doc = Document(io.BytesIO(content))
        return "\n".join(para.text for para in doc.paragraphs)
    else:
        # Try plain text decode
        return content.decode("utf-8", errors="replace")


async def _run_job_background(job_id: str, document_text: str, filename: str, language: str = "en"):
    """Background task: run the compliance pipeline and store results."""
    try:
        await job_store.update_status(job_id, JobStatus.PROCESSING)

        async def on_message(msg):
            await job_store.add_message(job_id, msg)

        async def on_state_update_safe(partial: dict[str, Any]):
            """D15: callback failures must never block the pipeline."""
            try:
                await job_store.merge_state(job_id, partial)
            except Exception as e:
                logger.warning("on_state_update_failed", job_id=job_id, error=str(e))

        report = await run_compliance_job(
            job_id=job_id,
            document_text=document_text,
            filename=filename,
            on_message=on_message,
            on_state_update=on_state_update_safe,
            language=language,
        )

        await job_store.set_report(job_id, report)
        await job_store.update_status(job_id, JobStatus.DONE)
        logger.info("job_completed", job_id=job_id, gaps=report.summary.total_gaps)

    except Exception as e:
        logger.error("job_failed", job_id=job_id, error=str(e))
        await job_store.set_error(job_id, str(e))


@router.post("/documents/analyze", response_model=DocumentUploadResponse)
async def analyze_document(
    file: UploadFile = File(...),
    lang: str = Form("en"),
):
    """
    Upload a system architecture document and trigger the Multi-Agent analysis pipeline.

    Accepts PDF, Markdown, or Word documents.
    Returns a job_id for tracking progress via WebSocket.

    `lang` selects the locale the report is generated in ("en" or "zh-Hant");
    any other value falls back to "en" (back-compat for clients that omit it).
    """
    language = "zh-Hant" if lang == "zh-Hant" else "en"
    job_id = f"job_{int(datetime.now(timezone.utc).timestamp() * 1000)}_{uuid.uuid4().hex[:8]}"

    # Read and validate
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB limit.")
    allowed_exts = {"pdf", "txt", "md", "docx"}
    ext = (file.filename or "").lower().rsplit(".", 1)[-1]
    if ext not in allowed_exts:
        raise HTTPException(status_code=415, detail=f"Unsupported file type '.{ext}'. Allowed: {allowed_exts}")

    document_text = await _extract_text(content, file.filename or "unknown.txt")

    # Pre-flight: reject scanned/empty documents before any pipeline work
    if len(document_text.strip()) < 200:
        raise HTTPException(
            status_code=422,
            detail="No readable text found. Scanned PDFs require OCR preprocessing.",
        )

    # Create job in store
    await job_store.create_job(job_id, file.filename or "unknown")

    # Start background processing — keep a reference so GC doesn't collect the task
    task = asyncio.create_task(_run_job_background(job_id, document_text, file.filename or "unknown", language))
    task.add_done_callback(lambda t: t.exception() and logger.error("job_task_cancelled", job_id=job_id))

    return DocumentUploadResponse(
        job_id=job_id,
        status=JobStatus.QUEUED,
    )


@router.get("/jobs", response_model=list[JobSummary])
async def list_jobs():
    """List all in-memory jobs as lightweight summaries."""
    jobs = await job_store.list_all()
    return [
        JobSummary(
            job_id=job.job_id,
            filename=job.filename,
            status=job.status,
            created_at=job.created_at,
            completed_at=job.completed_at,
            gap_count=(
                len(job.report.gaps)
                if job.status == JobStatus.DONE and job.report is not None
                else None
            ),
            language=(job.report.language if job.report is not None else None),
            error=job.error,
        )
        for job in jobs
    ]


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str):
    """Get current status of an analysis job."""
    from fastapi import HTTPException

    job = await job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    return JobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        current_agent=job.messages[-1].agent.value if job.messages else None,
        progress_pct=_compute_progress(job.status, job.messages),
        error=job.error,
    )


def _compute_progress(status: JobStatus, messages: list) -> int:
    """Estimate progress percentage based on completed agents."""
    if status == JobStatus.DONE:
        return 100
    if status == JobStatus.FAILED:
        return 0
    # Each agent = ~25%
    done_agents = sum(1 for m in messages if m.status.value == "DONE")
    return min(done_agents * 25, 95)


@router.get("/jobs/{job_id}/debug", response_model=JobDebugSnapshot)
async def get_job_debug(job_id: str):
    """Return the full debug snapshot for a job (intermediate state + messages)."""
    job = await job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return JobDebugSnapshot.from_job(job)
