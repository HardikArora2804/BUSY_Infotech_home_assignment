# Database Schema

*(Covers migrations `0001_users_sessions` through `0004_alert_dismissals`.)*

## Tables, Columns, and Types

### `users`
- `id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`
- `email CITEXT NOT NULL UNIQUE` — case-insensitive login; GIN trigram index `users_email_trgm` on `(email::text)`
- `name TEXT NOT NULL` — GIN trigram index `users_name_trgm`
- `password_hash TEXT NOT NULL` — Argon2id
- `role user_role NOT NULL` (`'librarian' | 'member'`)
- `created_at TIMESTAMPTZ NOT NULL` *(passed from app `Clock`, no DB default)*

### `sessions`
- `id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`
- `token_hash TEXT NOT NULL UNIQUE` — SHA-256 of 32-byte random cookie token
- `user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE` *(indexed)*
- `created_at TIMESTAMPTZ NOT NULL`, `expires_at TIMESTAMPTZ NOT NULL` *(indexed)*

### `items`
- `id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`
- `code TEXT NOT NULL UNIQUE` — trimmed + uppercased; `CHECK (length(btrim(code)) > 0)`
- `title TEXT NOT NULL` — `CHECK (length(btrim(title)) > 0)`; GIN trigram index `items_title_trgm`
- `category TEXT NOT NULL` — `CHECK (length(btrim(category)) > 0)` *(indexed)*
- `archived_at TIMESTAMPTZ` — `NULL` = active; reversible archive preserving loan history
- `missing_since TIMESTAMPTZ` — set atomically when a loan is marked `lost`; cleared by `"Mark found"`
- `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

### `item_custodians`
- `item_id BIGINT NOT NULL REFERENCES items(id) ON DELETE CASCADE`
- `librarian_id BIGINT NOT NULL REFERENCES users(id)` *(indexed: `ix_item_custodians_librarian_id`)*
- `assigned_at TIMESTAMPTZ NOT NULL`
- `PRIMARY KEY (item_id, librarian_id)`

### `loans`
- `id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`
- `item_id BIGINT NOT NULL REFERENCES items(id)` *(no cascade)*
- `borrower_id BIGINT NOT NULL REFERENCES users(id)` *(indexed)*
- `status loan_status NOT NULL` (`'requested' | 'issued' | 'returned' | 'lost' | 'cancelled'`)
- `requested_at TIMESTAMPTZ NOT NULL` *(indexed, no DB default)*
- `issued_at TIMESTAMPTZ`
- `due_date DATE` — calendar date in `APP_TIMEZONE` (`overdue` computed as `status = 'issued' AND due_date < :today`)
- `closed_at TIMESTAMPTZ`
- **Constraints & Indexes:**
  - `CHECK issued_fields`: `status IN ('requested', 'cancelled') OR (issued_at IS NOT NULL AND due_date IS NOT NULL)`
  - `CHECK closed_fields`: `status IN ('requested', 'issued') OR closed_at IS NOT NULL`
  - **Partial unique index `one_open_loan_per_item`:** `UNIQUE ON loans (item_id) WHERE status IN ('requested', 'issued')`
  - `ix_loans_status_due_date` on `(status, due_date)`

### `loan_events`
- `id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY`
- `loan_id BIGINT NOT NULL REFERENCES loans(id)` *(no cascade)*
- `type loan_event_type NOT NULL` (`'requested' | 'issued' | 'returned' | 'lost' | 'cancelled' | 'found' | 'note'`)
- `actor_id BIGINT NOT NULL REFERENCES users(id)`
- `note TEXT`
- `occurred_at TIMESTAMPTZ NOT NULL` *(no DB default)*
- `INDEX ix_loan_events_loan_id_occurred_at` on `(loan_id, occurred_at)`
- **Triggers (`forbid_mutation()`):** `BEFORE UPDATE OR DELETE` (per row) and `BEFORE TRUNCATE` (per statement) raise an exception so history cannot be altered or deleted.

### `alert_dismissals`
- `loan_id BIGINT PRIMARY KEY REFERENCES loans(id)` — keyed per loan so a later overdue loan on the same item alerts again
- `dismissed_by BIGINT NOT NULL REFERENCES users(id)`
- `dismissed_at TIMESTAMPTZ NOT NULL` *(no DB default)*

---

## Relationships (1-to-Many vs Many-to-Many)
- `users` → `sessions`: **1-to-many**
- `items` → `loans`: **1-to-many** (at most one open loan enforced by partial unique index)
- `users` (borrower) → `loans`: **1-to-many**
- `loans` → `loan_events`: **1-to-many** (append-only timeline)
- `items` ↔ `users` (custodians) via `item_custodians`: **many-to-many**
- `loans` → `alert_dismissals`: **1-to-0..1** (optional per-loan dismissal record)

---

## Constraints: Database vs Application

| Rule | Enforced Where | Why |
|---|---|---|
| One open loan per item | **DB** (partial unique index `one_open_loan_per_item`) | Concurrency-critical: prevents race between simultaneous requests/issues |
| Unique `items.code` & `users.email` | **DB** (`UNIQUE` + `citext`) | Concurrency-critical uniqueness |
| Issued/closed timestamp & `due_date` invariants | **DB** (`CHECK` constraints) | Guarantees valid state rows regardless of caller |
| Immutable `loan_events` | **DB** (`forbid_mutation` trigger; app owner can still bypass unless `app_rw` role is added) | Guarantees append-only audit trail |
| State machine transitions & readable reasons | **App + DB** (`loan_rules.py` + conditional `UPDATE ... WHERE status IN ...`) | App produces human-readable errors; conditional `UPDATE` guarantees atomicity |
| Custodian must have `role = 'librarian'` | **App** (`services/items.py` → `422`) | Cross-table role check without heavy triggers |
| Idempotent alert dismissal (`ON CONFLICT DO NOTHING`) | **App + DB** (`alert_dismissals.loan_id` PK + `services/alerts.py`) | Double-click / concurrent dismiss never raises `500` |
| Overdue-only dismissal & member visibility scoping | **App** (`services/alerts.py`, `services/loans.py`) | Context-dependent workflow and privacy rules |

> **Security hardening note:** Because the `app_rw` least-privilege Postgres role split was cut to fit the 12-hour budget, the application runtime connects as the schema owner, which can technically bypass `forbid_mutation()` triggers via SQL DDL; splitting `app_rw` (`SELECT, INSERT` only on `loan_events`) is a straightforward next hardening step.

---

## Deliberate Denormalisation
**None intentionally** (`loans.status` is maintained transactionally alongside `loan_events` rather than replaying events on every read, avoiding full event sourcing). `items.current_loan_id` was rejected to avoid stale-pointer bugs.

## What Breaks First at 100× Data
1. **Cross-table `ILIKE` search in `GET /api/loans`:** Combining `Item.title`, `Item.code`, `User.name`, and `User.email` inside `OR` forces Postgres away from single-table `pg_trgm` GIN indexes into sequential/hash joins as loans grow into millions. Fix: materialize a maintained `tsvector` or split item vs borrower search.
2. **Exact `COUNT(*)` + deep `OFFSET` pagination (`list_items`, `list_loans`):** `OFFSET` scans and discards `N` rows per page, and exact `COUNT(*)` slows down under wide filters. Fix: keyset/cursor pagination and capped/estimated totals.
3. **Live dashboard aggregates & custodian join (`get_dashboard`):** Full-table `GROUP BY` scans over `loans` joined to `item_custodians` and `date_trunc('week', ...)` run on every `/` load. Fix: partial covering index on `(closed_at) WHERE status = 'returned'` or short-lived summary caching.
4. **Unbounded `loan_events` & `sessions` growth:** `loan_events` grows indefinitely by design and `sessions` retains expired rows without a cleanup job; partitioning old `loan_events` or pruning expired sessions handles long-term growth.
