# Session 27: what changed from Session 26

Adds one target, `s27_secure`, whose jobs run as a service principal instead of a person. A new variable, `runner_id`, takes that principal's application ID. The target has its own catalog, prefix, and job name prefix, and sets who can manage and view the deployed resources. The service principal and its Unity Catalog grants are created in the workspace, as the lesson shows, and are not part of the code.

**New files**

- none

**Changed files**

- `databricks.yml`

Everything else is the same as in Session 26.

Tests: 14.
