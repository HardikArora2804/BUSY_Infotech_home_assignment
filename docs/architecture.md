# Architecture

## Moving Pieces & Where Each Runs

```text
Browser (React 19 + Vite + Mantine + TanStack Query + openapi-fetch)
   │  same-origin HTTPS fetch, HttpOnly session_id cookie + X-Requested-With: fetch
   ▼
Render Docker Web Service (Single Container, Singapore)
   ├── StaticFiles / SPA fallback  → serves built Vite bundle (./static) & index.html
   ├── FastAPI api/                → thin sync handlers (auth, users, items, imports, loans, dashboard, alerts, health)
   ├── auth/                       → Argon2id hashing, SHA-256 session tokens, CSRF middleware & login rate limit
   ├── domain/                     → pure Python rules with zero I/O (loan_rules.py, csv_rows.py)
   ├── services/                   → transactional use-cases taking (db, actor, now, ...) without committing
   └── SQLAlchemy 2.0 + psycopg 3  → pool_pre_ping=True, pool_recycle=240, pool_size=5
   │
   ▼
Neon PostgreSQL 16 (ap-southeast-1, Singapore)
   └── extensions (citext, pg_trgm), CHECKs, partial unique index one_open_loan_per_item & loan_events triggers
```

- **Local development:** Docker Compose runs `postgres:16` on `:5432`, FastAPI runs on `:8000` via `uvicorn`, and Vite proxies `/api/*` to `:8000` so same-origin `SameSite=Lax` cookies work identically in dev and production.
- **CI (GitHub Actions):** Runs `ruff check .`, `alembic upgrade head`, and `pytest -q` against a `postgres:16` container, plus runs `dump_openapi.py` and `openapi-typescript` and fails via `git diff --exit-code` if `backend/openapi.json` or `frontend/src/api/schema.d.ts` are stale before `npm run build`.

## How They Talk to Each Other
- **Typed contract:** `backend/scripts/dump_openapi.py` emits `backend/openapi.json` directly from `app.openapi()` without connecting to Postgres, and `openapi-typescript` generates `frontend/src/api/schema.d.ts` consumed by `frontend/src/api/client.ts`.
- **Auth & CSRF:** `POST /api/auth/login` verifies Argon2id hashes, stores a SHA-256 digest of a 32-byte random token in `sessions`, and sets an `HttpOnly; SameSite=Lax` cookie (`Secure` in `ENV=prod`). Middleware in `app/auth/csrf.py` requires `X-Requested-With: fetch` on all `POST`/`PUT`/`PATCH`/`DELETE` requests.
- **Unit of work & errors:** `Depends(get_db, scope="function")` opens and commits `with Session(...) as session, session.begin():` before sending the HTTP response; services never call `commit()`, and only `bulk_return_loans` and duplicate-code/open-loan handlers use inner savepoints (`db.begin_nested()`). Both `DomainError` and FastAPI `RequestValidationError` map uniformly to structured `{code, message}` JSON responses displayed directly by the UI.

## Representative Request Path End-to-End: Librarian Returns Loan `#42`

1. **Browser (`frontend/src/pages/LoanDetailPage.tsx`):** Librarian enters an optional note and clicks **Mark returned**, triggering `transitionMutation.mutate("return")`.
2. **Typed client (`frontend/src/api/client.ts`):** `openapi-fetch` sends `POST /api/loans/42/return` with same-origin cookies and header `X-Requested-With: fetch`.
3. **Middleware (`backend/app/auth/csrf.py`):** Confirms `X-Requested-With: fetch` is present on the mutating request.
4. **Dependencies (`backend/app/auth/deps.py`, `backend/app/db.py`, `backend/app/clock.py`):**
   - `Depends(get_db, scope="function")` opens the request transaction (`session.begin()`) and commits before headers/body leave the server.
   - `require_librarian` hashes the `session_id` cookie with SHA-256, looks up the unexpired session + `User`, and verifies `role == 'librarian'` (or returns `401` / `403`).
   - `get_clock()` provides aware UTC `now` and local `today` in `APP_TIMEZONE` (`Asia/Kolkata`).
5. **Thin route (`backend/app/api/loans.py`):** `return_loan_route` validates `LoanActionNoteRequest` and delegates to `loans_service.return_loan(db, actor, now, today, 42, note=...)`.
6. **Domain + Service (`backend/app/domain/loan_rules.py` & `backend/app/services/loans.py`):**
   - `_load_loan_for_action` fetches loan `#42` and calls `validate_transition(...)` against the pure transition table (`ISSUED → RETURNED`).
   - `_apply_conditional_transition` executes an atomic conditional `UPDATE loans SET status='returned', closed_at=:now WHERE id=42 AND status IN ('issued') RETURNING id` (raising `409` if another writer changed it concurrently).
   - Inserts an immutable `returned` row into `loan_events` (`occurred_at = :now`, optional librarian `note`) and flushes.
7. **Response & UI update:** Exiting `get_db()` commits the transaction (`Loan` update + `LoanEvent` insert atomically). `200 LoanDetailOut` returns updated status + timeline, and TanStack Query invalidates `["loan", 42]`, `["loans"]`, `["items"]`, `["dashboard"]`, and `["alerts-count"]`.

## What We Decided Not to Build
- **Separate frontend host (e.g., Vercel + Render):** Avoided cross-site cookie friction (`SameSite=None` blocked in strict browsers) and CORS setup by serving the React build from FastAPI on one origin.
- **JWTs in `localStorage`:** Avoided because logged-out tokens cannot be revoked immediately server-side.
- **Background cron workers, Redis, WebSockets, or reservation queues:** Overdue status is computed dynamically from `due_date < :today`, single-instance in-memory rate limiting suffices for demo scale, and hold queues were intentionally left in the brief's optional stretch list.
