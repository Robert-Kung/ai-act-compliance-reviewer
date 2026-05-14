"""WebSocket endpoint for real-time agent status updates."""

import asyncio

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.job_store import job_store

logger = structlog.get_logger()
router = APIRouter(tags=["agents"])


@router.websocket("/agents/status/{job_id}")
async def agent_status_ws(websocket: WebSocket, job_id: str):
    """
    WebSocket endpoint for streaming agent execution progress.

    Client connects after submitting a document for analysis.
    Server pushes AgentMessage payloads as each agent progresses:
    {
        "agent": "Legal_Retriever",
        "status": "WORKING",
        "message": "Querying Graph Database for related nodes to Article 50...",
        "timestamp": "2024-06-01T12:00:00Z"
    }
    """
    await websocket.accept()

    # Check if job exists
    job = await job_store.get_job(job_id)
    if not job:
        await websocket.send_json({"error": f"Job '{job_id}' not found"})
        await websocket.close(code=4004)
        return

    # Subscribe to job messages
    queue = await job_store.subscribe(job_id)
    if not queue:
        await websocket.close(code=4004)
        return

    logger.info("ws_connected", job_id=job_id)

    try:
        # Send any existing messages (replay)
        for msg in job.messages:
            await websocket.send_json(msg.model_dump(mode="json"))

        # If job already done, notify and close
        if job.status.value in ("DONE", "FAILED"):
            await websocket.send_json({
                "agent": "Router",
                "status": job.status.value,
                "message": f"Job already {job.status.value.lower()}.",
            })
            await websocket.close()
            return

        # Stream new messages until job completes
        while True:
            try:
                # Wait for new message with timeout (allows ping check)
                msg = await asyncio.wait_for(queue.get(), timeout=30.0)
                await websocket.send_json(msg.model_dump(mode="json"))

                # If this is the final message (synthesizer done), close
                if msg.agent.value == "Report_Synthesizer" and msg.status.value == "DONE":
                    await websocket.send_json({
                        "agent": "Router",
                        "status": "DONE",
                        "message": "Pipeline complete. Report ready.",
                    })
                    break

            except asyncio.TimeoutError:
                # Send keepalive ping
                try:
                    await websocket.send_json({"type": "ping"})
                except Exception:
                    break

                # Check if job finished while we waited
                current_job = await job_store.get_job(job_id)
                if current_job and current_job.status.value in ("DONE", "FAILED"):
                    await websocket.send_json({
                        "agent": "Router",
                        "status": current_job.status.value,
                        "message": f"Job {current_job.status.value.lower()}.",
                    })
                    break

    except WebSocketDisconnect:
        logger.info("ws_disconnected", job_id=job_id)
    finally:
        await job_store.unsubscribe(job_id, queue)
