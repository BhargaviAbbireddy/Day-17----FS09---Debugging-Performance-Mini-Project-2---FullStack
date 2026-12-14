from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check(async_client: AsyncClient) -> None:
    res = await async_client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    assert "X-Process-Time-Ms" in res.headers


@pytest.mark.asyncio
async def test_auth_login_and_invalid_password(async_client: AsyncClient) -> None:
    ok_res = await async_client.post(
        "/auth/login", json={"username": "agent", "password": "agent123"}
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["user"]["role"] == "agent"

    bad_res = await async_client.post(
        "/auth/login", json={"username": "agent", "password": "wrong"}
    )
    assert bad_res.status_code == 401


@pytest.mark.asyncio
async def test_list_create_comment_and_lifecycle(async_client: AsyncClient) -> None:
    list_res = await async_client.get("/tickets")
    assert list_res.status_code == 200
    tickets = list_res.json()
    assert len(tickets) == 28
    assert all("comment_count" in item for item in tickets)

    create_res = await async_client.post(
        "/tickets",
        json={
            "title": "SSO login fails after browser cookie clear",
            "description": "Employees get redirected twice and see 401 error on analytics portal.",
            "category": "Auth & SSO",
            "priority": "high",
            "requester_name": "test.user",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    ticket_id = created["id"]
    assert created["status"] == "open"

    # Invalid skip transition: open -> closed
    invalid_status = await async_client.patch(
        f"/tickets/{ticket_id}/status", json={"status": "closed"}
    )
    assert invalid_status.status_code == 400

    # Valid transition to in_progress
    prog = await async_client.patch(
        f"/tickets/{ticket_id}/status", json={"status": "in_progress"}
    )
    assert prog.status_code == 200
    assert prog.json()["status"] == "in_progress"

    # Resolving without resolution summary rejected
    no_res = await async_client.patch(
        f"/tickets/{ticket_id}/status", json={"status": "resolved"}
    )
    assert no_res.status_code == 400

    # Resolving with summary succeeds and indexes ticket
    resolved = await async_client.patch(
        f"/tickets/{ticket_id}/status",
        json={
            "status": "resolved",
            "resolution": "Updated SAML ACS callback URL and cleared stale proxy session cookie.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    comment_res = await async_client.post(
        f"/tickets/{ticket_id}/comments",
        json={"author": "agent", "body": "Confirmed fix with requester."},
    )
    assert comment_res.status_code == 201

    fetched = await async_client.get(f"/tickets/{ticket_id}")
    assert fetched.status_code == 200
    assert fetched.json()["comment_count"] == 1


@pytest.mark.asyncio
async def test_get_missing_ticket_returns_404(async_client: AsyncClient) -> None:
    res = await async_client.get("/tickets/99999")
    assert res.status_code == 404
