# Submission

- **GitHub repository:** `https://github.com/HardikArora2804/BUSY_Infotech_home_assignment`
- **Live application URL:** `https://busy-infotech-asset-lending.onrender.com`

## Demo Credentials

| Role | Name | Email | Password |
|---|---|---|---|
| Librarian | Kiran Deshmukh | `kiran.deshmukh@example.com` | `shelf-check-84` |
| Member | Sneha Pillai | `sneha.pillai@example.com` | `studio-loan-29` |

## Hosting & Cold-Start Note
- Hosted as a single Render Docker web service (Singapore) serving both `/api/*` and the built React SPA on the same origin, backed by Neon PostgreSQL 16 (Singapore `ap-southeast-1`).
- **Cold-start note:** Render's free tier spins down after ~15 minutes of inactivity and took ~56 seconds to wake on cold start during verification; Neon wakes from scale-to-zero in a few hundred milliseconds.

## Goal Checklist (1–10)
- [x] 1. Accounts and roles
- [x] 2. Catalogue items
- [x] 3. Loans
- [x] 4. Loan lifecycle with rules
- [x] 5. Custodians
- [ ] 6. Finding loans
- [ ] 7. Bulk import, bulk return, CSV export
- [ ] 8. Dashboard
- [x] 9. Immutable loan history
- [ ] 10. Overdue loan alerts
