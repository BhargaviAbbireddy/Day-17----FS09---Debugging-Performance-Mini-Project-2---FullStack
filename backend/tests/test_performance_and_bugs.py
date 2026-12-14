from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.seed import seed_initial_data
from app.services import ticket_service


@pytest.mark.asyncio
async def test_optimized_ticket_query_eliminates_n_plus_one(tmp_path: Path) -> None:
    db_file = tmp_path / "perf_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        await seed_initial_data(session)

    query_counter = {"count": 0}

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def count_queries(*_args) -> None:
        query_counter["count"] += 1

    async with SessionLocal() as session:
        query_counter["count"] = 0
        baseline_rows = await ticket_service.list_tickets_unoptimized_n_plus_one(session)
        n_plus_one_queries = query_counter["count"]

    async with SessionLocal() as session:
        query_counter["count"] = 0
        optimized_rows = await ticket_service.list_tickets_optimized(session)
        optimized_queries = query_counter["count"]

    await engine.dispose()

    assert len(baseline_rows) == 28
    assert len(optimized_rows) == 28
    # Baseline runs 1 + 28 = 29 SQL queries; selectinload runs only 2 batched queries!
    assert n_plus_one_queries >= 29
    assert optimized_queries <= 2


@pytest.mark.asyncio
async def test_ai_similarity_endpoint_latency_under_budget(
    async_client: AsyncClient,
) -> None:
    res = await async_client.post(
        "/ai/similar",
        json={"query": "database timeout slow query orders api", "top_k": 3},
    )
    assert res.status_code == 200
    assert res.json()["latency_ms"] < 1500.0
