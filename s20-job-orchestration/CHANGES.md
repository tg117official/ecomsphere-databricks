# Session 20: what changed from Session 19

Splits ingestion into two parallel tasks, relational and files. Silver waits for both. Adds run conditions, a retry, and a failure handler.

**New files**

- `tests/test_orchestration.py`

**Changed files**

- `notebooks/ecomsphere/ingestion.py`
- `notebooks/ecomsphere/operations.py`
- `notebooks/task.py`
- `resources/jobs.yml`

Everything else is the same as in Session 19.

Tests: 10.
