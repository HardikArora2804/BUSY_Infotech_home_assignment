# Database Schema

*(Updated after Migration `0003`; `alert_dismissals` in Migration `0004` will be added on Day 3.)*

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

---

## Relationships (1-to-Many vs Many-to-Many)
- `users` → `sessions`: **1-to-many**
- `items` → `loans`: **1-to-many** (at most one open loan enforced by partial unique index)
- `users` (borrower) → `loans`: **1-to-many**
- `loans` → `loan_events`: **1-to-many** (append-only timeline)
- `items` ↔ `users` (custodians) via `item_custodians`: **many-to-many**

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
| Member scoping & borrower identity privacy | **App** (server-side filters & conflict error formatting) | Context-dependent authorization |

---

## Deliberate Denormalisation
**None intentionally** (`loans.status` is maintained transactionally alongside `loan_events` rather than replaying events on every read, avoiding full event sourcing). `items.current_loan_id` was rejected to avoid stale-pointer bugs.

## What Breaks First at 100× Data
*(To be finalized in Block 3.7 alongside Day 3 search, bulk, and dashboard queries: exact `COUNT(*)` totals, cross-table `ILIKE` search, live dashboard aggregates, unbounded `loan_events`, and deep `OFFSET` pagination.)*
