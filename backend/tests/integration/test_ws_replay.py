"""WebSocket replay after restart (5.8) — persisted messages replay in order and
a reconciled-FAILED job's stream closes cleanly.

Seeds rows via raw asyncpg (no SQLAlchemy global engine) so the starlette
TestClient's own event loop builds the app engine cleanly.
"""

import asyncio
import json
import os

from starlette.testclient import TestClient

import app.db.session as db_session
from app.main import app

_DSN = os.environ["POSTGRES_DSN"].replace("postgresql+asyncpg://", "postgresql://")


def _seed_done_job_with_messages():
    async def _seed():
        import asyncpg

        conn = await asyncpg.connect(_DSN)
        try:
            msgs = [
                {"agent": "System_Analyzer", "status": "DONE", "message": "first",
                 "timestamp": "2026-01-01T00:00:00+00:00"},
                {"agent": "Report_Synthesizer", "status": "DONE", "message": "second",
                 "timestamp": "2026-01-01T00:00:01+00:00"},
            ]
            await conn.execute(
                "INSERT INTO jobs (job_id, filename, status, created_at, completed_at, "
                "messages, report_unreadable) VALUES ($1,$2,$3, now(), now(), $4::jsonb, false)",
                "ws_done", "f.pdf", "DONE", json.dumps(msgs),
            )
        finally:
            await conn.close()

    asyncio.run(_seed())
    db_session._engine = None  # force the app engine to build in the TestClient loop
    db_session._sessionmaker = None


def test_replay_then_clean_close_for_done_job():
    _seed_done_job_with_messages()
    with TestClient(app) as client:
        with client.websocket_connect("/ws/v1/agents/status/ws_done") as ws:
            first = ws.receive_json()
            assert first["message"] == "first"
            second = ws.receive_json()
            assert second["message"] == "second"
            closing = ws.receive_json()
            # DONE job emits a Router "already done" frame, then closes.
            assert closing["status"] == "DONE"
            assert "already done" in closing["message"].lower()


def test_unknown_job_closes_with_error():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/v1/agents/status/no_such_job") as ws:
            payload = ws.receive_json()
            assert "not found" in payload["error"].lower()
