# Session 21 — EcomSphere: Job Parameters, Task Values and Dynamic Execution

## 1. What we will learn

**Engineering objective:** let runtime data decide which work Databricks performs, while preserving the pipeline's reconciliation and CDC commit boundary.

- **Bundle variable:** deployment-time configuration, e.g. which catalog the job uses.
- **Job parameter:** input shared across a job run, e.g. batch number.
- **Task parameter:** input for one task, e.g. the dataset it checks.
- **Dynamic value reference:** a placeholder Databricks resolves at runtime, e.g. `{{job.run_id}}`.
- **Task value:** a small JSON-compatible result published by a task, e.g. the current reject count.
- **If/Else:** choose a branch using a business condition. Unlike Run If, which checks task execution status, it compares actual values.
- **For Each:** run the same nested task for each item in an input array. Databricks manages iterations and concurrency.

Task values carry small pieces of control information, not entire business datasets. Their JSON representation must fit within 48 KiB per value. Delta tables remain the persistent source of business data and audit history.

**Outcome:** Batch 2 runs a quarantine report; Batches 1 and 3 skip it. The same validation notebook executes for three metadata-selected datasets on each valid batch.

---

## 2. Start here — stable application and isolated data

### Step 1 — Verify the repository

**Git Bash:** existing repository, authenticated GitHub CLI, Python, Databricks CLI (profile `FREE`), serverless Jobs and catalog creation privileges. Stop active/queued EcomSphere parent, child and reset runs before deploying. No new repository or packaging is needed.

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
git fetch origin --prune
gh pr list --state open
git log -1 --oneline
```

Continue only when the working tree is clean and the delivered Session 20 orchestration changes have been committed, pushed and merged into `main`. If they are still on a feature branch, finish its PR and check CI before continuing. Do not reset to Session 19 or discard local changes.

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
grep -E 'task_key: (ingest_relational|ingest_files|reconciliation|finalize)' resources/jobs.yml
```

**Expected:** synchronized `main`, ten passing tests, `ingest_relational` and `ingest_files` present. Reconciliation may be a notebook or a Run Job task; both are supported. If there are eight tests or a single `bronze_ingestion` task, stop: this is not the required Session 20 baseline.

```bash
git branch backup/session21-baseline-$(date +%Y%m%d-%H%M%S) HEAD
git switch -c session21-dynamic-execution
```

**Expected:** new feature branch. If it already exists, inspect and resume it rather than recreating it.

### Step 2 — Prepare a fresh namespace

**Workspace → SQL notebook** (serverless compute). Execute as a user who can create catalogs, schemas, tables and volumes. Use only a fresh dedicated catalog/prefix for this exercise.

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_21;
SHOW SCHEMAS IN cl_ex_21;
```

**Expected:** no `ecomsphere17_s21_*` schemas. If this prefix has already been used, choose an unused prefix and substitute it consistently in the commands and SQL queries below. Do not delete old data just to start the exercise.

**Git Bash:** keep the same bundle identity (`ecomsphere-session17`), target (`dev`) and direct engine. The following values identify where the deployed application will write.

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_21
export PREFIX=ecomsphere17_s21
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
databricks --version
databricks current-user me
```

**Expected:** intended Free Edition workspace and correct user. The catalog name must be an existing simple SQL identifier. Free Edition allows at most five concurrent job tasks per account and has compute quotas; the loop uses concurrency two. Actual overlap is not guaranteed. Keep other jobs idle.

---

## 3. Scenario 1 — Understand the runtime configuration

| Input | Example | Resolved when? | Consumer |
|---|---|---|---|
| Bundle variable | `${var.catalog}` | Bundle deployment | Notebook parameter `catalog` |
| Job parameter | `batch=2` | Job run | All notebook tasks |
| Task parameter | `stage: silver` | Task configuration | Existing dispatcher |
| Dynamic reference | `{{job.run_id}}` | Job run | Pipeline audit ID |
| Task value reference | `{{tasks.quality_and_silver.values.reject_count}}` | After Silver runs | If/Else and report |
| Iteration reference | `{{input}}` | Each loop iteration | Dataset validator |

