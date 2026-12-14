# Session 21 — EcomSphere: Job Parameters, Task Values and Dynamic Execution

## 1. What we will learn today

**Goal:** Make the same EcomSphere job behave differently depending on its inputs and the data it processes.

Today we will run the same pipeline for three batches. Databricks will automatically check three selected Bronze tables, count rejected records, and run a report only when there are rejects.

### A. How do values enter a job?

| Concept | Simple meaning | Where to show it in our project |
|---|---|---|
| **Bundle variables** | Tell Databricks where to deploy/configure the job and where it should write data. | `databricks.yml` → `variables` |
| **Job parameters** | Tell the job what to process in this run. | `resources/jobs.yml` → `parameters` |
| **Task parameters** | Give a particular task its own input. | `resources/jobs.yml` → `notebook_task.base_parameters` |
| **Notebook widgets** | Let Python read the values sent to the notebook. | `notebooks/task.py` → `dbutils.widgets.get()` |
| **Parameter precedence** | Decide which input wins when names match. | Job `parameters` vs task `base_parameters` |
| **Dynamic value references** | Ask Databricks to fill in a value at runtime. | `resources/jobs.yml` → `{{job.run_id}}` |

### B. How do tasks share information?

| Concept | Simple meaning | Where to show it after Step 3 |
|---|---|---|
| **Task values** | One task saves a small result so another task can use it. | `notebooks/ecomsphere/runtime.py` → `taskValues.set()` |
| **Producer / consumer** | The task that creates the value / the task that uses it. | `resources/jobs.yml` → `select_datasets` / `validate_datasets` |
| **Parameter validation** | Check the input before processing starts. | `runtime.py` → `parse_batch()`; `notebooks/task.py` |

### C. How does the job decide which tasks to run?

| Concept | Simple meaning | Where to show it after Step 3 |
|---|---|---|
| **For Each** | Run the same task once for every item in a list. | `resources/jobs.yml` → `for_each_task` |
| **Concurrency** | Maximum number of loop iterations that can run at once. | `resources/jobs.yml` → `concurrency: 2` |
| **If/Else** | Decide what to run based on a value. | `resources/jobs.yml` → `condition_task` |
| **Run If** | Decide whether to run based on earlier task statuses. | `resources/jobs.yml` → `run_if` |

**What we will see at the end:**

| Input | For Each iterations | Rejects | Quarantine report |
|---|---:|---:|---|
| Batch 4 (invalid) | None | — | Not run |
| Batch 1 | 3 | 0 | Skipped |
| Batch 2 | 3 | 2 | Executed |
| Batch 3 | 3 | 0 | Skipped |

Task values are for small pieces of information such as counts, names and flags. We still store actual business records and history in Delta tables.

---

## 2. Start here — baseline and environment setup (mandatory)

### Step 1A — Start from the completed Session 20 application

Use the same EcomSphere GitHub repository. We do **not** start from the original application or repeat earlier exercises.

| Starting requirement | Expected value |
|---|---|
| Repository | `tg117official/ecomsphere-databricks` |
| Local Git Bash directory | `/d/TG117/Projects/ecomsphere-databricks` |
| Stable Session 20 application commit | `6280212` — merged PR #4 |
| Baseline ZIP (reference copy, if needed) | `Session_20_EcomSphere_Baseline.zip` from commit `6280212` |
| Starting branch | `main`, clean and synchronized with `origin/main` |
| Tests before today's changes | 10 passing |
| Today's new branch | `session21-dynamic-execution` |
| Existing ingestion | `ingest_relational` and `ingest_files` |

Later documentation-only commits (for example `3e45cda`) are fine. Keep those commits; there is no need to reset `main` to an older commit. The ZIP is a copy of the tracked application files, not a Git repository with history. For this session use the existing cloned repository; do not extract the ZIP over a working repository.

