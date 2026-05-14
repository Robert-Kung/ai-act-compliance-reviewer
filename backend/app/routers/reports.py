"""Report retrieval endpoints."""

from fastapi import APIRouter, HTTPException

from app.models.report import GapReport
from app.services.job_store import job_store

router = APIRouter(tags=["reports"])


@router.get("/reports/{job_id}", response_model=GapReport)
async def get_report(job_id: str):
    """
    Retrieve the completed compliance gap analysis report.

    Should only be called after WebSocket indicates job status is DONE.
    """
    job = await job_store.get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=404,
            detail=f"Job '{job_id}' not found.",
        )

    if not job.report:
        if job.status.value == "FAILED":
            raise HTTPException(
                status_code=500,
                detail=f"Job '{job_id}' failed: {job.error}",
            )
        raise HTTPException(
            status_code=202,
            detail=f"Job '{job_id}' is still processing.",
        )

    return job.report