Job parameters are pushed down automatically to notebook tasks. If a job parameter and a notebook task parameter share the same name, the job parameter takes precedence. Avoid reusing the names `stage`, `dataset`, or `reject_count` as job parameters in this application.

The notebook receives strings via `dbutils.widgets.get`. The dynamic references belong in YAML or job UI configuration, not directly in Python expressions. `dbutils.jobs.taskValues.set` publishes a typed value from a Python notebook during a job run.

**Before:** both ingestion tasks finish, Silver processes trusted data, Gold builds serving tables, reconciliation validates them, and finalization commits the watermark. Current rejects already exist in a Delta table; the job does not yet use their count to control reporting.

---

## 4. Add the runtime changes (small copy-paste blocks)

### Step 3 — Update the application and job configuration

The following blocks add three files and modify two existing files. It does not rewrite the ingestion, Silver or Gold transformation modules, the CI workflow, or the child job. The existing-file updates check the expected structure before writing. No separate patch or ZIP is needed.

| File | Purpose |
|---|---|
| `notebooks/ecomsphere/runtime.py` | Parameter checks, metadata selection, read-only validation, task values, reject summary |
| `notebooks/runtime_task.py` | Notebook entry point for new runtime tasks |
| `notebooks/task.py` | Validate batch input and publish reject count after Silver |
| `resources/jobs.yml` | Wire For Each and If/Else into the existing job |
| `tests/test_runtime.py` | Four automated regression checks |

**Git Bash — repository root, branch `session21-dynamic-execution`:**

#### Step 3A — Confirm the starting branch and clean state

```bash
git status -sb
git branch --show-current
git log -1 --oneline
```

**Expected:** `session21-dynamic-execution`, commit `6280212` (or an approved equivalent Session 20 checkpoint), clean working tree. If still on clean `main`, run `git switch -c session21-dynamic-execution` (or `git switch session21-dynamic-execution` if the branch already exists). Do not continue if unexpected local changes exist. Copy each fenced block separately using its copy control; do not copy the Markdown backticks or terminal prompt. Run each block once, in order. If a block fails, stop and inspect the error before proceeding.

#### Step 3B — Create the runtime functions

```bash
if test -e notebooks/ecomsphere/runtime.py; then
  echo "File already exists; inspect it before continuing"
else
cat > notebooks/ecomsphere/runtime.py <<'PY'
"""Small runtime values and read-only orchestration checks."""
from .contracts import SOURCES

# Select three representative datasets, not all seven ingestion inputs.
SAMPLE = ('customer', 'order_event_log', 'orders')
ALLOWED = set(SOURCES) | {'order_event_log'}


def parse_batch(raw):
    if raw not in ('1', '2', '3'):
        raise ValueError('Batch must be 1, 2 or 3')
    return int(raw)


def select_datasets(c):
    config = c.table('meta', 'pipeline_config')
    active = [r[0] for r in c.sql(
        f'SELECT source_object FROM {config} WHERE is_active ORDER BY source_object'
    ).collect()]
    # The integrated lab needs all seven datasets; do not change ingestion scope.
    if len(active) != len(ALLOWED) or set(active) != ALLOWED:
        raise ValueError('Unexpected active dataset configuration')
    selected = [name for name in active if name in SAMPLE]
    c.dbutils.jobs.taskValues.set(key='datasets', value=selected)
    print(f'Selected datasets: {selected}')
    return selected


def validate_dataset(c, dataset):
    # Allowlist identifiers before interpolating them into a query.
    if dataset not in SAMPLE:
        raise ValueError(f'Unsupported validation dataset: {dataset}')
    table = c.table('bronze', 'bronze_' + dataset)
    count = int(c.scalar(f'SELECT count(*) FROM {table}'))
    # These particular lab fixtures must have Bronze rows in every batch.
    if count <= 0:
        raise RuntimeError(f'Empty Bronze fixture: {dataset}')
    print(f'{dataset}: Bronze rows={count}')
    return count


def publish_reject_count(c):
    table = c.table('quarantine', 'current_rejects')
    count = int(c.scalar(f'SELECT count(*) FROM {table}'))
    c.dbutils.jobs.taskValues.set(key='reject_count', value=count)
    print(f'reject_count={count}')
    return count


def report_rejects(c, expected):
    # Summaries only: no raw payloads or customer information in job logs.
    table = c.table('quarantine', 'current_rejects')
    rows = c.sql(f"""SELECT source_object, failed_rules, count(*) AS rejected
      FROM {table} GROUP BY source_object, failed_rules
      ORDER BY source_object, failed_rules""").collect()
    if expected <= 0 or sum(int(r[2]) for r in rows) != expected:
        raise RuntimeError('Quarantine summary does not match task value')
    for source, rule, count in rows:
        print(f'{source} | {rule} | {count}')
    return rows
PY
fi
```