**Requirements:** Git Bash, Python, GitHub CLI with repository access, Databricks CLI with profile `FREE`, Free Edition workspace and permission to create catalog/schema/table/volume objects. Stop any active or queued EcomSphere runs before deployment. No new repository or Python packaging is needed.

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
git fetch origin --prune
gh pr list --state open
```

If there are uncommitted application changes, or the Session 20 PR is not merged, finish and verify that work first. Do not discard changes. Continue from clean `main`:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
git diff --name-status 6280212 HEAD
python -X utf8 -m unittest discover -s tests -v
grep -E 'task_key: (ingest_relational|ingest_files|reconciliation|finalize)' resources/jobs.yml
```

**Expected:** local `main` matches `origin/main`; `Ran 10 tests`, `OK`; two separate ingestion tasks. The diff from `6280212` should be empty or show only expected documentation changes. If this commit is not in your history, check that your repository contains the equivalent Session 20 application and tests. If there are only eight tests, a single `bronze_ingestion` task, or unexpected code changes, stop and verify the baseline. The optional reconciliation child job is also supported, but not required.

### Step 1B — Save the baseline and create the feature branch

```bash
git branch backup/session21-baseline-$(date +%Y%m%d-%H%M%S) HEAD
git switch -c session21-dynamic-execution
```

**Expected:** branch `session21-dynamic-execution`. If you already created this branch, inspect its state and use `git switch session21-dynamic-execution` instead. Do not recreate or reset it. If you already applied today's code, use the restart table at the end instead of applying the code again.

### Step 2A — Create a fresh Databricks catalog

We will use new data for this exercise, while keeping the Session 20 application code and existing deployment identity.

**Databricks workspace → New → Notebook → choose SQL** (serverless compute). Run:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_21;
SHOW SCHEMAS IN cl_ex_21;
```

**Expected:** no schemas starting with `ecomsphere17_s21_`. The application creates its own schemas, tables and volumes in Batch 1.

If those schemas already contain rehearsal data, use a fresh unused prefix (e.g. `ecomsphere17_s21_live`) and replace the prefix in **all** deployment commands and SQL queries in this lesson. Do not delete Session 20 data. Do not remove the application's ownership check.

### Step 2B — Set the Git Bash environment variables (copy this block)

**Run in Git Bash, from the repository root.** Keep this terminal open for all Databricks commands in today's exercise.

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_21
export PREFIX=ecomsphere17_s21
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"

echo "$BUNDLE_VARS"
databricks --version
databricks current-user me -p FREE
```

**Expected:**

```text
catalog=cl_ex_21,prefix=ecomsphere17_s21
```

The last command should return your intended Free Edition workspace user. If it fails, check your `FREE` profile and login before continuing. Always include `-p FREE` on workspace commands, even after exporting the profile. If you open a new Git Bash window, run this export block again.

| Setting | Value | Where to find it |
|---|---|---|
| CLI profile | `FREE` | Git Bash; explicit `-p FREE` |
| Catalog | `cl_ex_21` | `--var`; declaration in `databricks.yml` |
| Schema prefix | `ecomsphere17_s21` | `--var`; declaration in `databricks.yml` |
| Bundle name | `ecomsphere-session17` | `databricks.yml` → `bundle.name` |
| Engine | `direct` | `databricks.yml` → `bundle.engine` |
| Target | `dev` | `databricks.yml` → `targets.dev` |
| Job resource key | `ecomsphere_pipeline` | `resources/jobs.yml` → `resources.jobs` |

No change to `databricks.yml` is required. The `--var` argument will pass the catalog and prefix to the bundle when we deploy. Free Edition has a limit of five concurrent job tasks per account and compute quotas; our loop uses concurrency two. Keep other jobs idle.

---

## 3. Scenario 1 — Follow a value from Git Bash to Python

The examples in this section explain code and configuration. Open the named files in your editor and search for the indicated text. **Do not execute these excerpts or add them again.** We will apply the actual changes in Step 3.

### Concept 1 — Bundle variables: where will the job write data?

A bundle variable is an input to the bundle when it is deployed. For our application, `catalog` and `prefix` tell the tasks which data namespace to use.

**Show the code:**

