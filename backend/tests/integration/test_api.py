"""Integration tests for FastAPI endpoints."""

import pytest


@pytest.mark.asyncio
async def test_health_check(async_client):
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data
    assert "llm_provider" in data


@pytest.mark.asyncio
async def test_report_not_found(async_client):
    response = await async_client.get("/api/v1/reports/nonexistent_job")
    assert response.status_code == 404