**Expected:** `notebooks/ecomsphere/runtime.py` is available. If the file already exists, inspect it rather than overwriting it.

#### Step 3C — Create the runtime notebook

```bash
if test -e notebooks/runtime_task.py; then
  echo "File already exists; inspect it before continuing"
else
cat > notebooks/runtime_task.py <<'PY'
# Databricks notebook source
# Runtime tasks use the same deployed modules and job parameter as the pipeline.
import sys
for name, default in [('stage',''), ('catalog',''), ('prefix',''),
                      ('batch','1'), ('run_id',''), ('module_path',''),
                      ('dataset',''), ('reject_count','')]:
    dbutils.widgets.text(name, default)
module_path = dbutils.widgets.get('module_path')
if not module_path.startswith('/Workspace/'):
    module_path = '/Workspace' + module_path
sys.path.insert(0, module_path)

from ecomsphere.context import Context
from ecomsphere.runtime import parse_batch, select_datasets, validate_dataset, report_rejects

c = Context(spark, dbutils, dbutils.widgets.get('catalog'),
            dbutils.widgets.get('prefix'), dbutils.widgets.get('run_id'),
            parse_batch(dbutils.widgets.get('batch')))
stage = dbutils.widgets.get('stage')
if stage == 'select':
    select_datasets(c)
elif stage == 'validate':
    validate_dataset(c, dbutils.widgets.get('dataset'))
elif stage == 'report':
    report_rejects(c, int(dbutils.widgets.get('reject_count')))
else:
    raise ValueError(f'Unknown runtime stage: {stage}')
PY
fi
```

**Expected:** `notebooks/runtime_task.py` is available. If the file already exists, inspect it rather than overwriting it.

#### Step 3D — Create the runtime tests

```bash
if test -e tests/test_runtime.py; then
  echo "File already exists; inspect it before continuing"
else
cat > tests/test_runtime.py <<'PY'
"""Test runtime routing and task-value contracts without Spark."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'notebooks'))
from ecomsphere.runtime import (ALLOWED, parse_batch, select_datasets,
                                validate_dataset, publish_reject_count, report_rejects)


class RuntimeTests(unittest.TestCase):
    def test_batch_input(self):
        self.assertEqual([parse_batch(x) for x in ('1','2','3')], [1,2,3])
        for invalid in ('4', 'abc', '', '01'):
            with self.assertRaises(ValueError):
                parse_batch(invalid)

    def test_metadata_array(self):
        c = Mock()
        c.sql.return_value.collect.return_value = [(x,) for x in sorted(ALLOWED)]
        expected = ['customer', 'order_event_log', 'orders']
        self.assertEqual(select_datasets(c), expected)
        c.dbutils.jobs.taskValues.set.assert_called_once_with(key='datasets', value=expected)
        c.sql.return_value.collect.return_value = [('customer',)]
        with self.assertRaises(ValueError):
            select_datasets(c)

    def test_read_only_validation(self):
        c = Mock()
        c.scalar.return_value = 2
        self.assertEqual(validate_dataset(c, 'customer'), 2)
        c.table.assert_called_once_with('bronze', 'bronze_customer')
        c.scalar.reset_mock()
        with self.assertRaises(ValueError):
            validate_dataset(c, 'unknown')
        c.scalar.assert_not_called()
        c.scalar.return_value = 0
        with self.assertRaises(RuntimeError):
            validate_dataset(c, 'orders')

    def test_reject_value_and_report(self):
        c = Mock()
        for n in (0,2,0):
            c.scalar.return_value = n
            self.assertEqual(publish_reject_count(c), n)
            c.dbutils.jobs.taskValues.set.assert_called_with(key='reject_count', value=n)
        c.sql.return_value.collect.return_value = [('order_item','ORDER_ITEM_ORDER_REFERENCE',1),
                                                    ('orders','DQ36_ORDER_TOTAL',1)]
        self.assertEqual(len(report_rejects(c, 2)), 2)
        with self.assertRaises(RuntimeError):
            report_rejects(c, 3)
PY
fi
```