| Open file / location | Search for | What it does |
|---|---|---|
| `databricks.yml` | `variables:` | Declares `catalog` and `prefix` so they can be changed without editing job code. |
| Git Bash | `echo "$BUNDLE_VARS"` | Shows the values we will supply. |
| `resources/jobs.yml` | `catalog: ${var.catalog}` | Databricks replaces the placeholder during deployment. |
| `notebooks/task.py` | `dbutils.widgets.get('catalog')` | Reads the supplied catalog inside Python. |
| `notebooks/ecomsphere/context.py` | `def schema`, `def table` | Builds the full schema/table name using catalog and prefix. |

```mermaid
flowchart LR
 A[Git Bash: catalog=cl_ex_21] --> B[Bundle variable]
 B --> C[Deploy: catalog=cl_ex_21]
 C --> D[Notebook widget]
 D --> E[Python builds table name]
```

Example table name: `cl_ex_21.ecomsphere17_s21_bronze.bronze_customer`.

**Important:** Setting `BUNDLE_VARS` or passing `--var` to `bundle run` does not update an already deployed job. We must run `bundle deploy` first. Otherwise Batch 1 may accidentally run against the previous catalog, where Batch 2 has already finished. We will verify the deployed values in Step 5.

### Concept 2 — Job parameters: what should this job run process?

A job parameter is a value supplied when starting a job. For example, `batch=2` tells the application to process Batch 2. `demo_fail=NO` disables the deliberate failure switch from the previous exercise.

**Open:** `resources/jobs.yml` → under `ecomsphere_pipeline`, find `parameters:`.

```yaml
# Existing job configuration — read only
parameters:
  - name: batch
    default: "1"
  - name: demo_fail
    default: "NO"
```

If we start the job with `--params batch=2,demo_fail=NO`, it uses Batch 2 for that run. There is no need to deploy again just to change the batch number.

```mermaid
flowchart LR
 A[Run: batch=2] --> B[Job parameter]
 B --> C[Setup: batch=2]
 B --> D[Silver: batch=2]
 B --> E[Finalize: batch=2]
```

Databricks automatically passes job parameters to notebook tasks that accept key-value inputs. This is called **parameter pushdown**. In this application each notebook reads `batch` through a widget.

### Concept 3 — Task parameters and widgets: what should each task do?

A task parameter is an input for one task. We reuse the same notebook for several tasks and tell it which action to perform with the `stage` parameter.

**Open:** `resources/jobs.yml` → `quality_and_silver` → `notebook_task.base_parameters`.

```yaml
# Existing task configuration — read only
base_parameters:
  stage: silver
  catalog: ${var.catalog}
  prefix: ${var.prefix}
  run_id: "{{job.run_id}}"
```

**Open:** `notebooks/task.py` → find `dbutils.widgets.get('stage')` and the `actions` dictionary.

```python
# Examples of reading widget values — read only
stage = dbutils.widgets.get('stage')
batch = dbutils.widgets.get('batch')
```

Widgets provide the input as text. Python reads the text and uses it to choose a function or convert a value to an integer.

| Task | Its own `stage` parameter | Shared job parameter during Batch 2 |
|---|---|---|
| `setup` | `setup` | `batch=2` |
| `quality_and_silver` | `silver` | `batch=2` |
| `finalize` | `finalize` | `batch=2` |

**Parameter precedence:** if a job and a notebook task use the same parameter name, the job value wins. For example, if a task had `batch: "1"` but the run specified `batch=2`, the task would receive `"2"`. A widget default is used when no value is supplied. Do not add this hypothetical conflict to the configuration.

### Concept 4 — Dynamic value references: how does Databricks fill in a value?

Double braces `{{...}}` tell Databricks to look up a value during execution. These are not Python expressions. Compare them with `${var.catalog}`, which is filled in during deployment.

**Open:** `resources/jobs.yml` and search for `{{job.run_id}}`. The remaining new references will be visible after Step 3F.

| Reference | What Databricks supplies | Where to see it |
|---|---|---|
| `{{job.run_id}}` | Current job run ID | `base_parameters.run_id`; used by `context.py` to identify audit records |
| `{{job.parameters.batch}}` | Current batch parameter | Example reference; our job uses automatic pushdown instead |
| `{{tasks.select_datasets.values.datasets}}` | List created by `select_datasets` | `validate_datasets.for_each_task.inputs` |
| `{{input}}` | One item from that list | `validate_one_dataset` → `base_parameters.dataset` |
| `{{tasks.quality_and_silver.values.reject_count}}` | Count created by Silver | `has_rejects.condition_task.left`; `quarantine_report.base_parameters.reject_count` |

