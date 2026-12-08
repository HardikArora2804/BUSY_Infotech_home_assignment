# Asset Lending

A shared-equipment lending library web app replacing paper sign-out sheets.

## What it does
- **Roles & auth:** Email/password login with server-enforced `librarian` and `member` roles.
- **Catalogue & custodians:** Librarians create, edit, archive/restore items and assign item custodians; members see active items and live availability.
- **Loan lifecycle & history:** Loans follow `Requested -> Issued -> Returned` (with `Issued -> Lost` and `Requested -> Cancelled`), overdue status computed from due dates, one open loan enforced per item, and an append-only event timeline.
- **Search, bulk & reporting:** Server-side search/filter/sort/pagination, CSV item import with per-row reports, partial-success bulk returns, CSV export of loans currently out, dashboard metrics/charts, and dismissible overdue alerts that reappear on a new overdue loan.

## Local setup
*(Added in Block 1.2–1.3)*

## Documentation
- [Architecture](docs/architecture.md)
- [Schema](docs/schema.md)
- [Build Plan](docs/plan.md)
- [Design Decisions](docs/decisions.md)
- [AI Prompts Log](docs/ai-prompts.md)
