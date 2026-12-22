# Session 26: what changed from Session 25

Adds job notifications and one target, `s26_ops`, with its own catalog, prefix, and job name prefix. The pipeline job emails the person who deployed when a run fails or runs longer than `duration_warning_seconds` (default 1800). The freshness alert is created in the workspace, as the lesson shows, and is not part of the code.

**New files**

- none

**Changed files**

- `databricks.yml`
- `resources/jobs.yml`

Everything else is the same as in Session 25.

Tests: 14.