### Quick comparison — when should we use each one?

| Mechanism | Example | When the value is decided |
|---|---|---|
| Bundle variable | `catalog=cl_ex_21` | Deployment |
| Job parameter | `batch=2` | Starting a run |
| Task parameter | `stage=silver` | Starting a task |
| Task value | `reject_count=2` | After an earlier task creates it |
| Delta table | Actual order or customer records | Stored for later use, including future runs |

**Before today's changes:** both ingestion tasks finish before Silver begins. Silver already writes rejected records to a table. We will now use the number of rejected records to decide whether a report is needed.

---

## 4. Add the runtime changes (small copy-paste blocks)

### Step 3 — Update the application and job configuration

We will create three files and update two existing files. Ingestion, Silver and Gold business logic, CI and the optional child job remain unchanged. The update blocks check the old code before replacing it. Copy one block at a time; no separate patch or ZIP is needed.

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

**Expected:** `session21-dynamic-execution`, clean working tree, at the Session 20 starting point (`6280212` or a later documentation-only commit such as `3e45cda`). If you are still on clean `main`, return to Step 1B. Copy only the code inside each block, not the backticks or terminal prompt. Run each block once, in order. Stop if any block fails.

**Concept: Task values.** We will save a list of three dataset names and one reject count, not the actual business records. Those remain in Delta tables.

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

**Expected:** `notebooks/ecomsphere/runtime.py` is available. If it already exists, inspect it instead of overwriting it.

**Open the new file** `notebooks/ecomsphere/runtime.py` and find these functions:

| Function | What to show students |
|---|---|
| `parse_batch()` | Only `"1"`, `"2"`, `"3"` are allowed. |
| `select_datasets()` | Reads the metadata table, picks three names, saves `datasets` using `taskValues.set()`. |
| `validate_dataset()` | Reads one Bronze table and counts its rows. No writes. |
| `publish_reject_count()` | Counts current rejected records and saves `reject_count`. |
| `report_rejects()` | Reads the quarantine table, groups the rows and checks the count against the input. |

**Concept: Task parameters and widgets.** One notebook can do three different jobs, depending on the `stage` it receives. `dataset` and `reject_count` are inputs for specific tasks.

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

**Expected:** `notebooks/runtime_task.py` is available. If it already exists, inspect it instead of overwriting it.

**Open:** `notebooks/runtime_task.py` → search for `stage = dbutils.widgets.get('stage')`.

| Stage received | Function called |
|---|---|
| `select` | `select_datasets(c)` |
| `validate` | `validate_dataset(c, dbutils.widgets.get('dataset'))` |
| `report` | `report_rejects(c, int(dbutils.widgets.get('reject_count')))` |

The `dataset` widget receives one dataset name. The `reject_count` widget receives text, which is converted to an integer for the report.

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

**Expected:** `tests/test_runtime.py` is available. If it already exists, inspect it instead of overwriting it.

**Open:** `tests/test_runtime.py` → four `test_...` methods. They check valid/invalid batch inputs, the dataset list, read-only validation and reject-count reporting. They use mocked results (pretend SQL responses), so they can run without Spark.

#### Step 3E — Update the existing notebook dispatcher

**Concept: Parameter validation and publishing a task value.** In `notebooks/task.py`, check the batch before constructing `Context`. After Silver finishes, publish the reject count. Keep the existing task routing and failure switch.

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

**Open:** `notebooks/task.py` → search for `parse_batch(` and `publish_reject_count(c)`. Notice that the latter runs only after the `silver` action succeeds.

**Concept: Producer and consumer.** The job config connects the task that creates a value to the task that uses it. A dynamic reference does not automatically create a dependency; `depends_on` makes the consumer wait.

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

**Open:** `resources/jobs.yml` and search for these keys:

