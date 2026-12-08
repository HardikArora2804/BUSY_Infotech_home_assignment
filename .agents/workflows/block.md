---
description: Build one block of the project plan, one commit at a time, stopping for review before each commit
---

1. Read `AGENTS.md`, Part B of `planning/PROJECT-PLAN.md`, and the block named in my request.
   Read the existing code that the block touches.
2. Write an implementation plan. Include:
   - the files to create or change
   - the block's planned commits, in order
   - the tests for each commit
   - any ambiguity or conflict with the brief, the plan or the existing code

   Then **stop and wait for my approval**.
3. For each planned commit, in order:
   1. Implement only that change.
   2. Run the checks that apply (`pytest -q`, `ruff check .`, `npm run build`, `npm run gen:api`).
   3. Show the files changed, the check output, and the proposed commit message.
   4. **Wait for me to reply "commit".** Then stage exactly those files by name and commit.
4. After the last commit, write the walkthrough described in `AGENTS.md`. Don't start the next block.
