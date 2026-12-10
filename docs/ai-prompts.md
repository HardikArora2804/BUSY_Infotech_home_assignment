# AI Prompts Log

## Planning & Architecture (Pre-code)

### 1. Initial Architecture & 12-Hour Plan
- **Goal:** Turn the Assignment 10 brief into a concrete 3-day architecture, schema, and build plan.
- **Prompt summary:** Planned the modular monolith architecture (FastAPI + React/Mantine + PostgreSQL), DB-level invariants (partial unique index, append-only `loan_events` trigger, `alert_dismissals` keyed by `loan_id`), and 12-hour block schedule (`plan-v1`).
- **Outcome:** Produced the initial blueprint and build plan (`v1`).

### 2. Adversarial Design Review (caught real bugs before coding)
- **Goal:** Stress-test `v1` against the brief for timezone bugs, privacy leaks, race/test flaws, and deployment risks.
- **What went wrong in v1 / what changed (`v1` → `v2`):**
  1. `v1` used SQL `now()` and `due_at timestamptz`, making time untestable in Python and introducing timezone off-by-one bugs → reversed to injected `Clock` (`:now`/`:today`) and `due_date date`.
  2. `v1` exposed every loan on an item page and borrower names in conflict errors → restricted via the visibility matrix.
  3. `v1` lacked item-level missing state after a loan was marked lost → added `items.missing_since` + availability status.
  4. `v1` deferred the partial unique index and used shared test DB state → shipped index in migration `0003` with rollback-per-test fixture + deterministic lock test.
  5. Added CSRF header protection, `issued` includes overdue alignment, OpenAPI type-drift CI check, and Neon `pool_pre_ping`/`pool_recycle`.

### 3. Antigravity Kickoff & Plan Consolidation (Day 1, Block 1.1)
- **Prompt:** Audited `AGENTS.md`, brief, plan, and blueprint; flagged brief/plan ambiguities, verified local environment (`Python 3.12.10`, `Node 22.23.5`, `WSL 2` with `.wslconfig`, `Docker 29.10.1`), and consolidated commits to a clean ~29–30 commit schedule.

---

## Day 1 Execution (Blocks 1.2–1.6)

### 4. Backend Skeleton, Postgres & CI (Block 1.2)
- **What was built:** FastAPI app, `Clock`, `config.py` URL normaliser, `db.py`, `DomainError`, `docker-compose.yml` (`postgres:16`), Alembic setup, rollback-per-test `conftest.py`, and GitHub Actions backend job.
- **What broke & was fixed:** `alembic.ini` omitted `qualname` under `[logger_sqlalchemy]` and `[logger_alembic]`, causing `KeyError: 'qualname'` on `alembic upgrade head`; added `qualname` + `path_separator = os` and `tzdata` for Windows `ZoneInfo`.

### 5. Frontend Skeleton & OpenAPI Typegen (Block 1.3)
- **What was built:** React 19 + Vite + Mantine + TanStack Query + React Router + `openapi-fetch` client with `X-Requested-With: fetch`, `dump_openapi.py`, and CI drift check (`git diff --exit-code`).
- **What was adjusted:** Made `get_engine()` lazy and validated `Settings` in FastAPI `lifespan` so `dump_openapi.py` works in CI without `DATABASE_URL` set, and added `*.tsbuildinfo` to `.gitignore` in the next commit.

### 6. Auth, Sessions, Roles & CSRF (Block 1.4)
- **What was built:** Migration `0001_users_sessions` (`citext`, `pg_trgm`, `(email::text)` trigram index), Argon2id hashing + dummy-hash equalization, SHA-256 session cookies (`7-day` TTL), `X-Requested-With` CSRF middleware, `5 failed / 5 min` clock-wired rate limiter, auth tests, and Login UI + role-based nav.
- **What went wrong & was fixed:** Calling `with db.begin():` inside routes failed with `InvalidRequestError: A transaction is already begun on this Session` once prior queries triggered SQLAlchemy 2.0 `autobegin`. Moved the unit-of-work transaction into `get_db()` and wrapped test `client` requests in `conftest.py` savepoints.