**Expected:** `tests/test_runtime.py` is available. If the file already exists, inspect it rather than overwriting it.

#### Step 3E — Update the existing notebook dispatcher

```bash
python -X utf8 - <<'PY'
from pathlib import Path

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit('Unexpected baseline near: ' + old.splitlines()[0])
    return text.replace(old, new, 1)

entry = Path('notebooks/task.py')
code = entry.read_text(encoding='utf-8')
code = replace_once(code, 'from ecomsphere.context import Context\n', 'from ecomsphere.context import Context\nfrom ecomsphere.runtime import parse_batch, publish_reject_count\n')
old = '''c = Context(spark,dbutils,dbutils.widgets.get('catalog'),dbutils.widgets.get('prefix'),dbutils.widgets.get('run_id'),int(dbutils.widgets.get('batch')))
stage = dbutils.widgets.get('stage')'''
new = '''stage = dbutils.widgets.get('stage')
# Reject bad input before Context or any table write. The failure handler
# cannot create a meaningful batch audit row for a non-existent batch.
try:
    batch = parse_batch(dbutils.widgets.get('batch'))
except ValueError:
    if stage == 'failure':
        dbutils.notebook.exit('Invalid batch: no pipeline audit row created')
    raise
c = Context(spark,dbutils,dbutils.widgets.get('catalog'),dbutils.widgets.get('prefix'),dbutils.widgets.get('run_id'),batch)'''
code = replace_once(code, old, new)
code = replace_once(code, '    actions[stage](c)\n', '''    actions[stage](c)
    if stage == 'silver':
        # Publish only after Silver and its quarantine snapshot succeed.
        publish_reject_count(c)
''')
compile(code, str(entry), 'exec')
entry.write_text(code, encoding='utf-8', newline='\n')
print('Dispatcher updated')
PY
```

**Expected:** `Dispatcher updated`.

#### Step 3F — Update the job configuration

```bash
python -X utf8 - <<'PY'
from pathlib import Path

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit('Unexpected baseline near: ' + old.splitlines()[0])
    return text.replace(old, new, 1)

job = Path('resources/jobs.yml')
yml = job.read_text(encoding='utf-8')
# Preserve the existing reconciliation task, including the optional child job.
old = '''        - task_key: quality_and_silver
          depends_on:
            - task_key: ingest_relational
            - task_key: ingest_files
'''
new = '''        # A metadata query publishes a small array of selected dataset names.
        - task_key: select_datasets
          depends_on:
            - task_key: ingest_relational
            - task_key: ingest_files
          run_if: ALL_SUCCESS
          max_retries: 0
          notebook_task:
            notebook_path: ../notebooks/runtime_task.py
            base_parameters:
              stage: select
              catalog: ${var.catalog}
              prefix: ${var.prefix}
              run_id: "{{job.run_id}}"
              module_path: ${workspace.file_path}/notebooks
        # Databricks creates one read-only nested task per array element.
        - task_key: validate_datasets
          depends_on:
            - task_key: select_datasets
          run_if: ALL_SUCCESS
          for_each_task:
            inputs: "{{tasks.select_datasets.values.datasets}}"
            concurrency: 2
            task:
              task_key: validate_one_dataset
              max_retries: 0
              notebook_task:
                notebook_path: ../notebooks/runtime_task.py
                base_parameters:
                  stage: validate
                  dataset: "{{input}}"
                  catalog: ${var.catalog}
                  prefix: ${var.prefix}
                  run_id: "{{job.run_id}}"
                  module_path: ${workspace.file_path}/notebooks
        - task_key: quality_and_silver
          depends_on:
            - task_key: validate_datasets
'''
yml = replace_once(yml, old, new)
# The reporting branch runs only after the core pipeline has committed.
old = '        - task_key: record_failure\n'
new = '''        # Reporting is post-commit, not a dependency of finalize.
        - task_key: has_rejects
          depends_on:
            - task_key: quality_and_silver
            - task_key: finalize
          run_if: ALL_SUCCESS
          condition_task:
            left: "{{tasks.quality_and_silver.values.reject_count}}"
            op: GREATER_THAN
            right: "0"
        - task_key: quarantine_report
          depends_on:
            - task_key: has_rejects
              outcome: "true"
          max_retries: 0
          notebook_task:
            notebook_path: ../notebooks/runtime_task.py
            base_parameters:
              stage: report
              reject_count: "{{tasks.quality_and_silver.values.reject_count}}"
              catalog: ${var.catalog}
              prefix: ${var.prefix}
              run_id: "{{job.run_id}}"
              module_path: ${workspace.file_path}/notebooks
        - task_key: record_failure
'''
yml = replace_once(yml, old, new)
# Extend the existing core failure handler to cover the validation gate.
yml = replace_once(yml, '''            - task_key: ingest_files
            - task_key: quality_and_silver
''', '''            - task_key: ingest_files
            - task_key: select_datasets
            - task_key: validate_datasets
            - task_key: quality_and_silver
''')
job.write_text(yml, encoding='utf-8', newline='\n')
print('Job configuration updated')
PY
```

