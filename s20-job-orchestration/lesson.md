# Session 20 — EcomSphere: Job Orchestration, Dependencies and Failure Handling

## 1. What we will learn

- **Job:** the complete execution unit. Our EcomSphere job coordinates ingestion, transformation and finalization.
- **Task:** one executable step within a job, such as `ingest_files` or `gold_modeling`.
- **Orchestration:** controlling which tasks run, in what order, and under which conditions. It is different from the PySpark code that processes the data.
- **DAG (Directed Acyclic Graph):** a graph of task dependencies. Arrows define direction; a task cannot indirectly depend on itself.
- **Sequential execution:** one task waits for another. Silver must wait for the required Bronze data.
- **Parallel execution:** independent tasks are eligible to execute together. Relational CDC and file ingestion do not write to the same tables.
- **Retry:** automatically run a failed task again, using its configured retry policy.
- **Repair run:** after a failed multi-task job, correct the cause and rerun unsuccessful tasks and their required downstream tasks within the original run.

**Outcome:** turn our existing sequential pipeline into a parallel, dependency-aware job; demonstrate failure handling and repair without losing committed CDC state.

## 2. Start here — existing application

### Step 1 — Check the local repository and workspace

Use Windows Git Bash, the existing `ecomsphere-databricks` repository, the authenticated Databricks Free Edition profile and a writable Unity Catalog catalog. No packaging, additional Python libraries or external source account is needed.

This Markdown contains all application changes. No ZIP, separate patch files or download directory is required. The two inline update blocks change only the necessary lines and preserve the existing corrected SQL, CI workflow and bundle identity.

