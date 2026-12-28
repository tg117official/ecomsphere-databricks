# Session 28: what changed from Session 27

This code starts from Session 26, not Session 27, so the `s27_secure` target and the `runner_id` variable are not in it.

Compared with Session 26, it adds one target, `s28_release`, with its own catalog, prefix, and job name prefix, a `release_sha` job tag, and a deployment lock. The release workflow and helper script live in your own repository, as the lesson shows, and are not part of this folder.

**New files**

- none

**Changed files**

- `databricks.yml`

The application code is the same as in Session 26. The average order value change made during the lesson is rolled back.

Tests: 14.
