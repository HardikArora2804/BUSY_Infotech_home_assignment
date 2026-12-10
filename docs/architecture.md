# Architecture

## Overview
The app runs as a single Docker service on Render that serves both the React frontend and the FastAPI backend from the same URL, connected to a PostgreSQL 16 database on Neon.

```text
Browser (React + Mantine + TanStack Query)
   │  HTTPS requests with session cookie + X-Requested-With header
   ▼
Render Web Service (Singapore)
   ├── Static files         -> serves built React pages & assets
   ├── API routes (api/)    -> handles requests and reads/validates inputs
   ├── Auth helpers (auth/) -> Argon2 password checks, hashed session cookies, CSRF & rate limit
   ├── Rules (domain/)      -> pure Python checks for loan transitions and CSV rows
   ├── Services (services/) -> database logic that takes (db, actor, now, ...)
   └── SQLAlchemy + psycopg -> pooled Postgres connection with keep-alive checks
   │
   ▼
Neon PostgreSQL 16 (Singapore)
   └── tables, unique open-loan index, and append-only triggers on loan history
```

Locally, `docker-compose.yml` runs PostgreSQL 16, Uvicorn runs FastAPI on port 8000, and Vite runs the React dev server on port 5173 while forwarding `/api/*` requests to port 8000. On every push, GitHub Actions runs `ruff` linting, Alembic migrations, `pytest`, an OpenAPI type check, and the frontend build.

## How the Pieces Talk to Each Other
`backend/scripts/dump_openapi.py` exports the API spec into `backend/openapi.json` without needing a running database, and `openapi-typescript` builds `frontend/src/api/schema.d.ts` from it. Because CI checks for differences after regenerating these files, frontend TypeScript types stay aligned with backend endpoints.

Login checks the password with Argon2, saves a SHA-256 hash of a random session token in the `sessions` table, and sends that token back in an `HttpOnly` cookie (`SameSite=Lax`). To prevent cross-site form attacks (`POST`/`PUT`/`PATCH`/`DELETE`), middleware in `backend/app/auth/csrf.py` checks for an `X-Requested-With: fetch` header added by `frontend/src/api/client.ts`.

Database transactions are managed per request using `Depends(get_db, scope="function")`, so changes are committed to Postgres before the response is sent back to the browser. Services never commit on their own. Both custom `DomainError` exceptions and FastAPI input validation errors return a simple `{code, message}` JSON response so the UI can show clear messages.

## Example Request Path: Librarian Marks Loan `#42` Returned

1. On `frontend/src/pages/LoanDetailPage.tsx`, the librarian types an optional note and clicks **Mark returned**.
2. `frontend/src/api/client.ts` sends `POST /api/loans/42/return` with the `session_id` cookie and `X-Requested-With: fetch`.
3. `backend/app/auth/csrf.py` verifies the custom header is present.
4. `get_db` starts a database transaction (`session.begin()`), `require_librarian` confirms the cookie belongs to a valid librarian user, and `get_clock()` passes UTC `now` plus local `today` (`Asia/Kolkata`).
5. `return_loan_route` in `backend/app/api/loans.py` calls `loans_service.return_loan(...)`.
6. `validate_transition` in `backend/app/domain/loan_rules.py` confirms an `issued` loan can move to `returned` when triggered by a librarian.
7. `loans_service` runs a conditional `UPDATE loans SET status='returned', closed_at=:now WHERE id=42 AND status IN ('issued') RETURNING id` (returning `409` if someone else already updated it) and inserts a `returned` row into `loan_events` with the note.
8. When the route finishes, `get_db` commits both changes together and returns `200`, prompting the frontend to refresh loan, item, dashboard, and alert views.
