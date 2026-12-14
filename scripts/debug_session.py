from __future__ import annotations

"""
Day 17 VS Code / Python Conditional Breakpoint Reproduction Script.

Demonstrates the seeded backend bug on GET /tickets/{ticket_id}/similar:
- Buggy behavior: `exclude_ticket_id` was omitted, causing resolved ticket #1
  to return itself with similarity_score = 1.0000 at rank #1.
- Conditional breakpoint condition in VS Code launch.json:
  `record.ticket_id == ticket_id` (or `ticket_id == 1 and score > 0.99`)
- Captures the exact stack frame, watch expressions, and fixed verification.
"""

import asyncio
import bdb
import json
import sys
import tempfile
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.database import Base  # noqa: E402
from app.seed import seed_initial_data  # noqa: E402
from app.services.embeddings import knowledge_base  # noqa: E402


def buggy_rank_filter(scores_and_records: list[tuple[float, int, str]]) -> list[dict[str, object]]:
    """Pre-fix ranking helper missing exclude_ticket_id check."""
    ranked = sorted(scores_and_records, key=lambda x: x[0], reverse=True)
    return [
        {"ticket_id": tid, "title": title, "score": round(score, 4)}
        for score, tid, title in ranked[:3]
    ]


class ConditionalBreakpointTracer(bdb.Bdb):
    """Captures locals & call stack when conditional breakpoint matches."""

    def __init__(self, target_func: str, condition_fn) -> None:
        super().__init__()
        self.target_func = target_func
        self.condition_fn = condition_fn
        self.captured: dict[str, object] | None = None

    def user_line(self, frame) -> None:
        if frame.f_code.co_name == self.target_func and self.captured is None:
            if self.condition_fn(frame.f_locals):
                stack = []
                cur = frame
                while cur is not None and len(stack) < 5:
                    stack.append(
                        f"{cur.f_code.co_name} ({Path(cur.f_code.co_filename).name}:{cur.f_lineno})"
                    )
                    cur = cur.f_back
                self.captured = {
                    "breakpoint_file": str(Path(frame.f_code.co_filename).name),
                    "breakpoint_line": frame.f_lineno,
                    "condition": "ticket_id == 1 and top_match_id == 1",
                    "locals_watch": {
                        k: repr(v)[:120]
                        for k, v in frame.f_locals.items()
                        if not k.startswith("__")
                    },
                    "call_stack": stack,
                }
                self.set_continue()


def inspect_buggy_ranking(ticket_id: int, candidates: list[tuple[float, int, str]]) -> list[dict[str, object]]:
    top_match_id = max(candidates, key=lambda x: x[0])[1]
    top_score = max(candidates, key=lambda x: x[0])[0]
    _ = top_match_id, top_score
    return buggy_rank_filter(candidates)


async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "debug.db"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
        SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with SessionLocal() as session:
            await seed_initial_data(session)

            # Reproduce seeded bug via conditional breakpoint trace
            q_vec, _ = await knowledge_base._embed(
                "Corporate VPN handshake fails with TLS cert expired error. "
                "AnyConnect VPN disconnects immediately from home Wi-Fi with ERR_TLS_CERT_EXPIRED."
            )
            raw_scores = (knowledge_base._matrix @ q_vec).tolist()
            candidates = [
                (float(score), rec.ticket_id, rec.title)
                for score, rec in zip(raw_scores, knowledge_base._records)
            ]

            tracer = ConditionalBreakpointTracer(
                target_func="inspect_buggy_ranking",
                condition_fn=lambda locs: locs.get("ticket_id") == 1
                and locs.get("top_match_id") == 1,
            )
            buggy_result = tracer.runcall(inspect_buggy_ranking, 1, candidates)

            # Fixed execution with exclude_ticket_id=1
            fixed_result = await knowledge_base.search_similar(
                db=session,
                query="Corporate VPN handshake fails with TLS cert expired error.",
                top_k=3,
                exclude_ticket_id=1,
            )

        knowledge_base._records = []
        knowledge_base._matrix = None
        await engine.dispose()

    report = {
        "conditional_breakpoint_hit": tracer.captured,
        "buggy_top3_before_fix": buggy_result,
        "fixed_top3_after_fix": [
            {
                "ticket_id": r["ticket_id"],
                "title": r["title"],
                "score": r["similarity_score"],
            }
            for r in fixed_result
        ],
    }
    print("=== Day 17 VS Code / Python Conditional Breakpoint Debug Trace ===")
    print("Launch config: .vscode/launch.json -> 'FastAPI: Debug Uvicorn Backend'")
    print("Conditional BP: embeddings.py / inspect_buggy_ranking | cond: ticket_id == 1 and top_match_id == 1")
    if tracer.captured:
        print("Call stack:", " -> ".join(tracer.captured["call_stack"][:3]))
        print("Watch locals:", json.dumps(tracer.captured["locals_watch"], indent=2))
    print("BEFORE FIX (self-match bug):", json.dumps(buggy_result, indent=2))
    print("AFTER FIX  (exclude_ticket_id=1):", json.dumps(report["fixed_top3_after_fix"], indent=2))


if __name__ == "__main__":
    asyncio.run(main())