**Expected:** `Job configuration updated`.


**Before continuing:** all five file updates must be complete. If an expected baseline check fails, stop rather than forcing it; inspect your local differences. Do not repeat a successful block.

```bash
git status --short
git diff --stat
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** two modified and three new files; `Ran 14 tests`, `OK` for the reference application (10 existing + 4 new). Untracked files are listed by `git status`, not `git diff --stat`. No Databricks data has changed yet.

### Step 4 — Read the new execution graph

```mermaid
flowchart LR
 S[Setup] --> G[Generate sources]
 G --> R[Relational CDC]
 G --> F[JSON ingestion]
 R --> D[Select datasets]
 F --> D
 D --> V[For Each: validate datasets]
 V --> Q[Silver + reject_count]
 Q --> M[Gold]
 M --> C[Reconciliation]
 C --> Z[Finalize]
 Z --> I{Reject count > 0?}
 Q -. task value .-> I
 I -- true --> P[Quarantine report]
 I -- false --> N[Report excluded]
```

The core failure handler still covers all core tasks, including the metadata selector and For Each. The report is deliberately **after** finalize. Its failure is visible in the job run but does not change the committed watermark or core audit success; do not run a later batch solely to repair an old report. The report reads the current snapshot, not a historical run, so inspect it before another batch starts.

### Step 5 — Deploy the updated job

```bash
databricks bundle validate -t dev --var="$BUNDLE_VARS"
```

**Expected:** successful validation, no relevant warnings. If the CLI rejects `for_each_task`, `condition_task`, or a dynamic reference, inspect the error and CLI version before deploying. Do not manually edit the deployed job to bypass bundle validation.

```bash
databricks bundle deploy -t dev --var="$BUNDLE_VARS"
```

**Workspace → Jobs & Pipelines → open the deployed EcomSphere pipeline → Tasks.** Development mode can prefix the job's visible name. Confirm the task graph and that the notebook parameters point to `cl_ex_21` and `ecomsphere17_s21`. Inspect these task definitions:

| Task | Configuration |
|---|---|
| `select_datasets` | Depends on both ingestion tasks |
| `validate_datasets` | Inputs `{{tasks.select_datasets.values.datasets}}`, concurrency 2 |
| `validate_one_dataset` | Nested notebook parameter `dataset: {{input}}` |
| `has_rejects` | If/Else: reject count `>` 0; depends on Silver and finalize |
| `quarantine_report` | Depends on `has_rejects` outcome true |

Passing different `--var` values to `bundle run` alone does not update an already deployed job. Deploy again if the catalog or prefix changes.

---

## 5. Scenario 2 — Runtime input and a valid Batch 1

### Step 6 — Reject an invalid batch before processing

The application's fixtures support batches 1, 2 and 3. The new `parse_batch` rejects any other string before a task constructs its application Context. The failure handler exits without trying to audit a nonexistent batch.

**Before:** fresh namespace, no initialized tables.

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params batch=4,demo_fail=NO ecomsphere_pipeline
```

