---
description: Adversarial review of the day's commits against the brief; read-only, findings only
---

1. My request gives a starting commit or tag. Run `git log --oneline <start>..HEAD` and
   `git diff <start>..HEAD`.
2. Review the diff against:
   - the goals I name from `planning/brief.md`
   - Part B of `planning/PROJECT-PLAN.md`
   - `AGENTS.md`
3. Look for:
   - requirement gaps (quote the brief line)
   - authorization holes (wrong role, other members' data, 403 vs 404)
   - race conditions and missing transactions
   - time and timezone bugs
   - API and UI disagreeing
   - unsafe SQL or search escaping
   - missing or weak tests
   - leaked secrets
4. **Change no code.** Output a numbered list. For each finding give:
   - severity (critical / major / minor)
   - evidence: `file:line`, plus the brief quote if relevant
   - why it matters
   - a suggested fix
5. Stop. I'll verify each finding myself and decide which ones to fix.
