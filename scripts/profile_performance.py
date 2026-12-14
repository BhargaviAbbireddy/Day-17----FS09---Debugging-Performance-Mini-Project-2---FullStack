from __future__ import annotations

import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_initial_data  # noqa: E402
from app.services.embeddings import knowledge_base  # noqa: E402


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, max(0, int(round((pct / 100.0) * (len(sorted_values) - 1)))))
    return sorted_values[idx]


async def benchmark_endpoint(
    client: AsyncClient,
    method: str,
    url: str,
    total_requests: int = 60,
    concurrency: int = 10,
    json_payload: dict[str, object] | None = None,
) -> dict[str, float]:
    sem = asyncio.Semaphore(concurrency)
    latencies: list[float] = []

    async def hit() -> None:
        async with sem:
            t0 = time.perf_counter()
            if method == "GET":
                resp = await client.get(url)
            else:
                resp = await client.post(url, json=json_payload)
            resp.raise_for_status()
            latencies.append((time.perf_counter() - t0) * 1000.0)

    wall_start = time.perf_counter()
    await asyncio.gather(*(hit() for _ in range(total_requests)))
    wall_s = time.perf_counter() - wall_start

    latencies.sort()
    return {
        "requests": total_requests,
        "concurrency": concurrency,
        "min_ms": round(latencies[0], 2),
        "avg_ms": round(statistics.mean(latencies), 2),
        "p50_ms": round(percentile(latencies, 50), 2),
        "p95_ms": round(percentile(latencies, 95), 2),
        "p99_ms": round(percentile(latencies, 99), 2),
        "max_ms": round(latencies[-1], 2),
        "rps": round(total_requests / wall_s, 1),
    }


async def run_profiling() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "perf.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
        SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with SessionLocal() as session:
            await seed_initial_data(session)

        sql_count = {"n": 0}

        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def on_sql(*_args) -> None:
            sql_count["n"] += 1

        async def override_get_db():
            async with SessionLocal() as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db

        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://perf") as client:
                # Warm up once
                await client.get("/tickets")

                # Single-request SQL query count comparison
                sql_count["n"] = 0
                await client.get("/tickets/baseline-n-plus-one")
                sql_before = sql_count["n"]

                sql_count["n"] = 0
                await client.get("/tickets")
                sql_after = sql_count["n"]

                # Load test BEFORE vs AFTER for /tickets
                before_stats = await benchmark_endpoint(
                    client, "GET", "/tickets/baseline-n-plus-one", total_requests=60, concurrency=10
                )
                after_stats = await benchmark_endpoint(
                    client, "GET", "/tickets", total_requests=60, concurrency=10
                )

                # Load test for AI Knowledge-Base Similarity Search
                ai_stats = await benchmark_endpoint(
                    client,
                    "POST",
                    "/ai/similar",
                    total_requests=100,
                    concurrency=10,
                    json_payload={
                        "query": "VPN certificate expired cannot access corporate tools",
                        "top_k": 3,
                    },
                )
        finally:
            app.dependency_overrides.clear()
            knowledge_base._records = []
            knowledge_base._matrix = None
            await engine.dispose()

        speedup = round(before_stats["p95_ms"] / max(after_stats["p95_ms"], 0.01), 2)
        summary = {
            "tickets_sql_queries_before_n_plus_one": sql_before,
            "tickets_sql_queries_after_selectinload": sql_after,
            "tickets_before_n_plus_one": before_stats,
            "tickets_after_async_selectinload": after_stats,
            "tickets_p95_speedup_x": speedup,
            "ai_similar_search": ai_stats,
            "ai_p95_under_1500ms": ai_stats["p95_ms"] < 1500.0,
        }
        out_path = Path(__file__).resolve().parent / "perf_results.json"
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        print("=== Day 17 Performance & Profiling Benchmark ===")
        print(
            f"SQL queries per GET /tickets -> BEFORE (N+1): {sql_before} | "
            f"AFTER (selectinload): {sql_after}"
        )
        print(
            f"GET /tickets BEFORE (N+1) : avg={before_stats['avg_ms']}ms "
            f"p50={before_stats['p50_ms']}ms p95={before_stats['p95_ms']}ms "
            f"({before_stats['rps']} req/s)"
        )
        print(
            f"GET /tickets AFTER (Async): avg={after_stats['avg_ms']}ms "
            f"p50={after_stats['p50_ms']}ms p95={after_stats['p95_ms']}ms "
            f"({after_stats['rps']} req/s) -> {speedup}x faster p95"
        )
        print(
            f"POST /ai/similar (100 req, c=10): avg={ai_stats['avg_ms']}ms "
            f"p50={ai_stats['p50_ms']}ms p95={ai_stats['p95_ms']}ms "
            f"p99={ai_stats['p99_ms']}ms ({ai_stats['rps']} req/s) | "
            f"Target <1500ms: {'PASS' if summary['ai_p95_under_1500ms'] else 'FAIL'}"
        )
        return summary


if __name__ == "__main__":
    asyncio.run(run_profiling())