**Expected intentional failure:** setup raises `ValueError: Batch must be 1, 2 or 3`. Downstream processing does not run. If the failure handler is triggered, it exits with `Invalid batch: no pipeline audit row created`. The CLI returns a nonzero status; this is intentional. Do not use repair for an invalid input; start a new valid run in Step 7.

```sql
SHOW SCHEMAS IN cl_ex_21;
```

**Expected:** still no `ecomsphere17_s21_*` schemas. If schemas already exist, check the namespace before continuing.

### Step 7 — Run Batch 1 with a valid input

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params batch=1,demo_fail=NO ecomsphere_pipeline
```

**Workspace → Jobs & Pipelines → pipeline → Runs → latest run.** Open the run with batch 1, not the intentional failure. Select the task graph or individual task details.

**Expected:** core tasks succeed, `has_rejects` evaluates false, report is excluded/skipped. A false condition is not a task failure. The run succeeds.

---

## 6. Scenario 3 — Metadata-driven For Each and task values

### Step 8 — Inspect the dataset array and the nested tasks (Batch 1 run)

The metadata table contains all seven required datasets; we select three representative inputs for read-only verification to keep compute and class time manageable. This is not an ingestion filter. All seven still ingest.

```sql
SELECT source_object, source_type, is_active
FROM cl_ex_21.ecomsphere17_s21_meta.pipeline_config
ORDER BY source_object;
```

**Expected:** seven active rows: `customer`, `order_event_log`, `order_item`, `orders`, `payment`, `product_variant`, `shipment`.

In the run graph, click `select_datasets` and inspect its notebook output / task values. The relevant Python operation is:

```python
c.dbutils.jobs.taskValues.set(key='datasets', value=selected)
```

**Expected output:**

```text
Selected datasets: ['customer', 'order_event_log', 'orders']
```

The For Each Inputs field resolves the task value into a JSON array, not a string containing Python syntax. `{{input}}` is each individual string, not the entire array.

Select `validate_datasets` in the run graph and inspect its iterations. Select each iteration to see the nested notebook logs. The task reads the supplied name via `dbutils.widgets.get('dataset')` and checks its Bronze table has rows. This positive-count rule is specific to our nonempty fixtures; a real incremental pipeline may validly have zero new rows.

| Iteration input | Batch 1 expected log |
|---|---|
| `customer` | `customer: Bronze rows=2` |
| `order_event_log` | `order_event_log: Bronze rows=1` |
| `orders` | `orders: Bronze rows=2` |

Concurrency 2 permits up to two iterations at once; the third becomes eligible when a slot is free. Execution order and actual overlap can vary. Silver depends on the For Each parent, not its nested task key. A failed iteration fails the parent and blocks Silver.

| Python loop | Databricks For Each |
|---|---|
| One task controls iteration | Job service controls iteration |
| Custom per-dataset logs | Separate nested task run details |
| Concurrency implemented in code | Concurrency configured in YAML |

We deliberately avoid parallel writes to the shared relational load-control table. Our loop is read-only.

### Step 9 — Inspect the reject-count task value and the false branch

Open `quality_and_silver` output. After writing the quarantine snapshot, it runs:

```python
count = int(c.scalar(f'SELECT count(*) FROM {table}'))
c.dbutils.jobs.taskValues.set(key='reject_count', value=count)
```

The `table` here is `cl_ex_21.ecomsphere17_s21_quarantine.current_rejects`, constructed through the application Context. The displayed snippet explains the implementation; it is not a standalone notebook cell.

**Expected:** `reject_count=0`. Open `has_rejects` and confirm its outcome is false. The report should be excluded.

```sql
SELECT count(*) AS rejects
FROM cl_ex_21.ecomsphere17_s21_quarantine.current_rejects;

