# SupportDesk AI — Day 17 (FS09): Debugging, Performance & Mini-Project 2

Full-stack support ticket platform built spec-first with **FastAPI (modular async routers)**, **SQLAlchemy 2.0 + aiosqlite**, **384-dim semantic embedding Knowledge-Base search**, and **React + Vite + TypeScript**.

## Architecture
- `backend/app/main.py`: FastAPI application, CORS middleware, `X-Process-Time-Ms` timing middleware, startup seeding & vector index sync.
- `backend/app/routers/auth.py`: Authentication & role dependency (`/auth/login`, `/auth/me`).
- `backend/app/routers/tickets.py`: Ticket CRUD, status transitions, comments, eager-loaded listing (`GET /tickets`), baseline N+1 comparison route (`GET /tickets/baseline-n-plus-one`), and per-ticket KB suggestions (`GET /tickets/{id}/similar`).
- `backend/app/routers/ai.py`: Semantic knowledge-base search (`POST /ai/similar`) and bulk re-indexing (`POST /ai/reindex`).
- `backend/app/services/embeddings.py`: Hybrid semantic + lexical + subword 384-dim embedder (with optional `OPENAI_API_KEY` adapter) and SQLite-backed vector collection with NumPy cosine matrix search.
- `frontend/`: React + Vite TypeScript UI with ticket queue, filters, detail view, and Top 3 Similar Resolved Tickets panel.

## Quickstart (Windows PowerShell)

### 1. Backend
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### 2. Frontend
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```
Open `http://127.0.0.1:5173`.

### 3. Tests, Evaluation & Profiling
```powershell
.\.venv\Scripts\python.exe -m pytest -v backend/tests --cov=app --cov-report=term-missing
.\.venv\Scripts\python.exe scripts/eval_retrieval.py
.\.venv\Scripts\python.exe scripts/profile_performance.py
.\.venv\Scripts\python.exe scripts/debug_session.py
```

## AI-vs-Human Contribution & Verification
- **AI-assisted**: Initial FastAPI router boilerplate, seed ticket corpus, React component layout, and test scaffolding.
- **Human-verified & corrected**:
  - Diagnosed and fixed seeded frontend JSON payload mismatch (`search_text` -> `query`) via Chrome DevTools Network/Sources breakpoint.
  - Diagnosed and fixed self-match bug in `/tickets/{id}/similar` (`exclude_ticket_id` omission) via `.vscode/launch.json` conditional breakpoint (`ticket_id == 1 and top_match_id == 1`).
  - Eliminated N+1 query pattern on `GET /tickets` using `selectinload`, verified via SQL query event listener test and concurrent load profiling.
  - Verified 10/10 retrieval relevance (`>= 7/10` pass threshold) and `p95 < 1.5 s` latency target.
