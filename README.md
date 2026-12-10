# Asset Lending

A shared-equipment lending library web application replacing manual sign-out sheets, built with FastAPI, SQLAlchemy 2.0, PostgreSQL 16, React, Mantine, and TypeScript.

- **Live deployment:** [https://busy-infotech-asset-lending.onrender.com](https://busy-infotech-asset-lending.onrender.com)
- **Submission details & demo credentials:** [SUBMISSION.md](SUBMISSION.md)

## What It Does
- **Accounts & roles (`librarian`, `member`):** Cookie sessions stored as SHA-256 hashes, Argon2id passwords, CSRF header enforcement (`X-Requested-With: fetch`), login rate limiting, and server-side object/role authorization.
- **Catalogue & custodians:** Librarians create, edit, archive/restore items and assign multiple librarian custodians; active catalogue shows real-time availability (`Available`, `Requested`, `Out`, `Overdue`, `Missing`).
- **Loan lifecycle & immutable history:** Enforces `Requested → Issued → Returned` (plus `Issued → Lost` setting `Missing`, librarian `"Mark found"` recovery, and `Requested → Cancelled`), one open loan per item (`one_open_loan_per_item` partial unique index), and an append-only `loan_events` timeline enforced by Postgres triggers.
- **Search, bulk tools, dashboard & alerts:** Server-side loan search/filters/sorting/pagination (`GET /api/loans`), CSV item import with per-row reports (`samples/items_valid.csv` & `samples/items_with_errors.csv`), savepoint-isolated bulk returns, formula-safe CSV export of items currently out, timezone-aware dashboard metrics + 8-week chart, and dismissible overdue alerts keyed by `loan_id`.

## Local Setup

### Prerequisites
- Python 3.12+, Node 22+, Docker Desktop

### 1. Start PostgreSQL and configure `.env`
```powershell
docker compose up -d
copy .env.example .env
```

### 2. Backend migrations, realistic seed & API server
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend dev server
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (Vite proxies `/api/*` to `:8000`).

### 4. Checks & Sample CSVs
```powershell
# Backend lint & full integration suite
cd backend
ruff check .
pytest -q

# OpenAPI type generation & frontend build
cd ..\frontend
npm run gen:api
npm run build
```
Sample CSVs for testing bulk item import live under `samples/`:
- `samples/items_valid.csv` — 5 clean equipment rows
- `samples/items_with_errors.csv` — mixed valid rows + validation/duplicate errors

## Documentation
- [Architecture](docs/architecture.md)
- [Database Schema](docs/schema.md)
- [Build Plan](docs/plan.md)
- [Design Decisions](docs/decisions.md)
- [AI Prompts Log](docs/ai-prompts.md)