SELECT count(*) AS trusted_lines, sum(net_line_amount) AS revenue
FROM cl_ex_21.ecomsphere17_s21_gold.fact_sales_order_item;
```

**Expected:** 0 rejects; 2 trusted lines and 220.00 revenue.

---

## 7. Scenario 4 — Conditional reporting on Batch 2

### Step 10 — Run the next batch and observe a true condition

**Before:** Batch 1 succeeded and committed. Run Batch 2 only after it completes; do not overlap batches.

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params batch=2,demo_fail=NO ecomsphere_pipeline
```

Open the new run. The For Each still executes three iterations; Silver publishes `reject_count=2`. Gold, reconciliation and finalize succeed because the two quarantine records are expected business rejects, not pipeline failures.

The `has_rejects` task compares the numeric task value with zero. The `GREATER_THAN` operator performs numeric comparison; `EQUAL_TO` and `NOT_EQUAL` compare strings.

```yaml
condition_task:
  left: "{{tasks.quality_and_silver.values.reject_count}}"
  op: GREATER_THAN
  right: "0"
```

The report task depends on `outcome: "true"`. In the run graph, open `quarantine_report` and inspect its output. The report consumes the upstream task value via a notebook parameter called `reject_count` and prints a grouped count, not the raw rejected payload.

**Expected output:**

```text
order_item | ORDER_ITEM_ORDER_REFERENCE | 1
orders | DQ36_ORDER_TOTAL | 1
```

### Step 11 — Verify the actual business state

```sql
SELECT source_object, source_record_key, failed_rules
FROM cl_ex_21.ecomsphere17_s21_quarantine.current_rejects
ORDER BY source_object, source_record_key;

SELECT count(*) AS trusted_lines, sum(net_line_amount) AS revenue
FROM cl_ex_21.ecomsphere17_s21_gold.fact_sales_order_item;

SELECT last_committed_batch, pending_batch, count(*) AS sources
FROM cl_ex_21.ecomsphere17_s21_meta.cdc_watermark
GROUP BY last_committed_batch, pending_batch;
```

**Expected:**

| Source | Record key | Failed rule |
|---|---|---|
| order_item | OI004 | ORDER_ITEM_ORDER_REFERENCE |
| orders | O004 | DQ36_ORDER_TOTAL |

| Trusted lines | Revenue | Committed batch | Pending batch | Sources |
|---:|---:|---:|---|---:|
| 3 | 330.00 | 2 | NULL | 6 |

The quarantine report is an operational summary; it does not fix or delete rejected rows. The actual quality and reconciliation rules still determine which records reach Gold and whether the batch can commit.

---

## 8. Scenario 5 — Verify recovery and compare runs

### Step 12 — Run Batch 3

**Before:** Batch 2 succeeded and committed. The source simulator corrects the rejected order in Batch 3.

```bash
databricks bundle run -t dev --var="$BUNDLE_VARS" \
  --params batch=3,demo_fail=NO ecomsphere_pipeline
```

**Expected:** three nested validation iterations succeed, Silver sets `reject_count=0`, Gold and finalize succeed, the report is excluded again. The data recovery—not a hardcoded batch check—determines the branch outcome.

```sql
SELECT batch, status, trusted_lines, revenue, rejects
FROM cl_ex_21.ecomsphere17_s21_governance.pipeline_run_audit
ORDER BY batch, start_time;

SELECT count(*) AS current_rejects
FROM cl_ex_21.ecomsphere17_s21_quarantine.current_rejects;

SELECT count(*) AS historical_rejects
FROM cl_ex_21.ecomsphere17_s21_quarantine.reject_history;

SELECT last_committed_batch, pending_batch, count(*) AS sources
FROM cl_ex_21.ecomsphere17_s21_meta.cdc_watermark
GROUP BY last_committed_batch, pending_batch;
```

**Expected audit rows (one successful run per batch):**

| Batch | Status | Trusted lines | Revenue | Rejects | If/Else | Report |
|---:|---|---:|---:|---:|---|---|
| 1 | SUCCESS | 2 | 220.00 | 0 | false | Excluded |
| 2 | SUCCESS | 3 | 330.00 | 2 | true | Success |
| 3 | SUCCESS | 4 | 440.00 | 0 | false | Excluded |