### 7. Walking Skeleton Deploy & Live Verification (Block 1.5–1.6)
- **What was built:** Multi-stage `Dockerfile`, SPA fallback (`/assets`, `index.html`, `/api/*` 404), idempotent `seed.py` v1, Render + Neon Singapore deployment, and end-to-end live browser verification.
- **What broke & was fixed:**
  1. Docker BuildKit warned on shell-form `CMD` (`JSONArgsRecommended`); switched to JSON `CMD ["sh", "-c", "exec uvicorn ..."]`.
  2. GitHub rejected the first `git push` because the OAuth token lacked `workflow` scope; refreshed `gh auth` with `-s workflow`.
  3. Local Reliance Jio DNS refused queries for `*.aws.neon.tech`; switched Windows DNS to `1.1.1.1` / `8.8.8.8` with DoH.
  4. Live browser verification caught that signing out from `/items` left `state.from=/items` in `RequireAuth`; fixed in `e7cf964`.

---

## Day 2 Execution (Blocks 2.1–2.3)

### 8. Catalogue Items, Custodians & Pickers (Block 2.1)
- **What was built:** Migration `0002_items_custodians`, `Item` & `ItemCustodian` models, shared `list_items` / `escape_like` search, duplicate-code `409` savepoint handling, archive/restore, custodian validation (`422` for non-librarians), `GET /api/me/custodian-items`, `GET /api/users?role=`, and 6 tests in `test_items.py`.
- **What was caught:** Added `GET /api/users?role=` in 2.1 upfront so custodian and borrower pickers exist on Day 2 without retrofitting auth routes later.

### 9. Pure Loan State Machine, DB Invariants, Services, Tests & UI (Block 2.2–2.3)
- **What was built:** Pure `domain/loan_rules.py` transition table + 76 unit checks; migration `0003_loans_events` (`one_open_loan_per_item` partial unique index, `CHECK`s, `forbid_mutation()` triggers on `loan_events`); conditional `UPDATE ... RETURNING` loan services (`request`, `create_direct`, `issue`, `return`, `mark_lost`, `cancel`, `mark_found`, `add_note`), open-loan availability & archive guard; deterministic concurrency, trigger, and IDOR/privacy tests (`100 passed`); Day 2 UI (`CataloguePage`, `ItemDetailPage`, `LoanDetailPage`, `ItemModals`).
- **What was caught & refined:**
  1. Kept `domain/loan_rules.py` free of circular imports with `models.py` by defining `loan_status_enum` / `loan_event_type_enum` explicitly in `models.py`.
  2. Isolated `test_concurrent_requests_only_one_open_loan_survives` in an ephemeral database (`asset_lending_conc_test`) created and dropped around that test so committed concurrency rows never pollute rollback-per-test counts on Day 3.
  3. Verified `POST /api/items/{id}/found` works with no JSON body (`body: LoanActionNoteRequest | None = None`) as called by `CataloguePage`.

---

## Day 3 Execution (Blocks 3.1–3.7)

### 10. Server-Side Loan List, CSV Import & Savepoint Bulk Return/Export (Blocks 3.1–3.3)
- **What was built:** `GET /api/loans` with `:today`-bound `overdue` filter, `CASE`-ranked status sorting, `NULLS LAST` due-date sorting, escaped `ILIKE` search, and forced member scoping; `LoansPage` with URL-synced `useSearchParams` filters + checkboxes; `domain/csv_rows.py` + `POST /api/items/import` + `samples/*.csv` + `ImportPage`; `POST /api/loans/bulk-return` (deduped savepoints) + `GET /api/loans/export.csv` (formula-safe text sanitizer).
- **What broke & was fixed:** `test_loans_list.py` initially called `fixed_clock.advance(days=1)` even though `conftest.py`'s `FixedClock` exposes `.set(datetime)`; updated the tests to `fixed_clock.set(...)` without altering shared test fixtures.

### 11. Dashboard, Overdue Alerts, Realistic Seed & Final Review (Blocks 3.4–3.7)
- **What was built:** `GET /api/dashboard` (local-timezone Monday `returned_this_week`, 8-week `date_trunc('week', closed_at, :tz)` series with Python-filled zero weeks, custodian × status table, member scoping) + `HomePage`; migration `0004_alert_dismissals` + `GET /api/alerts`, `GET /api/alerts/count`, `POST /api/alerts/{loan_id}/dismiss` (`ON CONFLICT DO NOTHING`) + `AlertsPage` & polling nav badge; `seed.py` v2 generating 50 items and 8 weeks of realistic service-layer history with `--reset`.
- **What went wrong & was fixed:**
  1. First `test_dashboard.py` run failed on PostgreSQL 16 with `DatatypeMismatch: CASE types loan_status and character varying cannot be matched` in `_effective_status_expr`; fixed via `else_=cast(Loan.status, Text)`.
  2. Advancing `FixedClock` 20 days forward in `test_dashboard.py` expired the 7-day `session_id` cookie (`401`), confirming session expiry respects the injected clock; added re-login after the time jump.
