"""Report retrieval endpoints."""

from fastapi import APIRouter, HTTPException

from app.models.report import GapReport

router = APIRouter(tags=["reports"])


@router.get("/reports/{job_id}", response_model=GapReport)
async def get_report(job_id: str):
    """
    Retrieve the completed compliance gap analysis report.

    Should only be called after WebSocket indicates job status is DONE.
    """
    # TODO: Fetch from PostgreSQL / in-memory store
    raise HTTPException(
        status_code=404,
        detail=f"Report for job '{job_id}' not found or not yet completed.",
    )
