"""Document upload and analysis trigger endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, File, UploadFile

from app.models import DocumentUploadResponse, JobStatus

router = APIRouter(tags=["documents"])


@router.post("/documents/analyze", response_model=DocumentUploadResponse)
async def analyze_document(file: UploadFile = File(...)):
    """
    Upload a system architecture document and trigger the Multi-Agent analysis pipeline.

    Accepts PDF, Markdown, or Word documents.
    Returns a job_id for tracking progress via WebSocket.
    """
    job_id = f"job_{int(datetime.utcnow().timestamp() * 1000)}_{uuid.uuid4().hex[:8]}"

    # Read file content
    content = await file.read()

    # TODO: Store file in object storage
    # TODO: Trigger orchestrator background task
    # await orchestrator.run(job_id=job_id, document_bytes=content, filename=file.filename)

    return DocumentUploadResponse(
        job_id=job_id,
        status=JobStatus.QUEUED,
    )
