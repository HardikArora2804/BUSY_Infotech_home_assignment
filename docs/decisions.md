# Design Decisions

## 1. Stack: FastAPI (sync) + SQLAlchemy 2.0 + React/Mantine + TypeScript
- **Chose:** Python 3.12 + FastAPI (`sync def` handlers), SQLAlchemy 2.0, psycopg 3, Alembic, Pydantic v2 on the backend; React + Vite + Mantine + TanStack Query + `openapi-fetch` (`openapi-typescript`) on the frontend.
- **Rejected:** Django admin/templates (too rigid for custom per-row bulk reports and rule-driven action payloads) or learning a brand-new stack.
- **Why:** FastAPI + Pydantic v2 gives typed validation and an OpenAPI schema from which TypeScript client types are generated automatically; sync SQLAlchemy with raw SQL migrations keeps partial unique indexes and triggers explicit and easy to explain.

## 2. Hosting: Neon Postgres + Single Render Docker Web Service
- **Chose:** Neon free Postgres + one Render Docker web service serving both `/api/*` and the built React SPA on the same origin.
- **Rejected:** Render Postgres free (expires after 30 days), Supabase free (pauses after ~7 days of inactivity), and split Vercel + Render origins (turns session cookies cross-site unless proxied).
- **Why:** Reviewers may open the submission weeks later; Neon wakes from scale-to-zero in milliseconds without expiring in 30 days, and same-origin serving avoids CORS and cross-site cookie blocking (`SameSite=Lax`).

## 3. Time as a Parameter (Later Reversed from v1)
- **Initial v1 choice:** Use SQL `now()` / column defaults for timestamps and store `due_at` as `timestamptz`.
- **Later reversed because:** An adversarial design review showed SQL `now()` cannot be controlled by an injected Python test clock (breaking deterministic overdue/alert tests and realistic historical seeding), and UTC `timestamptz` due dates cause off-by-one overdue and weekly boundary bugs across timezones.
- **Final v2 choice:** Inject a `Clock` (`now` in UTC, `today_local` in `APP_TIMEZONE`), bind `:now` and `:today` explicitly in queries, omit DB defaults on business timestamps, and store `due_date` as `date` (`overdue = status='issued' AND due_date < :today`).

*(Decisions 4+ for lifecycle extensions—Cancelled, one open loan, Lost/Missing—and bulk/security choices will be added in Day 2–3.)*
