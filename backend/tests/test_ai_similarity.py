from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_similar_search_returns_top_3_sorted_resolved_tickets(
    async_client: AsyncClient,
) -> None:
    res = await async_client.post(
        "/ai/similar",
        json={
            "query": "VPN disconnects from home with certificate expired warning",
            "top_k": 3,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["indexed_count"] >= 24
    assert body["latency_ms"] < 1500.0
    suggestions = body["suggestions"]
    assert len(suggestions) == 3
    scores = [s["similarity_score"] for s in suggestions]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert all(s["status"] in {"resolved", "closed"} for s in suggestions)
    assert "vpn" in suggestions[0]["title"].lower() or "vpn" in suggestions[0]["category"].lower()


@pytest.mark.asyncio
async def test_similar_for_existing_ticket_excludes_self(
    async_client: AsyncClient,
) -> None:
    # Regression test for Day 17 VS Code debugger bug: resolved ticket must not match itself
    res = await async_client.get("/tickets/1/similar?top_k=3")
    assert res.status_code == 200
    suggestions = res.json()["suggestions"]
    assert len(suggestions) == 3
    assert all(s["ticket_id"] != 1 for s in suggestions)


@pytest.mark.asyncio
async def test_similar_validation_errors_and_reindex(
    async_client: AsyncClient,
) -> None:
    blank = await async_client.post("/ai/similar", json={"query": "   ", "top_k": 3})
    assert blank.status_code == 400

    bad_k = await async_client.post("/ai/similar", json={"query": "vpn error", "top_k": 0})
    assert bad_k.status_code == 422

    reindex = await async_client.post("/ai/reindex")
    assert reindex.status_code == 200
    assert reindex.json()["indexed_count"] >= 24
