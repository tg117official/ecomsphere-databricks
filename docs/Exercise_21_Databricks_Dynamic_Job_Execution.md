# Session 21 — EcomSphere: Job Parameters, Task Values and Dynamic Execution

## 1. Today’s learning map — what to observe

**Engineering objective:** let runtime data decide which work Databricks performs, while preserving the pipeline's reconciliation and CDC commit boundary.

### A. Parameters — how values enter the application

- **Bundle variables:** select the deployment environment (catalog and schema prefix).
- **Job parameters:** supply the inputs for a particular run (batch and failure switch).
- **Task parameters:** give each task its own responsibility or input (stage, dataset).
- **Notebook widgets:** receive the actual parameter values in Python.
- **Parameter precedence:** understand which value wins if parameter names collide.
- **Dynamic value references:** let Databricks resolve run IDs and upstream outputs automatically.

### B. Task communication — how values move between tasks

- **Task values:** publish small results such as a dataset array or reject count.
- **Producer and consumer:** identify which task creates a value and which task uses it.
- **Parameter validation:** reject invalid input before any data processing begins.

### C. Orchestration — how the execution path changes

- **For Each:** execute the same notebook once per element of a runtime array.
- **Concurrency:** control how many iterations can run at once.
- **If/Else:** choose a path using a business condition, such as whether rejects exist.
- **Run If:** gate tasks using upstream execution status, not a business value.

| What students will observe | Evidence in the job run |
|---|---|
| Correct deployment environment | Catalog and prefix in deployed task parameters |
| Runtime input | `batch=4` fails early; valid batches use the same deployed job |
| Task-to-task communication | `datasets` and `reject_count` in task outputs |
| Dynamic iteration | Three nested task executions with different inputs |
| Dynamic branching | Report excluded → executed → excluded |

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

**Expected:** synchronized `main`, ten passing tests (the verified code checkpoint is `6280212`; later documentation-only commits such as `3e45cda` are acceptable), `ingest_relational` and `ingest_files` present. Reconciliation may be a notebook or a Run Job task; both are supported. If there are eight tests or a single `bronze_ingestion` task, stop: this is not the required Session 20 baseline.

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
databricks current-user me -p FREE
```

**Expected:** intended Free Edition workspace and correct user. The catalog name must be an existing simple SQL identifier. Free Edition allows at most five concurrent job tasks per account and has compute quotas; the loop uses concurrency two. Actual overlap is not guaranteed. Keep other jobs idle.

---

## 3. Scenario 1 — Follow a value from deployment to execution

### Concept 1 — Bundle variables: where will the job write?

A bundle variable is an input to the **deployment configuration**. Here `catalog` and `prefix` identify the target data namespace; we need not edit the job YAML for each environment.

**Trace the actual EcomSphere configuration** (read-only excerpts, not cells to execute):

| Location | Expression or value | Purpose |
|---|---|---|
| `databricks.yml` | `variables: catalog, prefix` | Declare configurable inputs |
| Git Bash | `--var="$BUNDLE_VARS"` | Supply `catalog=cl_ex_21,prefix=ecomsphere17_s21` |
| `resources/jobs.yml` | `catalog: ${var.catalog}` | Substitute during deployment |
| Deployed task | `catalog: cl_ex_21` | Stored configuration |
| `notebooks/task.py` | `dbutils.widgets.get('catalog')` | Read the supplied string |

```mermaid
flowchart LR
 A[CLI: catalog=cl_ex_21] --> B[Bundle substitution]
 B --> C[Deploy: catalog=cl_ex_21]
 C --> D[Notebook widget]
 D --> E[Context builds table names]
```

**Key distinction:** changing `--var` at run time does not rewrite a previously deployed job. Deploy again, then check the actual remote task parameters. Otherwise an apparently new Batch 1 could run against an older catalog with Batch 2 already committed.

### Concept 2 — Job parameters: what should this run process?

A job parameter applies to a specific job run. `batch` is declared with default `"1"`; `demo_fail` defaults to `"NO"`. Running with `--params batch=2,demo_fail=NO` overrides the defaults for that run, without deploying again.

```mermaid
flowchart LR
 A[Run: batch=2] --> B[Job parameter]
 B --> C[Setup: batch=2]
 B --> D[Silver: batch=2]
 B --> E[Finalize: batch=2]