The training repository starts from commit `b419f6c` (merged Session 19 regression PR #3). Students using their own repository should start from their equivalent clean, merged Session 19 checkpoint.

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
# Continue only when there are no local changes.
git switch main && git pull --ff-only origin main
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** clean, synchronized `main`, commit `b419f6c` in the training repository, eight passing tests. If the regression PR is still open in your own repository, merge it after successful CI checks and required reviews before continuing. If tests fail or local changes exist, stop and investigate.

```bash
# Create a local recovery reference only if it does not already exist.
git show-ref --verify --quiet refs/heads/backup/session20-baseline || \
  git branch backup/session20-baseline HEAD
git switch -c session20-orchestration
```

If the lab branch already exists, inspect and resume it rather than recreating it. Do not reset Git or delete previous branches.

### Step 2 — Create a separate catalog and configure the practice namespace

In Databricks, open a SQL notebook attached to serverless compute (or the SQL editor). Use a new standard Unity Catalog catalog, `cl_ex_20`, for this session. This keeps the original catalog `cl_ex_18` and all previous data intact. The catalog must exist before the application runs; the application creates its own schemas and tables, not the catalog itself.

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_20;
SHOW SCHEMAS IN cl_ex_20;
```

**Expected:** the new catalog is visible, normally with `default` and `information_schema` only. Catalog creation requires appropriate permissions and managed storage. If the command fails, ask the workspace administrator for a writable catalog; do not delete an existing catalog or change its storage configuration. If a catalog already contains a previous Session 20 rehearsal, inspect it and use an unused prefix or the controlled reset at the end of this guide. Do not reset unrelated data.

Alternatively, use **Catalog → Catalogs → Create catalog**, select Standard catalog and name it `cl_ex_20` using the workspace's default managed storage where available.

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_20
export PREFIX=ecomsphere17_s20
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
databricks --version
databricks current-user me
```

Use the existing authenticated profile and the new catalog. The examples below assume these exact values. Choose a unique suffix on a shared workspace; substitute your catalog/prefix in every SQL query and reset command. Keep one owner per namespace.

In Databricks, open **Jobs & Pipelines**. Ensure the existing pipeline and reset jobs have no active or queued runs and no schedule can start them during this lab. The existing job identity will be retained; its deployed parameters will now point to the separate Session 20 namespace. Previous Session 18 data and audit history in `cl_ex_18` remain untouched. The same deployed Dev job is updated to point to `cl_ex_20`; a new catalog does not create a new job or a new bundle state.

Open a SQL notebook attached to serverless compute (or the SQL editor if available) and run:

```sql
SHOW SCHEMAS IN cl_ex_20;
```

**Expected:** no schemas beginning with `ecomsphere17_s20_` on a fresh lab. If they already exist from a rehearsal, use the reset instructions at the end before Batch 1, or resume the documented state. Never reset the original `ecomsphere17_dev` namespace.

Free Edition has serverless compute quotas, including a limit of five concurrent job tasks per account. We use at most two ingestion tasks in parallel, and one pipeline run at a time. Avoid running other jobs during this lab. Eligible tasks might still queue; a DAG permits parallel execution but does not guarantee simultaneous start times or a specific speedup.

## 3. Scenario 1 — Understand the current job

### Step 3 — Inspect the existing job definition

```bash
cat resources/jobs.yml
```

Open **Jobs & Pipelines → existing EcomSphere pipeline → Tasks**. In `dev` mode the job name may have a development prefix. Match the resource key `ecomsphere_pipeline` and the existing job rather than creating a duplicate in the UI.

```mermaid
flowchart LR
    A[setup] --> B[generate_sources] --> C[bronze_ingestion] --> D[quality_and_silver] --> E[gold_modeling] --> F[reconciliation] --> G[finalize]
```

The current `record_failure` task is a separate failure path, not a normal stage. It waits for its configured dependencies and records failures without advancing the watermarks.

| File / key | Responsibility |
|---|---|
| `databricks.yml` | Bundle identity, direct deployment engine, target and variables. |
| `resources/jobs.yml` | Tasks, dependencies, conditions, retry settings. |
| `notebooks/task.py` | One notebook entry point; dispatches a `stage` to its Python function. |
| `notebooks/ecomsphere/ingestion.py` | Reads metadata and runs the appropriate ingestion adapter. |
| `notebooks/ecomsphere/operations.py` | Reconciles business outputs; commits progress or records failure. |

Different task types are useful for different workloads:

| Task type | What it executes |
|---|---|
| Notebook | A notebook, such as our `task.py` entry point. |
| Python script | A `.py` script. |
| Python wheel | An installed package's entry point. |
| Run Job | Another Databricks job, waiting for its result. |

We retain notebook tasks today; packaging was covered earlier.

## 4. Scenario 2 — Split ingestion into parallel tasks

### Step 4 — Apply the orchestration change

**Before:** one `bronze_ingestion` task loops through all seven configured sources.

**Decision:** split by source type, not randomly by table. The six relational sources write to relational Bronze tables and `meta.load_control`. The JSON branch writes only the order-event Bronze table and its own streaming checkpoint. Both read configuration after source generation. Neither advances the relational watermarks. Silver waits for both tasks. No concurrent writes to the same target or streaming checkpoint are introduced by this split.

Copy and execute the entire block below in Git Bash from the repository root. This is an inline Git patch: `-` lines are removed, `+` lines are added, and surrounding unchanged lines locate the edits. `git apply --check` validates compatibility first; the actual edit runs only if that check succeeds. The patch text stays in a shell variable and does not create a patch file.

```bash
(
  # Keep the patch only in memory. Check every change before editing any file.
  set -e
  patch_text=$(cat <<'SESSION20_PATCH'
diff --git a/notebooks/ecomsphere/ingestion.py b/notebooks/ecomsphere/ingestion.py
index 977b89a..a36b732 100644
--- a/notebooks/ecomsphere/ingestion.py
+++ b/notebooks/ecomsphere/ingestion.py
@@ -54,11 +54,14 @@ def ingest_events(c):
     query.awaitTermination()
 
 
-def ingest(c):
+def ingest(c, source_type=None):
     # The control table selects datasets and dispatches them to the appropriate adapter.
     p = c.table('meta','pipeline_config')
     rows = c.sql(f'SELECT * FROM {p} WHERE is_active ORDER BY source_object').collect()
     for row in rows:
+        # Each parallel task owns one source type; the original unfiltered entry remains valid.
+        if source_type is not None and row.source_type != source_type:
+            continue
         if row.source_type=='DELTA':
             ingest_relational(c,row)
         elif row.source_type=='JSON' and row.source_object=='order_event_log':
diff --git a/notebooks/ecomsphere/operations.py b/notebooks/ecomsphere/operations.py
index 6d2a5b6..f7587f6 100644
--- a/notebooks/ecomsphere/operations.py
+++ b/notebooks/ecomsphere/operations.py
@@ -27,7 +27,12 @@ def metrics(c):
     return f[0],Decimal(f[2]),rejects
 
 
-def reconcile(c):
+def reconcile(c, demo_fail='NO'):
+    # An opt-in teaching failure stops this read-only task before any commit.
+    if demo_fail not in ('YES', 'NO'):
+        raise ValueError('demo_fail must be YES or NO')
+    if demo_fail == 'YES':
+        raise RuntimeError('SESSION20_DEMO_FAILURE: repair with demo_fail=NO')
     # Quarantined business rows are expected in batch 2; structural or reconciliation failures stop the job.
     n,revenue,rejects = metrics(c)
     print(f'PASS: trusted lines={n}; revenue={revenue}; current rejects={rejects}')
diff --git a/notebooks/task.py b/notebooks/task.py
index 395d96f..c652f1e 100644
--- a/notebooks/task.py
+++ b/notebooks/task.py
@@ -1,7 +1,7 @@
 # Databricks notebook source
 # Read parameters injected by Lakeflow Jobs. The bundle supplies the deployed module directory.
 import sys
-for name, default in [('stage',''),('catalog',''),('prefix',''),('batch','1'),('run_id',''),('module_path',''),('confirmation','')]:
+for name, default in [('stage',''),('catalog',''),('prefix',''),('batch','1'),('run_id',''),('module_path',''),('confirmation',''),('demo_fail','NO')]:
     dbutils.widgets.text(name,default)
 module_path = dbutils.widgets.get('module_path')
 # Use an absolute workspace path; do not rely on the notebook's serverless working directory.
@@ -22,7 +22,20 @@ from ecomsphere.operations import reconcile, finalize, record_failure, reset
 c = Context(spark,dbutils,dbutils.widgets.get('catalog'),dbutils.widgets.get('prefix'),dbutils.widgets.get('run_id'),int(dbutils.widgets.get('batch')))
 stage = dbutils.widgets.get('stage')
 # Dispatch the requested stage; let exceptions propagate so Jobs can mark failed tasks correctly.
-actions = {'setup':setup,'simulate':generate_sources,'ingest':ingest,'silver':process_silver,'gold':model_gold,'reconcile':reconcile,'finalize':finalize,'failure':record_failure}
+actions = {
+    'setup': setup,
+    'simulate': generate_sources,
+    'ingest': ingest,
+    # Route the two branches to disjoint ingestion adapters.
+    'ingest_relational': lambda c: ingest(c, 'DELTA'),
+    'ingest_files': lambda c: ingest(c, 'JSON'),
+    'silver': process_silver,
+    'gold': model_gold,
+    # The optional failure switch affects reconciliation only.
+    'reconcile': lambda c: reconcile(c, dbutils.widgets.get('demo_fail')),
+    'finalize': finalize,
+    'failure': record_failure,
+}
 if stage == 'reset':
     reset(c,dbutils.widgets.get('confirmation'))
 elif stage in actions:
diff --git a/resources/jobs.yml b/resources/jobs.yml
index c34f7a8..6c1fe16 100644
--- a/resources/jobs.yml
+++ b/resources/jobs.yml
@@ -1,4 +1,4 @@
-# A single master job with sequential serverless notebook tasks.
+# A master job with parallel ingestion and a downstream success gate.
 # No classic cluster configuration is required for serverless notebook tasks.
 resources:
   jobs:
@@ -10,6 +10,9 @@ resources:
       parameters:
         - name: batch
           default: "1"
+        # Default is safe: only an explicit YES triggers the teaching failure.
+        - name: demo_fail
+          default: "NO"
       tasks:
         - task_key: setup
           max_retries: 0
@@ -33,21 +36,36 @@ resources:
               prefix: ${var.prefix}
               run_id: "{{job.run_id}}"
               module_path: ${workspace.file_path}/notebooks
-        - task_key: bronze_ingestion
+        # Both tasks depend on the same completed source generation.
+        - task_key: ingest_relational
+          depends_on:
+            - task_key: generate_sources
+          max_retries: 0
+          notebook_task:
+            notebook_path: ../notebooks/task.py
+            base_parameters:
+              stage: ingest_relational
+              catalog: ${var.catalog}
+              prefix: ${var.prefix}
+              run_id: "{{job.run_id}}"
+              module_path: ${workspace.file_path}/notebooks
+        - task_key: ingest_files
           depends_on:
             - task_key: generate_sources
           max_retries: 0
           notebook_task:
             notebook_path: ../notebooks/task.py
             base_parameters:
-              stage: ingest
+              stage: ingest_files
               catalog: ${var.catalog}
               prefix: ${var.prefix}
               run_id: "{{job.run_id}}"
               module_path: ${workspace.file_path}/notebooks
         - task_key: quality_and_silver
           depends_on:
-            - task_key: bronze_ingestion
+            - task_key: ingest_relational
+            - task_key: ingest_files
+          run_if: ALL_SUCCESS
           max_retries: 0
           notebook_task:
             notebook_path: ../notebooks/task.py
@@ -72,7 +90,10 @@ resources:
         - task_key: reconciliation
           depends_on:
             - task_key: gold_modeling
-          max_retries: 0
+          # One configured retry; disable extra serverless optimization retries.
+          max_retries: 1
+          min_retry_interval_millis: 0
+          disable_auto_optimization: true
           notebook_task:
             notebook_path: ../notebooks/task.py
             base_parameters:
@@ -84,6 +105,7 @@ resources:
         - task_key: finalize
           depends_on:
             - task_key: reconciliation
+          run_if: ALL_SUCCESS
           max_retries: 0
           notebook_task:
             notebook_path: ../notebooks/task.py
@@ -97,7 +119,8 @@ resources:
           depends_on:
             - task_key: setup
             - task_key: generate_sources
-            - task_key: bronze_ingestion
+            - task_key: ingest_relational
+            - task_key: ingest_files
             - task_key: quality_and_silver
             - task_key: gold_modeling
             - task_key: reconciliation
diff --git a/tests/test_orchestration.py b/tests/test_orchestration.py
new file mode 100644
index 0000000..19e3774
--- /dev/null
+++ b/tests/test_orchestration.py
@@ -0,0 +1,38 @@
+"""Protect source routing and the optional read-only failure switch."""
+import sys
+import unittest
+from pathlib import Path
+from types import SimpleNamespace
+from unittest.mock import Mock, patch
+
+sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'notebooks'))
+from ecomsphere.ingestion import ingest
+from ecomsphere.operations import reconcile
+
+
+class OrchestrationTests(unittest.TestCase):
+    def test_parallel_routes_are_disjoint(self):
+        # Reuse one metadata set; each branch must call only its own adapter.
+        c = Mock()
+        c.sql.return_value.collect.return_value = [
+            SimpleNamespace(source_type='DELTA', source_object='customer'),
+            SimpleNamespace(source_type='JSON', source_object='order_event_log'),
+        ]
+        with patch('ecomsphere.ingestion.ingest_relational') as relational, patch('ecomsphere.ingestion.ingest_events') as files:
+            ingest(c, 'DELTA')
+            relational.assert_called_once()
+            files.assert_not_called()
+            relational.reset_mock()
+            ingest(c, 'JSON')
+            relational.assert_not_called()
+            files.assert_called_once_with(c)
+
+    def test_failure_switch_does_not_run_metrics(self):
+        # A configured failure must stop before reconciliation reads any tables.
+        c = Mock()
+        with patch('ecomsphere.operations.metrics', return_value=(3, 330, 2)) as metrics:
+            with self.assertRaisesRegex(RuntimeError, 'SESSION20_DEMO_FAILURE'):
+                reconcile(c, 'YES')
+            metrics.assert_not_called()
+            reconcile(c, 'NO')
+            metrics.assert_called_once_with(c)
SESSION20_PATCH
)
  printf '%s\n' "$patch_text" | git apply --check -
  printf '%s\n' "$patch_text" | git apply -
  echo "Core orchestration update applied successfully"
  git status --short
  git diff --stat
)
```

**Expected:** changes to `resources/jobs.yml`, `notebooks/task.py`, `notebooks/ecomsphere/ingestion.py`, `notebooks/ecomsphere/operations.py`, plus a new `tests/test_orchestration.py`. Untracked files do not appear in `git diff --stat` until staged. Continue only if the block prints `Core orchestration update applied successfully`. If the check fails, stop and inspect the difference against your local code; do not force or partially apply the update. Do not run the block twice.

### Step 5 — Understand the three key changes

Open `resources/jobs.yml`. These are excerpts of the already-applied change, not additional code to paste.

```yaml
# Both ingestion tasks depend on completed source generation.
- task_key: ingest_relational
  depends_on:
    - task_key: generate_sources
  # Existing notebook configuration dispatches stage: ingest_relational
- task_key: ingest_files
  depends_on:
    - task_key: generate_sources
  # Existing notebook configuration dispatches stage: ingest_files
- task_key: quality_and_silver
  depends_on:
    - task_key: ingest_relational
    - task_key: ingest_files
  run_if: ALL_SUCCESS
  # Existing notebook configuration dispatches stage: silver
```

`task_key` is the unique identifier inside the job. `depends_on` lists upstream task keys; YAML list order alone does not determine execution order. `ALL_SUCCESS` is the default condition; making it explicit shows the join between the two branches.

Open `notebooks/task.py`: the two new stages call the same `ingest()` function with different arguments.

```python
# Route each branch to its own source type.
'ingest_relational': lambda c: ingest(c, 'DELTA'),
'ingest_files': lambda c: ingest(c, 'JSON'),
```

A `lambda` here is a small callable which delays the function call until the corresponding stage is selected. In `ingestion.py`, the new filter skips metadata rows belonging to the other branch:

```python
# Each parallel task owns one source type.
if source_type is not None and row.source_type != source_type:
    continue
```

The real CDC and Auto Loader logic is unchanged. A new test verifies that the two stages dispatch to different adapters. Another test protects the failure switch introduced in Scenario 3.

```bash
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** ten passing tests. The two new tests exercise routing and failure-switch behavior without Spark; they do not prove parallel scheduling or actual Delta execution.

### Step 6 — Deploy and run Batch 1

```bash
databricks bundle validate -t dev --var="$BUNDLE_VARS"
# Run deployment only if validation succeeds without relevant warnings.
databricks bundle deploy -t dev --var="$BUNDLE_VARS"
```

**Expected:** successful validation and deployment of the same pipeline and reset resources using the direct engine. If a validation warning concerns an unknown orchestration setting, resolve it before running. Do not recreate the bundle or migrate deployment state again when it already uses `direct`.

Deployment uploads the current local files, including uncommitted edits. It does not run the pipeline. This is a manual Dev lab deployment, not CD.

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params "batch=1,demo_fail=NO" ecomsphere_pipeline
```

The setup task creates the new schemas, tables and volumes automatically. Open the run URL printed by the CLI (or **Jobs & Pipelines → pipeline → Runs → latest run**). Inspect the task graph and Timeline.

```mermaid
flowchart LR
    A[setup] --> B[generate_sources]
    B --> C[ingest_relational]
    B --> D[ingest_files]
    C --> E[quality_and_silver]
    D --> E
    E --> F[gold_modeling] --> G[reconciliation] --> H[finalize]
```

**Expected:** both ingestion branches succeed; Silver starts after both succeed. The normal job tasks are green; `record_failure` is Excluded. Compare the task start/end times in Timeline to check whether ingestion actually overlapped. If the scheduler queues one task, the dependency structure is still correct.

In the same SQL notebook, run these read-only checks (in separate SQL cells or statements):

```sql
SELECT COUNT(*) AS trusted_lines, SUM(net_line_amount) AS revenue
FROM cl_ex_20.ecomsphere17_s20_gold.fact_sales_order_item;
```

| trusted_lines | revenue |
|---:|---:|
| 2 | 220.00 |

```sql
SELECT last_committed_batch, pending_batch, last_watermark_ts_utc,
       COUNT(*) AS datasets
FROM cl_ex_20.ecomsphere17_s20_meta.cdc_watermark
GROUP BY ALL;
```

| last_committed_batch | pending_batch | last_watermark_ts_utc (UTC) | datasets |
|---:|---|---|---:|
| 1 | NULL | 2026-08-20 10:00:00 | 6 |

Set the notebook/warehouse display timezone to UTC if it differs. All six relational datasets share the successful batch boundary; JSON progress is separately stored in its streaming checkpoint.

## 5. Scenario 3 — Success conditions, failure handling and retries

### Step 7 — Understand the failure path

**Run if** is a condition on the outcome of a task's dependencies, not a test of a business data value.

| YAML condition | When it runs | EcomSphere use |
|---|---|---|
| `ALL_SUCCESS` | All dependencies succeed | Silver waits for both ingestion branches; finalize waits for reconciliation. |
| `AT_LEAST_ONE_FAILED` | At least one dependency fails | `record_failure` records a failed pipeline. |
| `ALL_DONE` | Dependencies finish regardless of success/failure | Possible unconditional cleanup or notification task; not used to commit watermarks. |
| `AT_LEAST_ONE_SUCCESS` | At least one dependency succeeds | Optional independent branches; unsafe for our Silver task. |
| `NONE_FAILED` | None failed and at least one ran | Workflows with intentionally excluded branches; not required today. |
| `ALL_FAILED` | All dependencies fail | A specialized failure condition; not appropriate for the main failure handler. |

In **Tasks**, select `quality_and_silver`, then `record_failure` and `reconciliation` to inspect dependencies, Run if and Retries. The YAML remains the source of truth; do not change these settings in the UI for this exercise.

Our failure demonstration uses a read-only task. The core update added one job parameter and a small guard in `operations.py`:

```python
def reconcile(c, demo_fail='NO'):
    # An opt-in teaching failure stops this read-only task before any commit.
    if demo_fail not in ('YES', 'NO'):
        raise ValueError('demo_fail must be YES or NO')
    if demo_fail == 'YES':
        raise RuntimeError('SESSION20_DEMO_FAILURE: repair with demo_fail=NO')
    # Existing reconciliation follows here.
```

`demo_fail` defaults to `NO`. It is not a business DQ rule; it is a deliberate lab switch that allows us to observe orchestration behavior without corrupting data or bypassing real checks.

The `reconciliation` task has these settings:

```yaml
max_retries: 1
min_retry_interval_millis: 0
disable_auto_optimization: true
```

One retry means the first attempt plus up to one configured retry. Zero interval means no configured minimum delay. Serverless auto-optimization may otherwise perform additional retries; it is disabled for this specific teaching task to make the policy clear. A timeout, cancellation or infrastructure issue can behave differently from this deliberate Python exception.

### Step 8 — Run Batch 2 with the intentional failure

**Before:** Batch 1 succeeded; watermark is 10:00 and trusted sales are ₹220. Batch 2 introduces an updated customer, new orders and one invalid order (and its dependent line).

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params "batch=2,demo_fail=YES" ecomsphere_pipeline
```

**Expected:** CLI reports job failure (nonzero exit status). This is intentional only if the failure is in `reconciliation` with the exact `SESSION20_DEMO_FAILURE` message. Inspect the job run; if another task failed, investigate that error first.

| Task | Expected state |
|---|---|
| setup, generate_sources, both ingestion tasks | Succeeded |
| quality_and_silver, gold_modeling | Succeeded |
| reconciliation | Failed after initial attempt and configured retry |
| finalize | Upstream failed / did not run |
| record_failure | Succeeded |
| Overall job | Failed |

Open `reconciliation` in the run graph and inspect its output and task-run history (attempts/retries). Both attempts use `demo_fail=YES`; repeating the same deterministic error does not fix it. Record the **parent job run ID** (not an individual task run ID).

### Step 9 — Prove that failure did not commit the batch

Wait until the job and failure handler finish. Run these queries in the SQL notebook:

```sql
SELECT last_committed_batch, pending_batch, last_watermark_ts_utc,
       COUNT(*) AS datasets
FROM cl_ex_20.ecomsphere17_s20_meta.cdc_watermark
GROUP BY ALL;
```

| last_committed_batch | pending_batch | last_watermark_ts_utc (UTC) | datasets |
|---:|---:|---|---:|
| 1 | 2 | 2026-08-20 10:00:00 | 6 |

```sql
SELECT batch, pipeline_run_id, status, trusted_lines, revenue, rejects, error_message
FROM cl_ex_20.ecomsphere17_s20_governance.pipeline_run_audit
ORDER BY start_time;
```

| batch | pipeline_run_id | status | trusted_lines | revenue | rejects |
|---:|---|---|---:|---:|---:|
| 1 | Batch 1 run ID | SUCCESS | 2 | 220.00 | 0 |
| 2 | Batch 2 run ID | FAILED | NULL | NULL | NULL |

The failed audit row has an error message directing you to the task output. Metrics are NULL because finalization never ran.

```sql
SELECT COUNT(*) AS trusted_lines, SUM(net_line_amount) AS revenue
FROM cl_ex_20.ecomsphere17_s20_gold.fact_sales_order_item;
SELECT COUNT(*) AS current_rejects
FROM cl_ex_20.ecomsphere17_s20_quarantine.current_rejects;
```

**Expected:** 3 sales rows, ₹330 and 2 current rejects. Gold was written before the intentional error. This is **not** an atomic transaction across all tables: failed job does not mean every previous write was rolled back. Only the committed CDC boundary remained at Batch 1. A production system may need a separate publishing gate to hide uncommitted output from consumers.


Capture the Bronze counts before repair:

```sql
SELECT 'customers' AS dataset, COUNT(*) AS row_count
FROM cl_ex_20.ecomsphere17_s20_bronze.bronze_customer
UNION ALL
SELECT 'orders', COUNT(*) FROM cl_ex_20.ecomsphere17_s20_bronze.bronze_orders
UNION ALL
SELECT 'order_items', COUNT(*) FROM cl_ex_20.ecomsphere17_s20_bronze.bronze_order_item
UNION ALL
SELECT 'events', COUNT(*) FROM cl_ex_20.ecomsphere17_s20_bronze.bronze_order_event_log;
```

**Expected:** customers 4, orders 6, order items 6, events 2. Save these four counts for the after-state comparison.

## 6. Scenario 4 — Repair only what failed

### Step 10 — Correct the runtime input and repair

Retry and repair are not equivalent:

| Retry | Repair |
|---|---|
| Automatic, controlled by a task policy | Operator-initiated after an unsuccessful job |
| Re-executes the failed task | Re-executes unsuccessful tasks and dependent tasks as needed |
| Normally uses the same runtime inputs | Can override inputs or use corrected current settings |

Do not start Batch 3, redeploy or reset while Batch 2 is pending. Do not click Run now for this demonstration; that creates a new run ID and may repeat ingestion.

1. Open **Jobs & Pipelines → pipeline → Runs → failed Batch 2 run**.
2. Click **Repair run**. In **Repair job run**, inspect the tasks proposed for rerun.
3. Override the job parameter `demo_fail` to `NO`. Retain `batch=2`; do not change catalog, prefix or any other runtime setting.
4. Confirm **Repair run**. Wait for the repair to finish.

The expected rerun path includes `reconciliation` and `finalize`; successful setup, ingestion, Silver and Gold tasks are reused. A failure handler that is considered in the repair dependency graph should be excluded when its condition is no longer met. The repaired job should succeed. Inspect the actual rerun list rather than assuming every task is rerun. If the UI cannot override parameters, use the Jobs API/CLI fallback below for the first repair only.

Optional Git Bash fallback (instead of the UI, not in addition to it):

```bash
read -r -p "Enter the failed Batch 2 parent job run ID: " RUN_ID
databricks jobs repair-run "$RUN_ID" --json \
  '{"rerun_tasks":["reconciliation"],"rerun_dependent_tasks":true,"job_parameters":{"batch":"2","demo_fail":"NO"}}'
```

Use the original parent run ID and only after it has terminated. If a repair was already submitted, inspect its result; subsequent repairs require the latest repair ID. If your CLI does not accept the JSON options, use the UI or supported current CLI rather than starting a different batch.

### Step 11 — Verify the repaired run

```sql
SELECT last_committed_batch, pending_batch, last_watermark_ts_utc,
       COUNT(*) AS datasets
FROM cl_ex_20.ecomsphere17_s20_meta.cdc_watermark
GROUP BY ALL;

SELECT batch, pipeline_run_id, status, trusted_lines, revenue, rejects
FROM cl_ex_20.ecomsphere17_s20_governance.pipeline_run_audit
ORDER BY start_time;
```

| Metric | Before repair | After repair |
|---|---|---|
| Committed batch | 1 | 2 |
| Pending batch | 2 | NULL |
| Watermark (UTC) | 10:00 | 11:10 on 2026-08-20 |
| Batch 2 audit status | FAILED | SUCCESS |
| Batch 2 audit rows | One, same parent run ID | One, same parent run ID |
| Gold sales count/revenue | 3 / ₹330 | 3 / ₹330 |
| Current rejects | 2 | 2 |

The previous failed attempt remains in the Databricks run history, even though the application's per-run audit row is updated to SUCCESS. The quarantine records are legitimate rejected business data, not failed orchestration tasks. Finalization rechecks metrics before advancing the watermarks. Repair does not undo existing writes, nor does the scheduler itself make a task idempotent.

Run the Bronze count query from Step 9 again. **Expected:** customers 4, orders 6, order items 6, events 2 — unchanged from the pre-repair snapshot. This proves no repeat ingestion in this repair, not a general exactly-once guarantee.

## 7. Scenario 5 — One job vs connected jobs (optional practical extension)

A large DAG can be divided into separate jobs when a group of tasks must be reused, owned or operated independently. A **Run Job task** invokes a child job and waits for its outcome. Unlike a Python function call, a child job has its own job and run ID.

| One multi-task job | Multiple connected jobs |
|---|---|
| One execution graph and run context | Separate run history and reusable job boundaries |
| Straightforward repair and shared parameters | Parent must pass the required parameters explicitly |
| Good for our tightly connected ingestion and modeling | Useful for read-only validation reused across workflows |

Keep ingestion, modeling and finalization in the parent. Move only read-only reconciliation into a child job. The parent still controls the same watermark/audit transaction boundary. Do not split a writer that depends on the parent's run ID into a child without designing how IDs and state are shared.

### Step 12 — Add the child job (after successful Batch 2 repair)

This extension is optional if Free Edition quota or classroom execution time is limited. It requires the Run Job task to be available. If the core exercise has not finished successfully, defer it. No new Python code is needed.

Copy the entire inline update block below. It checks that the core orchestration change is present before replacing the reconciliation task and adding the child job. No separate file is needed.

```bash
(
  # Keep the patch only in memory. Check every change before editing any file.
  set -e
  patch_text=$(cat <<'SESSION20_PATCH'
diff --git a/resources/jobs.yml b/resources/jobs.yml
index 6c1fe16..829c4eb 100644
--- a/resources/jobs.yml
+++ b/resources/jobs.yml
@@ -87,21 +87,17 @@ resources:
               prefix: ${var.prefix}
               run_id: "{{job.run_id}}"
               module_path: ${workspace.file_path}/notebooks
+        # Invoke a separate reusable job; the parent waits for its result.
         - task_key: reconciliation
           depends_on:
             - task_key: gold_modeling
-          # One configured retry; disable extra serverless optimization retries.
-          max_retries: 1
-          min_retry_interval_millis: 0
-          disable_auto_optimization: true
-          notebook_task:
-            notebook_path: ../notebooks/task.py
-            base_parameters:
-              stage: reconcile
-              catalog: ${var.catalog}
-              prefix: ${var.prefix}
-              run_id: "{{job.run_id}}"
-              module_path: ${workspace.file_path}/notebooks
+          run_if: ALL_SUCCESS
+          max_retries: 0
+          run_job_task:
+            job_id: ${resources.jobs.ecomsphere_reconciliation.id}
+            job_parameters:
+              batch: "{{job.parameters.batch}}"
+              demo_fail: "{{job.parameters.demo_fail}}"
         - task_key: finalize
           depends_on:
             - task_key: reconciliation
@@ -153,3 +149,25 @@ resources:
               prefix: ${var.prefix}
               run_id: "{{job.run_id}}"
               module_path: ${workspace.file_path}/notebooks
+    # Read-only validation job. The parent alone advances watermarks and audit state.
+    ecomsphere_reconciliation:
+      name: ecomsphere-session17-reconciliation
+      max_concurrent_runs: 1
+      parameters:
+        - name: batch
+          default: "1"
+        - name: demo_fail
+          default: "NO"
+      tasks:
+        - task_key: validate_sales
+          max_retries: 1
+          min_retry_interval_millis: 0
+          disable_auto_optimization: true
+          notebook_task:
+            notebook_path: ../notebooks/task.py
+            base_parameters:
+              stage: reconcile
+              catalog: ${var.catalog}
+              prefix: ${var.prefix}
+              run_id: "{{job.run_id}}"
+              module_path: ${workspace.file_path}/notebooks
SESSION20_PATCH
)
  printf '%s\n' "$patch_text" | git apply --check -
  printf '%s\n' "$patch_text" | git apply -
  echo "Optional child-job update applied successfully"
  git diff -- resources/jobs.yml
)
```

**Expected:** `Optional child-job update applied successfully`. If the check fails, stop; do not deploy incomplete changes.

The inline update replaces the parent's reconciliation notebook task with:

```yaml
- task_key: reconciliation
  depends_on:
    - task_key: gold_modeling
  run_if: ALL_SUCCESS
  max_retries: 0
  run_job_task:
    job_id: ${resources.jobs.ecomsphere_reconciliation.id}
    job_parameters:
      batch: "{{job.parameters.batch}}"
      demo_fail: "{{job.parameters.demo_fail}}"
```

The new resource `ecomsphere_reconciliation` contains `validate_sales`, which calls the same `reconcile()` function. The resource reference resolves the child job ID during deployment; dynamic parameter references pass the values at run time. We will study dynamic references in more detail in the next session. The child's run ID is distinct, but it performs no audit or watermark writes.

```bash
databricks bundle validate -t dev --var="$BUNDLE_VARS"
# Run deployment only if validation succeeds without relevant warnings.
databricks bundle deploy -t dev --var="$BUNDLE_VARS"
```

**Expected:** three job resources (pipeline, reset, reconciliation). Inspect **Jobs & Pipelines → pipeline → Tasks → reconciliation**; task type is Run Job, target is the new reconciliation job. Do not run the child concurrently against changing data.

Run Batch 3 (also valid without the optional child-job update, after Batch 2 has succeeded):

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params "batch=3,demo_fail=NO" ecomsphere_pipeline
```

**Expected:** the parent waits for child reconciliation when the extension is enabled, then finalizes successfully. Click the Run Job task's child-run link to inspect `validate_sales`. Its log shows `PASS: trusted lines=4; revenue=440...; current rejects=0`. The parent audit records the parent run ID, not the child ID.

```sql
SELECT COUNT(*) AS trusted_lines, SUM(net_line_amount) AS revenue
FROM cl_ex_20.ecomsphere17_s20_gold.fact_sales_order_item;
SELECT COUNT(*) AS current_rejects
FROM cl_ex_20.ecomsphere17_s20_quarantine.current_rejects;
SELECT last_committed_batch, pending_batch, last_watermark_ts_utc, COUNT(*) AS datasets
FROM cl_ex_20.ecomsphere17_s20_meta.cdc_watermark GROUP BY ALL;
```

**Expected:** 4 sales rows, ₹440, 0 current rejects; 6 watermarks committed to Batch 3 at 2026-08-20 12:00:00 UTC. The corrected source record is recovered; historical rejects remain available.

## 8. Save the tested changes and restart safely

### Step 13 — Retain the repository checkpoint

Only after your selected scenarios succeed, commit the orchestration changes. The Session 19 CI workflow will run on the PR; no CI rewrite or automated deployment is needed.

```bash
python -X utf8 -m unittest discover -s tests -v
git add resources/jobs.yml notebooks/task.py \
  notebooks/ecomsphere/ingestion.py notebooks/ecomsphere/operations.py \
  tests/test_orchestration.py
git diff --cached --stat
git commit -m "Add parallel EcomSphere orchestration and repair handling"
git push -u origin session20-orchestration
gh pr create --base main --head session20-orchestration \
  --title "Improve EcomSphere job orchestration" \
  --body "Split ingestion, protect dependencies and demonstrate controlled repair."
```

Review the PR and merge only after CI succeeds and your workspace demonstration has passed. Pull the approved main afterward (`git switch main` then `git pull --ff-only origin main`). Keep the existing direct engine and bundle identity. The CI suite should pass ten tests; it is not a replacement for the live job verification.

The deployed Dev job now points to the Session 20 namespace. Keep this namespace for later exercises, or deliberately redeploy approved main with your original prefix only after all runs have finished. Merely switching branches or changing Git history does not change a deployed job.

### Optional — reset only this lesson's data

Use the existing reset job only if you want to repeat the full lab from Batch 1. **This deletes the Session 20 lab's data, audit history and streaming checkpoints.** Save screenshots/exports of evidence first. Do not run it while a pipeline, child or reset job is active or queued. The namespace must have been initialized and owned by this lab.

```bash
# Explicitly target the Session 20 practice namespace, not Session 18 data.
export CATALOG=cl_ex_20
export PREFIX=ecomsphere17_s20
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
# Verify the deployed reset task catalog/prefix in Jobs & Pipelines first.
# If it points elsewhere, redeploy with these variables before running reset.
# Passing --var to bundle run alone does not update the deployed job parameters.
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params "confirmation=RESET_${PREFIX}" ecomsphere_reset
```

Check the reset task log for `Reset complete`. In Catalog, verify only the lesson-owned tables and volumes are removed (schemas and ownership marker remain). Resume with Batch 1 from Step 6 using the same namespace. The application will recreate the resources. Never delete only a streaming checkpoint or only a CDC watermark to restart a batch.

| Situation | Safe action |
|---|---|
| Inline update fails or tests fail | Inspect local code; do not deploy partial changes. |
| Deployment warns about a field or rejects it | Verify CLI version and task settings; resolve before executing. |
| Tasks do not overlap | Inspect Timeline, quotas and dependencies. No need to change concurrency to force overlap. |
| Failure is not the deliberate exception | Inspect failed task; fix it before repair. Do not advance the batch. |
| Repair failed again | Keep the pending batch and inspect attempt details. Use Repair run with correct parameters, not a later batch. |
| Rehearsal completed and want to repeat | Use the isolated reset above, or start a new unused namespace. Retain Git history. |

## 9. Active recall

1. Why must `quality_and_silver` depend on both ingestion branches with `ALL_SUCCESS`? Which writes make the branches safe to run in parallel?
2. After Batch 2 fails at reconciliation, why can Gold contain three rows even though the committed watermark is still at Batch 1?
3. When would you choose a retry, a repair run or a separate child job? What must you verify before re-executing a writer?

**Completion evidence:** parallel-ingestion DAG, successful Batch 1, failed Batch 2 with retry evidence, repaired Batch 2 with the same run ID and advanced watermark, and a green CI check on the orchestration PR. The child-job Batch 3 run is optional.

### References

- [Create Unity Catalog catalogs](https://docs.databricks.com/aws/en/catalogs/create-catalog)

- [Task dependencies and Run if conditions](https://docs.databricks.com/aws/en/jobs/run-if)
- [Task types, retry and timeout settings](https://docs.databricks.com/aws/en/jobs/configure-task)
- [Bundle task configuration](https://docs.databricks.com/aws/en/dev-tools/bundles/job-task-types)
- [Serverless auto-optimization and Timeline](https://docs.databricks.com/aws/en/jobs/run-serverless-jobs)
- [Troubleshoot and repair job failures](https://docs.databricks.com/aws/en/jobs/repair-job-failures)
- [Run Job task](https://docs.databricks.com/aws/en/jobs/tasks/run-job)
- [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