| Task / key | What to show students |
|---|---|
| `select_datasets` | Waits for both ingestion tasks. |
| `validate_datasets` | `inputs` reads the list; `concurrency: 2` limits the loop. |
| `validate_one_dataset` | `dataset: "{{input}}"` passes one name to the notebook. |
| `quality_and_silver` | Now waits for `validate_datasets`. |
| `has_rejects` | `condition_task` compares the reject count with zero after finalization. |
| `quarantine_report` | `outcome: "true"` runs the report only when the condition is true. |
| `record_failure` | Includes the two new core validation tasks in its dependencies. |


**Before continuing:** complete all five updates. If a block says the baseline does not match, stop and check your files. Do not run a successful update twice.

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

The failure handler still covers all main processing tasks, including the selector and For Each. The report runs **after** `finalize` saves the batch progress (watermark). If reporting fails, the job may show a failure, but already committed data stays committed. Check or repair the report before starting the next batch, because it reads the current quarantine table.

### Step 5 — Deploy the updated job

**Concept: Validate vs deploy vs run.**

| Command | What it does |
|---|---|
| `bundle validate` | Checks our local bundle configuration. |
| `bundle deploy` | Uploads code and updates the job settings in the workspace. |
| `bundle run` | Starts the already deployed job. |

**Git Bash — confirm the environment again before deploying.** If you opened a new terminal, this also restores the variables. If you chose a different fresh prefix in Step 2A, use it here too.

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_21
export PREFIX=ecomsphere17_s21
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
echo "$BUNDLE_VARS"
```

**Expected:** `catalog=cl_ex_21,prefix=ecomsphere17_s21`. Use `-p FREE` on every workspace command. Only deployment applies the new catalog and prefix to the job settings.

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

### Step 5A — Mandatory check: did Databricks receive the new settings?

```bash
echo "$BUNDLE_VARS"
databricks bundle summary -t dev -p FREE --var="$BUNDLE_VARS"
```

Open both job links. In **Jobs & Pipelines → job → Tasks**, select the task and look at its parameters. Check `setup`, the new tasks (including the nested notebook), and the reset job's `reset` task. These must agree with the local `resources/jobs.yml` after the bundle variables have been replaced.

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

**Stop if the catalog, prefix or tasks do not match.** Check the local files and 14 tests, set the variables again and redeploy with `-p FREE`. Then repeat this check. Never run or reset a job that still points to Session 20. If you chose another fresh prefix, the deployed values and every SQL query must use that prefix.

---

## 5. Scenario 2 — Runtime input and a valid Batch 1

### Step 6 — Reject an invalid batch before processing

Our sample data supports only Batch 1, 2 and 3. We will try Batch 4 to see whether the job rejects it before writing data.

**Concept: Parameter validation.** We check the input before doing any processing.

**Show the code:** `notebooks/ecomsphere/runtime.py` → `parse_batch()`; `notebooks/task.py` → `try: batch = parse_batch(...)`.

| Input | Meaning |
|---|---|
| `4` | Invalid batch number; rejected by `parse_batch()`. |
| `1` when Batch 2 is already committed | Valid number, but wrong sequence; rejected by `notebooks/ecomsphere/setup.py` → `Batch order violation`. |

The failure handler does not add an audit row for an invalid batch number.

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

A task value is a small result saved by Databricks so another task in the same job run can use it. The first task **publishes** the value (producer); another task **reads** it (consumer). Python publishes it using `dbutils.jobs.taskValues.set(key=..., value=...)`. The job YAML tells the consumer which value to read.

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

Each notebook task can have its own Python session. A normal Python variable in one notebook is not automatically available in the next. Databricks stores the task value for the run (JSON representation limit: 48 KiB per value).

| Task values | Delta tables |
|---|---|
| Small counts, flags, IDs, lists | Actual customer/order/event records |
| Used within a job run | Stored for future jobs and queries |
| `taskValues.set()` | SQL or Spark table writes |

**Show the code:** `notebooks/ecomsphere/runtime.py` → `select_datasets()` and `publish_reject_count()`; `resources/jobs.yml` → `for_each_task.inputs` and `condition_task.left`.

### Step 8 — Inspect the dataset array and the nested tasks (Batch 1 run)

Our metadata table lists seven required datasets. We select only three for this read-only check to save time. All seven are still ingested. Open `notebooks/ecomsphere/runtime.py` → `SAMPLE` and `select_datasets()` to see how the three are chosen.

```sql
SELECT source_object, source_type, is_active
FROM cl_ex_21.ecomsphere17_s21_meta.pipeline_config
ORDER BY source_object;
```

**Expected:** seven active rows: `customer`, `order_event_log`, `order_item`, `orders`, `payment`, `product_variant`, `shipment`.

In the Batch 1 run graph, click `select_datasets` and inspect its notebook output and task values. Open `notebooks/ecomsphere/runtime.py` → `select_datasets()` and show this line:

```python
c.dbutils.jobs.taskValues.set(key='datasets', value=selected)
```

**Expected output:**

```text
Selected datasets: ['customer', 'order_event_log', 'orders']
```

Databricks reads the saved list as an array. `{{input}}` means one item from the array (for example `customer`), not the whole list.

### Concept 6 — For Each: one task definition, many executions

**Open:** `resources/jobs.yml` → `validate_datasets` → `for_each_task`. Compare this configuration with the list produced by `select_datasets`.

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

**Concurrency:** `concurrency: 2` means at most two loop iterations can run at once. It does not promise that both will start at the same time. `max_concurrent_runs: 1` (also in `resources/jobs.yml`) limits the whole job to one run at a time.

Select `validate_datasets` in the run graph and open each iteration to see its notebook output.

**Follow one value in the code:**

| File | Search for | Example value |
|---|---|---|
| `resources/jobs.yml` | `dataset: "{{input}}"` | `customer` |
| `notebooks/runtime_task.py` | `dbutils.widgets.get('dataset')` | `customer` |
| `notebooks/ecomsphere/runtime.py` | `validate_dataset()` | Reads `bronze_customer`, returns count `2` |

The check requires a nonempty Bronze table for these sample datasets. A real incremental pipeline can correctly have zero new rows.

| Iteration input | Batch 1 expected log |
|---|---|
| `customer` | `customer: Bronze rows=2` |
| `order_event_log` | `order_event_log: Bronze rows=1` |
| `orders` | `orders: Bronze rows=2` |

With concurrency 2, a third iteration can start when a slot is free. The exact order and overlap may vary. Silver waits for the entire `validate_datasets` parent task, not just one iteration. If an iteration fails, the parent fails and Silver is blocked.

| Python loop | Databricks For Each |
|---|---|
| One task controls iteration | Job service controls iteration |
| Custom per-dataset logs | Separate nested task run details |
| Concurrency implemented in code | Concurrency configured in YAML |

Our loop only reads data. We avoid parallel writes to the shared `load_control` table, which could cause write conflicts.

### Concept 7 — Pass an integer between tasks and make a decision

```mermaid
flowchart LR
 A[Silver counts current rejects] --> B[Publish reject_count]
 B -. value .-> C{has_rejects > 0?}
 D[Finalize succeeds] --> C
 C -- true --> E[Report receives reject_count]
 C -- false --> F[Report excluded]
