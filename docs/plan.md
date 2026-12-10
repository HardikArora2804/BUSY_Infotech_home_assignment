# Build Plan

## Strategy & Order
Built as a **3 days × 4 hours (12h total)** plan instead of 6 × 2h sessions so each day closes a cohesive deployable milestone (walking skeleton on Day 1, core invariants on Day 2, reporting/search/alerts on Day 3) and reserves daily review/fix buffer instead of spreading context-switching overhead across six small bursts:
1. **Day 1 (4h) — Walking skeleton & auth:** Repo/docs, backend + local Postgres + rollback test harness, React/Mantine + OpenAPI typegen, session-cookie auth + CSRF + roles, and early Render/Neon deploy. *(Proves deployment, DB connectivity, and server-side auth on Day 1.)*
2. **Day 2 (4h) — Core domain & DB invariants:** Items + custodians + availability, pure loan state machine + migration `0003` (`one_open_loan_per_item`, `loan_events` trigger) + deterministic concurrency & IDOR tests + core UI.
3. **Day 3 (4h) — Search, bulk, dashboard, alerts & polish:** Server-side loan list, CSV import report, savepoint bulk return + safe CSV export, dashboard + 8-week series, overdue alerts + re-appearance test, realistic clock-driven seed, and final docs.

## Session Estimates vs Actuals
| Block | Scope | Estimate | Actual | Notes |
|---|---|---|---|---|
| 1.1 | Repo, ignore files, initial docs & review trail | 25 min | 25 min | 2 commits (`0a8267d`, `8e3a9be`) |
| 1.2 | Backend skeleton, local Postgres, test harness, CI | 43 min | 48 min | 2 commits (`71e8961`, `4310862`); fixed `alembic.ini` `qualname` |
| 1.3 | Frontend skeleton, OpenAPI codegen, CI typecheck | 29 min | 47 min | 1 commit (`c8a12e4`); first `npm install` + build verification |
| 1.4 | Auth, hashed sessions, CSRF, role checks & UI | 66 min | 66 min | 2 commits (`9fb3086`, `3311a24`); fixed `get_db()` unit-of-work autobegin |
| 1.5 | Dockerfile, SPA fallback, seed v1, Render + Neon deploy | 36 min | 36 min (+deploy) | 1 commit (`e46759d`); fixed Jio DNS for Neon + verified live URL |
| 1.6 | Day 1 docs + adversarial review loop | 19 min | ~35 min | Sign-out redirect fix (`e7cf964`) + Day 1 docs/review (`237d6bb`) |
| 2.1 | Items, custodians, availability, search | 46 min | 48 min | 2 commits (`c5891ee`, `f0e2da7`); added `GET /api/users?role=` |
| 2.2 | Loan state machine, DB constraints, services, tests, UI | 172 min | ~180 min active | 5 commits (`65eebec`–`0aff0ed`); isolated concurrency DB test (`100 passed`) |
| 2.3 | Day 2 docs + review loop + buffer | 21 min | ~21 min | Verified `found` without body, `day-2.md`, `schema.md`, `decisions.md` |
| 3.1 | Server-side loan list (search/filter/sort/paginate) | 47 min | ~50 min active | 2 commits (`c11a37a`, `7712618`) |
| 3.2 | CSV item import + per-row report + samples | 37 min | ~40 min active | 2 commits (`2d1b894`, `f31cb3a`) |
| 3.3 | Bulk return (savepoints) + CSV export | 43 min | ~40 min active | 2 commits (`03a5818`, `4143385`) |
| 3.4 | Dashboard counts, breakdowns, 8-week chart | 48 min | ~45 min active | 2 commits (`b983d90`, `2dd5f32`); fixed Postgres `CASE` enum cast |
| 3.5 | Overdue alerts + dismiss + re-alert test | 39 min | ~4 min (continuous) | 2 commits (`0406ff7` at 17:22, `baa37c5` at 17:24; timer disabled to wrap up fast) |
| 3.6 | Realistic clock-seeded demo data | 17 min | ~2 min (continuous) | 1 commit (`537ff21` at 17:27); seeded 50 items, 11 users via services |
| 3.7 | Day 3 review loop, final docs, submission | 11 min | ~3 min (continuous) | 1 commit (`4c28561` at 17:29); Day 3 review + final docs |
| 3.8 | Pre-submission audit fixes (mobile, commit scope, CSV, locks) | — | ~25 min | Fixed 13 review findings (Burger nav, `scope="function"`, `update_item` 409, CSV/lock/validation fixes) |

## What Was Cut When Short
- All 10 required brief goals, core safeguards, and tests shipped in full without cuts.
- Optional post-goal hardening left out to stay within the 12-hour budget: splitting a restricted `app_rw` database runtime role (documented in `docs/schema.md`) and adding a daily `--top-up` GitHub Action (documented in `SUBMISSION.md`; use `python -m app.seed --reset` pre-submission instead).
