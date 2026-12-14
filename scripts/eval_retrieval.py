from __future__ import annotations

import asyncio
import json
import statistics
import sys
import tempfile
from pathlib import Path

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_initial_data  # noqa: E402
from app.services.embeddings import knowledge_base  # noqa: E402

EVAL_QUERIES: list[dict[str, str]] = [
    {
        "id": "Q1",
        "query": "Unable to connect to company VPN from home Wi-Fi, certificate expired warning",
        "expected_keyword": "vpn handshake",
        "expected_category": "VPN & Network",
    },
    {
        "id": "Q2",
        "query": "Internal corporate Jira and Git domains do not resolve while on WireGuard",
        "expected_keyword": "split-tunnel",
        "expected_category": "VPN & Network",
    },
    {
        "id": "Q3",
        "query": "Okta single sign on loops endlessly and throws HTTP 401 unauthorized",
        "expected_keyword": "okta sso",
        "expected_category": "Auth & SSO",
    },
    {
        "id": "Q4",
        "query": "Got a new phone and my six-digit authenticator TOTP codes are rejected",
        "expected_keyword": "mfa authenticator",
        "expected_category": "Auth & SSO",
    },
    {
        "id": "Q5",
        "query": "Laptop battery drains in under two hours and cooling fan is super noisy",
        "expected_keyword": "battery drains",
        "expected_category": "Laptop & Hardware",
    },
    {
        "id": "Q6",
        "query": "Dual external monitors stay black when connected to USB-C docking station",
        "expected_keyword": "docking station",
        "expected_category": "Laptop & Hardware",
    },
    {
        "id": "Q7",
        "query": "Fetching order list endpoint hits 504 timeout because of too many SQL queries",
        "expected_keyword": "n+1 queries",
        "expected_category": "Database & API",
    },
    {
        "id": "Q8",
        "query": "Concurrent FastAPI POST writes crash with sqlite database is locked error",
        "expected_keyword": "database locked",
        "expected_category": "Database & API",
    },
    {
        "id": "Q9",
        "query": "Users never receive forgot-password email notifications in Outlook inbox",
        "expected_keyword": "password reset",
        "expected_category": "Email & Collaboration",
    },
    {
        "id": "Q10",
        "query": "Vite frontend build crashes with exit code 137 out of memory in CI runner",
        "expected_keyword": "exit code 137",
        "expected_category": "CI/CD & Docker",
    },
]


async def run_evaluation() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "eval.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
        SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with SessionLocal() as session:
            await seed_initial_data(session)

        async def override_get_db():
            async with SessionLocal() as session:
                yield session

        app.dependency_overrides[get_db] = override_get_db
        rows: list[dict[str, object]] = []
        latencies: list[float] = []
        hit_top1 = 0
        hit_top3 = 0

        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://eval") as client:
                for item in EVAL_QUERIES:
                    resp = await client.post(
                        "/ai/similar",
                        json={"query": item["query"], "top_k": 3},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    suggestions = data["suggestions"]
                    latencies.append(float(data["latency_ms"]))

                    top1_match = (
                        len(suggestions) > 0
                        and item["expected_keyword"] in suggestions[0]["title"].lower()
                    )
                    top3_match = any(
                        item["expected_keyword"] in s["title"].lower()
                        for s in suggestions
                    )
                    if top1_match:
                        hit_top1 += 1
                    if top3_match:
                        hit_top3 += 1

                    rows.append(
                        {
                            "id": item["id"],
                            "query": item["query"],
                            "expected_category": item["expected_category"],
                            "top1_title": suggestions[0]["title"] if suggestions else "",
                            "top1_score": suggestions[0]["similarity_score"] if suggestions else 0.0,
                            "top3_titles": [
                                f"#{s['ticket_id']} {s['title']} ({s['similarity_score']:.3f})"
                                for s in suggestions
                            ],
                            "hit_top1": top1_match,
                            "hit_top3": top3_match,
                            "latency_ms": data["latency_ms"],
                        }
                    )
        finally:
            app.dependency_overrides.clear()
            knowledge_base._records = []
            knowledge_base._matrix = None
            await engine.dispose()

        sorted_lat = sorted(latencies)
        p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
        summary = {
            "total_queries": len(EVAL_QUERIES),
            "hit_at_1": hit_top1,
            "hit_at_3": hit_top3,
            "relevance_pass_threshold": 7,
            "passed": hit_top3 >= 7,
            "avg_latency_ms": round(statistics.mean(latencies), 2),
            "p95_latency_ms": round(sorted_lat[p95_idx], 2),
            "results": rows,
        }
        out_path = Path(__file__).resolve().parent / "eval_results.json"
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        print("=== Day 17 Mini-Project 2: 10-Query Retrieval Relevance Evaluation ===")
        print(
            f"{'ID':<4} {'Top-1 Match':<52} {'Score':>6} {'Top-3?':>7} {'ms':>7}"
        )
        print("-" * 82)
        for r in rows:
            title_short = str(r["top1_title"])[:50]
            status_str = "PASS" if r["hit_top3"] else "MISS"
            print(
                f"{r['id']:<4} {title_short:<52} {r['top1_score']:>6.3f} {status_str:>7} {r['latency_ms']:>7.2f}"
            )
        print("-" * 82)
        print(
            f"Hit@1: {hit_top1}/10 | Hit@3: {hit_top3}/10 (Pass >= 7/10) | "
            f"Avg: {summary['avg_latency_ms']} ms | p95: {summary['p95_latency_ms']} ms"
        )
        return summary


if __name__ == "__main__":
    asyncio.run(run_evaluation())