```

Databricks automatically pushes job parameters down to notebook tasks that accept key-value parameters. All these tasks therefore receive the same batch. A dynamic reference such as `{{job.parameters.batch}}` can explicitly reference a job parameter where needed; this application uses automatic pushdown for `batch` instead.

### Concept 3 — Task parameters and notebook widgets: what should this task do?

A task parameter belongs to an individual task. The existing dispatcher receives a different `stage` from each task, even though the tasks execute the same notebook.

| Task | `stage` | `batch` during Batch 2 |
|---|---|---|
| `setup` | `setup` | `2` |
| `quality_and_silver` | `silver` | `2` |
| `finalize` | `finalize` | `2` |

```yaml
# Existing task configuration (excerpt)
base_parameters:
  stage: silver
  catalog: ${var.catalog}
  prefix: ${var.prefix}
  run_id: "{{job.run_id}}"
```

```python
# Inside the notebook: widgets expose the supplied values as strings.
stage = dbutils.widgets.get('stage')
batch = dbutils.widgets.get('batch')
```

**Precedence:** for notebook tasks, a job parameter overrides a same-named task parameter; the widget default is the fallback if no value is supplied. For example, a hypothetical task `batch: "1"` would receive `"2"` during a run with job parameter `batch=2`. Do not add that conflicting parameter. Keep `stage`, `dataset` and `reject_count` task-specific.

### Concept 4 — Dynamic value references: who resolves the placeholder?

Databricks resolves runtime references written in double braces. They are configuration expressions, not executable Python expressions.

| Reference | Resolves to | Purpose |
|---|---|---|
| `{{job.run_id}}` | Numeric run identifier (passed as a string to widgets) | Correlate audit and pipeline records |
| `{{job.parameters.batch}}` | Selected job parameter | Explicit runtime parameter reference when needed |
| `{{tasks.select_datasets.values.datasets}}` | Array published by selector | Drive the For Each task |
| `{{tasks.quality_and_silver.values.reject_count}}` | Count published by Silver | Drive the condition and report |
| `{{input}}` | One item of a For Each array | Identify the nested task's dataset |

`${var.catalog}` is a **bundle substitution** resolved during deployment; `{{job.run_id}}` is a **dynamic reference** resolved during execution. The latter is not known when we deploy.

### Quick comparison — input, output and lifetime

| Mechanism | Direction | When determined |
|---|---|---|
| Bundle variable | Developer → deployed configuration | Deployment |
| Job parameter | Caller → job and notebook tasks | Run start |
| Task parameter | Job configuration → individual task | Task execution |
| Task value | Producer task → downstream consumer | After the producer publishes |
| Delta table | Writer → readers, including later jobs | Persistent storage |

The goal is to choose the right mechanism, not to pass all information through parameters.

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

> **Concept focus — publish a task value, not a dataset.** `runtime.py` will publish two small values: an array of three dataset names and an integer reject count. The underlying Bronze and quarantine records remain in Delta tables. These values control the work; they do not replace business data.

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

> **Concept focus — consume task parameters through widgets.** The same notebook receives `stage=select`, `stage=validate` or `stage=report`; `dataset` and `reject_count` provide task-specific inputs. `parse_batch` converts a validated widget string into an integer.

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

> **Concept focus — connect producers to consumers.** The job YAML connects selector output to For Each Inputs, each loop item to `dataset`, and Silver output to the conditional reporting branch. Dependencies make sure a value is produced before a consumer tries to read it. A dynamic reference alone is not a substitute for declaring a dependency.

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

**Concept checkpoint — validate vs deploy vs run.** `validate` checks configuration, `deploy` updates workspace code and job definitions, `run` executes the deployed job. Only deployment applies the new catalog and prefix in this configuration. Every workspace command below explicitly selects `-p FREE` so a different configured Azure workspace is not used accidentally.

```bash
databricks bundle validate -t dev -p FREE --var="$BUNDLE_VARS"
```

**Expected:** successful validation, no relevant warnings. If the CLI rejects `for_each_task`, `condition_task`, or a dynamic reference, inspect the error and CLI version before deploying. Do not manually edit the deployed job to bypass bundle validation.

```bash
databricks bundle deploy -t dev -p FREE --var="$BUNDLE_VARS"
```

**Workspace → Jobs & Pipelines → open the deployed EcomSphere pipeline → Tasks.** Development mode can prefix the job's visible name. Confirm the task graph and that the notebook parameters point to `cl_ex_21` and `ecomsphere17_s21`. Inspect these task definitions:

| Task | Configuration |
|---|---|
| `select_datasets` | Depends on both ingestion tasks |
| `validate_datasets` | Inputs `{{tasks.select_datasets.values.datasets}}`, concurrency 2 |
| `validate_one_dataset` | Nested notebook parameter `dataset: {{input}}` |
| `has_rejects` | If/Else: reject count `>` 0; depends on Silver and finalize |
| `quarantine_report` | Depends on `has_rejects` outcome true |

### Mandatory checkpoint — verify the remote deployment, not just local YAML

```bash
echo "$BUNDLE_VARS"
databricks bundle summary -t dev -p FREE --var="$BUNDLE_VARS"
```

Use the returned job links to open the pipeline and reset job. Check their actual task parameters in **Jobs & Pipelines → job → Tasks → select notebook task**. For the pipeline, inspect `setup` and the new tasks (including the nested notebook in For Each); for the reset job, inspect `reset`.

If using the CLI, obtain each numeric job ID from the corresponding job URL (IDs differ by workspace), then inspect the deployed JSON:

```bash
read -r -p "Pipeline job ID: " PIPELINE_JOB_ID
read -r -p "Reset job ID: " RESET_JOB_ID
databricks jobs get "$PIPELINE_JOB_ID" -p FREE -o json
databricks jobs get "$RESET_JOB_ID" -p FREE -o json
```

| Remote evidence | Required before running |
|---|---|
| Notebook `base_parameters.catalog` in both jobs | `cl_ex_21` |
| Notebook `base_parameters.prefix` in both jobs | `ecomsphere17_s21` |
| Pipeline task keys | `select_datasets`, `validate_datasets`, `has_rejects`, `quarantine_report` present |
| For Each nested task | `validate_one_dataset`, `dataset: {{input}}` |

**Stop if anything differs.** Verify the local changes and 14 tests, re-export the intended `BUNDLE_VARS`, redeploy with `-p FREE`, and check again. If using an alternative fresh prefix, the remote values and SQL queries must match that prefix instead. Do not run or reset a job pointing at an older session.

---

## 5. Scenario 2 — Runtime input and a valid Batch 1

### Step 6 — Reject an invalid batch before processing

The application's fixtures support batches 1, 2 and 3. The new `parse_batch` rejects any other string before a task constructs its application Context. The failure handler exits without trying to audit a nonexistent batch.

**Concept focus — parameter validation.** Widgets deliver strings; `parse_batch` accepts only `"1"`, `"2"`, `"3"`. This is an input contract, separate from the watermark rule that determines which valid batch can run next. For example, `"4"` is invalid input; `"1"` is valid input but may violate the sequence if Batch 2 is already committed.

**Before:** fresh namespace, no initialized tables.

```bash
databricks bundle run -t dev -p FREE --var="$BUNDLE_VARS" \
  --params batch=4,demo_fail=NO ecomsphere_pipeline
