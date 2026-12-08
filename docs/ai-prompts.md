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

### 3. Antigravity Kickoff & Environment Check (Day 1, Block 1.1)
- **Prompt:** Audited `AGENTS.md`, brief, plan, and blueprint; summarized architecture and decisions; flagged brief/plan ambiguities (member item history visibility, archiving `requested` items, librarian borrowers/notes on cancel, `date_trunc` TZ alignment, concurrency test isolation, CI OpenAPI init without `DATABASE_URL`), verified local tools (`Python 3.12.10`, `Node 22.23.5`, `WSL 2`, `Docker 29.10.1`), and consolidated the commit plan to 29 logical commits.