```

Silver creates the count. `has_rejects` uses it to make a decision. If true, `quarantine_report` receives the same count as a notebook parameter. The condition waits for both Silver and `finalize`. The report reads the actual rejected records from Delta and checks that its summary matches the passed count.

**Show how the count moves:**

| File | Search for | Role |
|---|---|---|
| `notebooks/task.py` | `publish_reject_count(c)` | Calls the publisher after Silver finishes. |
| `notebooks/ecomsphere/runtime.py` | `def publish_reject_count` | Counts rows and saves `reject_count`. |
| `resources/jobs.yml` | `task_key: has_rejects` | Reads the count for If/Else. |
| `resources/jobs.yml` | `task_key: quarantine_report` | Passes the count as a task parameter. |
| `notebooks/runtime_task.py` | `report_rejects(c, int(` | Reads the count from the widget and calls the report. |
| `notebooks/ecomsphere/runtime.py` | `def report_rejects` | Groups actual rows and checks the total. |

### Step 9 — Inspect the reject-count task value and the false branch

Open `quality_and_silver` output. In `notebooks/ecomsphere/runtime.py` → `publish_reject_count()`, show these lines that run after Silver writes the quarantine table:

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

**Open:** `resources/jobs.yml`. Search for `run_if: ALL_SUCCESS`, `run_if: AT_LEAST_ONE_FAILED`, and `task_key: has_rejects` to compare them.

| Feature | Run If | If/Else |
|---|---|---|
| Evaluates | Upstream execution statuses | Values and expressions |
| EcomSphere example | `ALL_SUCCESS` before Silver; `AT_LEAST_ONE_FAILED` for core failure handler | `reject_count > 0` |
| False or unmet condition | Task does not run | Non-selected branch does not run |
| Purpose | Dependency and failure control | Business-driven branching |

The `quarantine_report` task depends on `has_rejects` with `outcome: "true"`. Batch 1 skips the report; Batch 2 runs it. Skipped because a condition is false does not mean failed. The main pipeline saves its progress first, so a later reporting failure does not undo the watermark update.

### Step 10 — Run the next batch and observe a true condition

**Before:** Batch 1 succeeded and committed. Run Batch 2 only after it completes; do not overlap batches.

```bash
databricks bundle run -t dev -p FREE --var="$BUNDLE_VARS" \
  --params batch=2,demo_fail=NO ecomsphere_pipeline
```

Open the new run. The For Each still executes three iterations; Silver publishes `reject_count=2`. Gold, reconciliation and finalize succeed because the two quarantine records are expected business rejects, not pipeline failures.

In `resources/jobs.yml` → `has_rejects.condition_task`, show how the count is compared with zero. `GREATER_THAN` compares numbers; `EQUAL_TO` and `NOT_EQUAL` compare strings.

```yaml
condition_task:
  left: "{{tasks.quality_and_silver.values.reject_count}}"
  op: GREATER_THAN
  right: "0"
```

The report runs because `outcome: "true"` is satisfied. Open `quarantine_report` in the run graph and inspect its output. In `notebooks/runtime_task.py` → `stage == 'report'`, show how the notebook reads `reject_count`; `runtime.py` → `report_rejects()` prints counts by source and rule, not raw records.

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

The report tells us what was rejected. It does not fix or delete rejected records. The existing Silver quality rules and reconciliation checks still decide which records reach Gold and whether the batch can finish.

---

## 8. Scenario 5 — Verify recovery and compare runs

### Step 12 — Run Batch 3

**Before:** Batch 2 succeeded and saved its progress. The source simulator corrects the rejected order in Batch 3. See `notebooks/ecomsphere/simulate.py` and the batch fixtures in `notebooks/ecomsphere/fixtures.py`.

```bash
databricks bundle run -t dev -p FREE --var="$BUNDLE_VARS" \
  --params batch=3,demo_fail=NO ecomsphere_pipeline
```

**Expected:** three validation iterations succeed, Silver saves `reject_count=0`, Gold and finalize succeed, and the report is skipped again. The actual number of rejects decides the path; the job does not use a hardcoded Batch 3 condition.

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

If Free Edition quotas limit execution, finish Batches 1 and 2 first to see both condition outcomes. Run Batch 3 later in the same namespace after Batch 2 succeeds. Do not skip a batch.

---

## 9. Retain the validated application

### Step 13 — Commit and open a PR

After the job runs and SQL results match the expected outputs, commit only the application changes. Do not commit local bundle state, credentials or data. The existing CI checks Python code; it does not deploy Databricks jobs or test real task values.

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

After the PR is merged and all 14 tests pass on clean `main`, create the baseline ZIP for Session 22. It contains the committed files, not Git history, local untracked bundle files or Databricks data. Check that tracked files contain no credentials before sharing.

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
| Baseline still has eight tests | Finish merging Session 20. Do not apply this update to Session 19. |
| New terminal / empty `BUNDLE_VARS` | Repeat Step 2B or Step 5 environment block; confirm catalog, prefix and `-p FREE`. |
| Code already updated and 14 tests pass | Do not repeat Step 3. Confirm all five files, deploy and check Step 5A before running. |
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