```

**Expected intentional failure:** setup raises `ValueError: Batch must be 1, 2 or 3`. Downstream processing does not run. If the failure handler is triggered, it exits with `Invalid batch: no pipeline audit row created`. The CLI returns a nonzero status; this is intentional. Do not use repair for an invalid input; start a new valid run in Step 7.

```sql
SHOW SCHEMAS IN cl_ex_21;
```

**Expected:** still no `ecomsphere17_s21_*` schemas. If schemas already exist, check the namespace before continuing.

### Step 7 — Run Batch 1 with a valid input

```bash
databricks bundle run -t dev -p FREE --var="$BUNDLE_VARS" \
  --params batch=1,demo_fail=NO ecomsphere_pipeline
```

**Workspace → Jobs & Pipelines → pipeline → Runs → latest run.** Open the run with batch 1, not the intentional failure. Select the task graph or individual task details.

**Expected:** core tasks succeed, `has_rejects` evaluates false, report is excluded/skipped. A false condition is not a task failure. The run succeeds.

---

## 6. Scenario 3 — Metadata-driven For Each and task values

### Concept 5 — Task values: producer → consumer

A task value is a small JSON-compatible output saved by Databricks for use within the same job run. It is published using `dbutils.jobs.taskValues.set(key=..., value=...)` from a Python notebook task. A downstream task uses a dynamic reference to consume it.

| Producer task | Published key | Example value | Consumer |
|---|---|---|---|
| `select_datasets` | `datasets` | `["customer", "order_event_log", "orders"]` | `validate_datasets` |
| `quality_and_silver` | `reject_count` | `2` | `has_rejects`, `quarantine_report` |

```mermaid
flowchart LR
 A[Selector reads metadata] --> B[Publish datasets array]
 B --> C[For Each resolves Inputs]
 C --> D[Nested task receives dataset widget]