Current rejects = 0, historical rejects = 2, committed batch = 3, pending batch = NULL for all six sources. The audit table has no row for invalid batch 4. If you ran valid batches multiple times, there may be additional run-history rows.

**Loop counts across the three runs (total Bronze rows, not latest extraction counts):**

| Dataset | Batch 1 | Batch 2 | Batch 3 |
|---|---:|---:|---:|
| customer | 2 | 4 | 5 |
| order_event_log | 1 | 2 | 3 |
| orders | 2 | 6 | 8 |

If time or Free Edition quotas limit the live walkthrough, finish Batch 1 and Batch 2 first to observe both condition outcomes. Run Batch 3 afterward using the same pending/committed state; do not skip a batch. Do not claim a run succeeded without inspecting its outcome.

---

## 9. Retain the validated application

### Step 13 — Commit and open a PR

Only after the required live checks succeed, retain the source changes. Do not commit local bundle state, generated credentials, or data. Session 19 CI checks the Python code; it does not deploy the job or exercise real Databricks task values.

```bash
python -X utf8 -m unittest discover -s tests -v
git add resources/jobs.yml notebooks/task.py notebooks/runtime_task.py \
  notebooks/ecomsphere/runtime.py tests/test_runtime.py
git diff --cached --stat
git commit -m "Add metadata-driven validation and conditional quarantine reporting"
git push -u origin session21-dynamic-execution
gh pr create --base main --head session21-dynamic-execution \
  --title "Add EcomSphere dynamic job execution" \
  --body "Validate runtime inputs, publish task values, and add For Each and conditional reporting."
```

Review PR files and CI, merge after checks pass, then synchronize `main`:

```bash
git switch main && git pull --ff-only origin main
git status -sb
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** synchronized clean `main`, 14 passing tests on the reference baseline.

### Step 14 — Create the completed Session 21 baseline ZIP

Only after the PR is merged and the ten original plus four new tests pass on clean `main`, export the committed application. The ZIP contains tracked files, not local bundle state or workspace data. Review tracked files for credentials before distributing.

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git archive --format=zip --output="$ZIP_DIR/Session_21_EcomSphere_Baseline.zip" HEAD
ls -lh "$ZIP_DIR/Session_21_EcomSphere_Baseline.zip"
git rev-parse HEAD
```

**Expected:** one ZIP representing the completed Session 21 commit, ready for Session 22.

### Restart and troubleshooting

| Situation | Safe next action |
|---|---|
| Baseline still has eight tests | Finish merging the delivered Session 20 implementation. Do not apply this update to Session 19. |
| No loop iterations / unresolved value | Inspect selector output and `{{tasks.select_datasets.values.datasets}}`; check the upstream dependency and JSON array. |
| Report excluded in Batch 1 or 3 | Expected; no repair needed. |
| Condition unexpectedly false in Batch 2 | Verify Silver output and current quarantine count; inspect dynamic reference. Do not change the expected business metrics. |
| Core task fails | Inspect the task logs and pending batch; correct the problem and repair the failed core run before advancing. |
| Report fails after finalize | Core batch may already be committed. Inspect audit and watermark; repair reporting before a later batch overwrites the current snapshot. |
| Need a new rehearsal | Prefer an unused dedicated prefix and redeploy; do not delete earlier tables or checkpoint files independently. |

**Active recall**

1. Why is the list of dataset names a task value rather than a job parameter or a Delta table containing business rows?
2. Why does `reject_count=0` exclude the report but not prevent finalization?
3. What is the difference between the For Each parent, nested task and Python loop, and why does Silver depend on the parent?

### References

- [Job parameters](https://docs.databricks.com/aws/en/jobs/job-parameters)
- [Task parameters](https://docs.databricks.com/aws/en/jobs/task-parameters)
- [Task values](https://docs.databricks.com/aws/en/jobs/task-values)
- [Dynamic value references](https://docs.databricks.com/aws/en/jobs/dynamic-value-references)
- [For Each task](https://docs.databricks.com/aws/en/jobs/tasks/for-each)
- [If/Else task](https://docs.databricks.com/aws/en/jobs/tasks/if-else/)
- [Bundle job task types](https://docs.databricks.com/aws/en/dev-tools/bundles/job-task-types)
- [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
