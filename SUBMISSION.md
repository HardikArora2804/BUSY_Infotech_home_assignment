# Submission

- **GitHub repository:** `https://github.com/HardikArora2804/BUSY_Infotech_home_assignment`
- **Live application URL:** `https://busy-infotech-asset-lending.onrender.com`

## Demo Credentials

| Role | Name | Email | Password |
|---|---|---|---|
| Librarian | Kiran Deshmukh | `kiran.deshmukh@example.com` | `shelf-check-84` |
| Member | Sneha Pillai | `sneha.pillai@example.com` | `studio-loan-29` |

*(Additional seeded demo accounts created by `python -m app.seed`: librarians `ananya.iyer@example.com` / `lens-vault-51`, `vikram.nair@example.com` / `rack-audit-63`, and 7 additional member accounts.)*

## Hosting, Cold-Start & Demo Data Notes
- Hosted as a single Render Docker web service (Singapore) serving both `/api/*` and the built React SPA on the same origin, backed by Neon PostgreSQL 16 (Singapore `ap-southeast-1`).
- **Cold-start note:** Render's free tier spins down after ~15 minutes of inactivity and took ~56 seconds to wake on cold start during verification; Neon wakes from scale-to-zero in a few hundred milliseconds.
- **Demo data ageing:** Demo history is seeded with an 8-week advancing clock anchored to seed time; without a scheduled top-up job, relative `"returned this week"` and overdue counts age with calendar time unless reseeded (`python -m app.seed --reset`).

## Goal Checklist (1–10)
- [x] 1. Accounts and roles
- [x] 2. Catalogue items
- [x] 3. Loans
- [x] 4. Loan lifecycle with rules
- [x] 5. Custodians
- [x] 6. Finding loans
- [x] 7. Bulk import, bulk return, CSV export
- [x] 8. Dashboard
- [x] 9. Immutable loan history
- [x] 10. Overdue loan alerts