```

A task value is not a Python variable shared between notebook sessions. Databricks stores the small published value and resolves the reference for the consumer. Use Delta tables for persistent datasets and history; use task values for counts, flags, IDs and small arrays.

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

### Concept 6 — For Each: one definition, many executions

```yaml
# Relevant configuration excerpt (not a separate update)
for_each_task:
  inputs: "{{tasks.select_datasets.values.datasets}}"
  concurrency: 2
  task:
    task_key: validate_one_dataset
    notebook_task:
      base_parameters:
        dataset: "{{input}}"
```

```mermaid
flowchart LR
 A[Three dataset names] --> B[For Each parent]
 B --> C[customer]
 B --> D[order_event_log]
 B --> E[orders]
 C --> F[Silver waits for parent]
 D --> F
 E --> F
```

`concurrency: 2` is a ceiling on simultaneous iterations, not a guaranteed execution order or two simultaneous runs of the whole pipeline. `max_concurrent_runs: 1` still restricts the parent job to one run at a time.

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

### Concept 7 — Pass an integer between tasks and make a decision

```mermaid
flowchart LR
 A[Silver counts current rejects] --> B[Publish reject_count]
 B -. value .-> C{has_rejects > 0?}
 D[Finalize succeeds] --> C
 C -- true --> E[Report receives reject_count]
 C -- false --> F[Report excluded]
```

The producer is Silver. `has_rejects` consumes its count for the decision, while `quarantine_report` receives the same count as its `reject_count` widget parameter when the condition is true. The condition waits for both Silver and successful finalization. The report reads the actual grouped rejects from Delta and verifies its count against the passed value.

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

### Concept 8 — Run If vs If/Else

| Feature | Run If | If/Else |
|---|---|---|
| Evaluates | Upstream execution statuses | Values and expressions |
| EcomSphere example | `ALL_SUCCESS` before Silver; `AT_LEAST_ONE_FAILED` for core failure handler | `reject_count > 0` |
| False or unmet condition | Task does not run | Non-selected branch does not run |
| Purpose | Dependency and failure control | Business-driven branching |

The report task has `depends_on: has_rejects` with `outcome: "true"`. In Batch 1 a false outcome excludes the report; in Batch 2 the true outcome activates it. An excluded report is expected behavior, not a failure. The core pipeline commits first; a later reporting failure can affect the overall job status but does not roll back the watermark.

### Step 10 — Run the next batch and observe a true condition

**Before:** Batch 1 succeeded and committed. Run Batch 2 only after it completes; do not overlap batches.

```bash
databricks bundle run -t dev -p FREE --var="$BUNDLE_VARS" \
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
databricks bundle run -t dev -p FREE --var="$BUNDLE_VARS" \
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
| CLI attempts Azure workspace or OAuth endpoint lookup fails | Use `-p FREE` explicitly and verify `databricks current-user me -p FREE`; check profile authentication and connectivity if still failing. |
| Batch 1 reports `committed=2` | Inspect deployed catalog/prefix and task graph before changing anything. Redeploy if still targeting Session 20. If the correct namespace already contains committed data, select a fresh prefix for a new demonstration. |
| Reset refuses ownership or confirmation | Do not bypass the guard. Inspect the actual reset job catalog/prefix and ownership marker; use a fresh dedicated namespace if needed. |

**Active recall**

1. Why is the list of dataset names a task value rather than a job parameter or a Delta table containing business rows?
2. Why does `reject_count=0` exclude the report but not prevent finalization?
3. What is the difference between the For Each parent, nested task and Python loop, and why does Silver depend on the parent?

### References

- [Bundle substitutions and variables](https://docs.databricks.com/aws/en/dev-tools/bundles/variables)
- [Configure job parameters in bundles](https://docs.databricks.com/aws/en/dev-tools/bundles/job-parameters)
- [Bundle CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Control job task flow](https://docs.databricks.com/aws/en/jobs/control-flow)

- [Job parameters](https://docs.databricks.com/aws/en/jobs/job-parameters)
- [Task parameters](https://docs.databricks.com/aws/en/jobs/task-parameters)
- [Task values](https://docs.databricks.com/aws/en/jobs/task-values)
- [Dynamic value references](https://docs.databricks.com/aws/en/jobs/dynamic-value-references)
- [For Each task](https://docs.databricks.com/aws/en/jobs/tasks/for-each)
- [If/Else task](https://docs.databricks.com/aws/en/jobs/tasks/if-else/)
- [Bundle job task types](https://docs.databricks.com/aws/en/dev-tools/bundles/job-task-types)
- [Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
