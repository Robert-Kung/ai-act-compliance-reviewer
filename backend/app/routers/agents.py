"""WebSocket endpoint for real-time agent status updates."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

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

    try:
        # TODO: Subscribe to job's agent message queue
        # For now, send a placeholder acknowledgment
        await websocket.send_json({
            "agent": "Router",
            "status": "PENDING",
            "message": f"Connected to job {job_id}. Waiting for pipeline to start...",
        })

        # Keep connection alive until job completes or client disconnects
        while True:
            # Wait for client ping/messages (keeps connection alive)
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        pass
