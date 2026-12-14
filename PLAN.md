# PLAN.md — Implementation Plan for Day 17 (FS09)

1. **Environment & Project Scaffolding**
   - Python `.venv` with FastAPI, Uvicorn, SQLAlchemy 2.0 (async), aiosqlite, httpx, pytest, pytest-asyncio, numpy, python-docx, pillow.
   - React + Vite + TypeScript frontend scaffolded under `frontend/`.
   - Git repository initialized with clean milestone commits.

2. **Backend Modularization & Database (`backend/app/`)**
   - `database.py`: Async SQLAlchemy engine (`sqlite+aiosqlite:///./tickets.db`) + `AsyncSession`.
   - `models.py`: `User`, `Ticket`, `Comment`, `TicketEmbedding` tables.
   - `schemas.py`: Pydantic v2 request/response models.
   - `seed.py`: Seed 24 realistic resolved KB tickets (with rich resolution notes across Auth/SSO, VPN/Network, Laptop/Hardware, Database/API, Billing/Licensing, Email/Access) + 4 active open/in-progress tickets + comments.
   - `routers/auth.py`: Login & current-user dependency.
   - `routers/tickets.py`: Modular ticket CRUD, comments, eager-loaded listing (`selectinload`), plus a toggleable/benchmarkable legacy N+1 simulation route or baseline module for reproducible before/after profiling.
   - `routers/ai.py`: `/ai/similar`, `/ai/reindex`, and `/tickets/{id}/similar` endpoints.

3. **Embeddings & Vector Similarity Service (`backend/app/services/embeddings.py`)**
   - Unified `EmbeddingService`:
     - Uses OpenAI `text-embedding-3-small` when `OPENAI_API_KEY` is present in environment, or deterministic local Semantic Hybrid Vector Embedder (domain concept projection + word/subword TF-IDF + char 3-5-gram L2-normalized vectors) persisted in `ticket_embeddings` (JSON/float vector store) with in-memory vectorized NumPy matrix cache for sub-10 ms cosine similarity search.
   - `VectorIndex` class supporting `upsert`, `search(query_vec, top_k=3, exclude_ticket_id=None)`, and bulk `reindex`.

4. **Frontend React + TypeScript App (`frontend/`)**
   - Ticket dashboard with category/status filters, active tickets, and resolved KB explorer.
   - Ticket detail & KB search drawer displaying **Top 3 Similar Resolved Tickets** with similarity score bars, resolution summaries, and latency metrics.
   - Intentional seeded frontend/API payload bug documented and fixed in Task 4 (Chrome DevTools breakpoint exercise).

5. **Debugging Exercises (Rows 153 & 154)**
   - **Frontend/Network Bug**: Seed a bug where the frontend calls `/ai/similiar` or sends wrong JSON key (`search_text` instead of `query`) AND misreads similarity score scaling (`score * 100` vs `0..1` formatting / filter state bug), capture DevTools Network 404/422 + Sources breakpoint inspection, fix it, verify 200 OK.
   - **Backend Bug**: Seed a bug in `similarity_search` (e.g., forgetting to exclude the current `ticket_id` and failing to clamp/normalize score when `status != 'resolved'`), configure `.vscode/launch.json` with conditional breakpoint (`ticket_id == 25`), verify via `debugpy`/VS Code debugger & regression test.

6. **Performance Optimization & Profiling (Row 155)**
   - Benchmark BEFORE (synchronous session + N+1 per-ticket comment query + per-request re-embedding) vs AFTER (async `AsyncSession` + `selectinload` single batched query + cached vector matrix).
   - Run concurrent load test (`scripts/profile_performance.py`) and record before/after avg, p50, p95, p99, RPS.

7. **Evaluation, Testing, Screenshots & Final Document (Rows 156 & 157)**
   - Run 10-query retrieval relevance evaluation (`scripts/eval_retrieval.py`) and log manual grading.
   - Run full `pytest` unit + integration test suite.
   - Run live frontend + backend and capture real screenshots (UI, DevTools/debugging, terminal outputs).
   - Generate polished `.docx` deliverable matching the attached Day 9 PDF standard, plus a `.zip` package if needed.
