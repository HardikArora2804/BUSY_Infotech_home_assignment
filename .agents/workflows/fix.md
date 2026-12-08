---
description: Fix one accepted review finding with a test that proves it, as a single commit
---

1. My request names one finding from a `docs/reviews/day-N.md` file. Read the finding and the
   code it points to.
2. If possible, first write or extend a test that fails because of the problem. Run it and show
   me that it fails.
3. Make the smallest fix that makes the test pass, without changing unrelated code. Run the full
   checks.
4. Show the diff, the check output, and a commit message. The message is
   `fix(<scope>): <summary>`, with a body that says what the review found and how the fix
   addresses it.
5. Wait for me to reply "commit", then stage only those files by name and commit.
