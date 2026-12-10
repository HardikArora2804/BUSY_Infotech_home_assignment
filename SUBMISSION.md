# Submission

- **GitHub repository:** `https://github.com/HardikArora2804/BUSY_Infotech_home_assignment`
- **Live application URL:** `https://busy-infotech-asset-lending.onrender.com`

## Demo Credentials

| Role | Name | Email | Password |
|---|---|---|---|
| Librarian | Kiran Deshmukh | `kiran.deshmukh@example.com` | `shelf-check-84` |
| Member | Sneha Pillai | `sneha.pillai@example.com` | `studio-loan-29` |

*(Additional demo accounts seeded by `python -m app.seed`: librarians `ananya.iyer@example.com` / `lens-vault-51`, `vikram.nair@example.com` / `rack-audit-63`, and 7 additional member accounts.)*

## Technology Stack Used
- **Backend:** Python 3.12, FastAPI (sync handlers, `Depends(..., scope="function")`), SQLAlchemy 2.0, psycopg 3, Alembic, Pydantic v2, Argon2id (`argon2-cffi`), `pytest` + `httpx` + `ruff`
- **Frontend:** React 19, Vite, TypeScript, Mantine, TanStack Query, React Router, `openapi-fetch` + `openapi-typescript`
- **Database & Hosting:** PostgreSQL 16 on Neon (`ap-southeast-1`), single Docker web service on Render (Singapore), GitHub Actions CI

## Self-Assessment Against the 10 Goals
- [x] **1. Accounts and roles:** Email/password auth with SHA-256 session cookies, CSRF header check, rate limiting, and server-side `librarian` vs `member` scoping (`403`/`404`).
- [x] **2. Catalogue items:** Create, edit, archive, and restore items with normalized codes, availability badges, and default active-only member view.
- [x] **3. Loans:** Member item requests, librarian direct issue, and full loan history per item (scoped to own loans for members).
- [x] **4. Loan lifecycle with rules:** Pure transition table + conditional `UPDATE ... RETURNING`, `one_open_loan_per_item` partial unique index, derived `Overdue` state, `Missing` recovery (`Mark found`), and `Cancelled` requests.
- [x] **5. Custodians:** Multiple librarian custodians per item (`422` for non-librarians) and dedicated `"My custodian items"` view.
- [x] **6. Finding loans:** Server-side `ILIKE` search (`%`/`_` escaped), status/item/borrower filters, allowlisted stable sorting, URL-synced filters, and pagination.
- [x] **7. Bulk import, bulk return, CSV export:** Line-by-line UTF-8 CSV import with per-row error reporting (`samples/*.csv`), savepoint-isolated bulk returns, and formula-safe CSV export of items out.
- [x] **8. Dashboard:** Headline metrics matching `/loans` totals, status breakdown, custodian breakdown (`Unassigned` + shared counting), and 8-week local-timezone return chart.
- [x] **9. Immutable loan history:** Chronological `loan_events` timeline with optional notes, protected by PostgreSQL `BEFORE UPDATE/DELETE/TRUNCATE` triggers.
- [x] **10. Overdue loan alerts:** Live nav count badge, dismissible alerts stored in `alert_dismissals(loan_id PK)`, and automatic re-alerting on future overdue loans.

## Time Spent & Notes
- **Time spent:** ~12.5 hours total.
- **Cold-start note:** Render's free tier sleeps after ~15 minutes of inactivity and takes around a minute to wake on the first request; Neon wakes from idle in a few hundred milliseconds.
