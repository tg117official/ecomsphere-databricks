# Session 29 — End-to-End Data Engineering Project Walkthrough & Interview Preparation

**EcomSphere · Final project review · Student guide**

Learn how to explain EcomSphere in a technical interview. Connect each answer to the actual code, job configuration and data. By the end, you should be able to explain the design, show how it works, and describe how to recover from a failure.

> **Starting point:** Release `v1` is deployed. This lesson uses the recorded results of six runs from 28 December 2026. Review the existing results without redeploying, resetting or rerunning the pipeline. The SQL queries are read-only. If you use your own catalog or job, its run IDs and times may differ.

## Learning path

| Section | Question you will answer |
|---|---|
| [1. Project architecture](#1-project-architecture) | How does the application work end to end? |
| [2. Delivery and CI/CD](#2-delivery-and-cicd) | How does tested code reach the release environment? |
| [3. Orchestration and application design](#3-orchestration-and-application-design) | How do tasks, parameters and modules work together? |
| [4. Incremental ingestion](#4-incremental-ingestion) | How do we load changes safely without duplicates? |
| [5. Data quality and modeling](#5-data-quality-and-modeling) | How do source records become trusted sales figures? |
| [6. Production operations and troubleshooting](#6-production-operations-and-troubleshooting) | How do we recover from a failure? |
| [7. Project interview summary](#7-project-interview-summary) | How can you explain EcomSphere in an interview? |

**How to study:** read the interview question, understand the answer, explore the code or configuration, then compare the recorded results. Expand the **Reference** sections for detailed configuration and additional SQL checks.

## Where to explore the application

Use these locations to explore the recorded application. If you do not have access to the private lab repository or workspace, use your own deployed EcomSphere copy or study the recorded results below. Substitute your own catalog and schema names only if you run the queries in a different deployment.

| Window | Location |
|---|---|
| Code editor | `D:\TG117\Work\s29-deepdive` |
| GitHub | Private repo `tg117-s29-deepdive-rehearsal` → **Actions** |
| Databricks Jobs | **Jobs & Pipelines** → `[s29-prod …] ecomsphere-session17-pipeline` |
| Databricks SQL Editor | Catalog `cl_ex_29` |

Unity Catalog organizes data as **catalog → schema → table**. A volume is a managed place for files. Use the catalog and schema names from your deployment if they differ from the recorded lab.

---

## 1. Project architecture

> **Interview question:** Can you explain your end-to-end data engineering project?

### In simple words

EcomSphere simulates an online shop. Customers place orders, make payments and receive shipments. The shop also records events, such as changes to an order.

Managers need trusted sales figures. Our pipeline processes the source records, checks their quality, keeps the necessary history and prepares business-ready tables.

### The end-to-end design

```mermaid
flowchart LR
    R["Relational source"] --> B["Bronze: source versions"]
    J["JSON event files"] --> B
    B --> D{"Quality checks"}
    D -->|Valid| S["Silver: trusted data"]
    D -->|Invalid| Q["Quarantine: rejected data"]
    S --> G["Gold: business models"]
    G --> M["Sales report"]
```

| Layer | Responsibility |
|---|---|
| Bronze | Preserve the source values and ingestion history. |
| Silver | Clean, deduplicate, validate and combine records. |
| Gold | Prepare dimensions, facts and business summaries. |
| Quarantine | Retain invalid records and the reasons for rejection. |
| Meta | Store the configuration and track processing progress. |
| Governance | Record the result of each job run. |

**Result after six runs:** 2 trusted customers, 3 customer dimension versions and 4 trusted sales lines.

<details>
<summary><b>Reference — Complete row counts and validation query</b></summary>

**Row counts after the six runs:**

| Layer | Table | Rows |
|---|---|---:|
| Bronze | `bronze_customer` | 5 |
| Bronze | `bronze_orders` | 8 |
| Bronze | `bronze_order_item` | 8 |
| Bronze | `bronze_order_event_log` | 3 |
| Silver | `silver_customer_profile` | 2 |
| Silver | `silver_order_line` | 4 |
| Gold | `dim_customer` | 3 |
| Gold | `fact_sales_order_item` | 4 |

```sql
SELECT 'bronze_customer' AS table_name, count(*) AS row_count FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_customer
UNION ALL SELECT 'bronze_orders', count(*) FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_orders
UNION ALL SELECT 'bronze_order_item', count(*) FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_order_item
UNION ALL SELECT 'bronze_order_event_log', count(*) FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_order_event_log
UNION ALL SELECT 'silver_customer_profile', count(*) FROM cl_ex_29.ecomsphere17_s29_silver.silver_customer_profile
UNION ALL SELECT 'silver_order_line', count(*) FROM cl_ex_29.ecomsphere17_s29_silver.silver_order_line
UNION ALL SELECT 'dim_customer', count(*) FROM cl_ex_29.ecomsphere17_s29_gold.dim_customer
UNION ALL SELECT 'fact_sales_order_item', count(*) FROM cl_ex_29.ecomsphere17_s29_gold.fact_sales_order_item;
```

</details>

**Scope of this lab:** six simulated relational datasets and one JSON order-event feed. The larger EcomSphere design includes additional tables and rules. This implementation covers the selected datasets and rules used in the exercise.

| Term | Simple meaning |
|---|---|
| Pipeline | A series of steps that move and transform data. |
| Job | A Databricks resource that runs and coordinates those steps. |
| Task | One step within a job, such as ingestion or quality checks. |
| Run ID | The unique ID of a particular job execution. |
| Delta table | A table format that records changes in a transaction log, supports reliable table writes and keeps version history. |
| Batch | A fixed group of test changes in this lab. In a real scheduled pipeline, new data is discovered through source watermarks or file checkpoints. |

### Evidence: the six prepared runs

| Run | Batch | Outcome | Gold revenue |
|---:|---:|---|---:|
| 1 | 1 | Success: initial load | 220.00 |
| 2 | 2 | Failed: reconciliation | 330.00 |
| 3 | 3 | Failed: unfinished Batch 2 | 330.00 |
| 4 | 2 | Success: recovery, 2 rejects | 330.00 |
| 5 | 3 | Success: corrected order | 440.00 |
| 6 | 3 | Success: safe repeat | 440.00 |

<details>
<summary><b>Reference — Actual run IDs, start times and durations (IST)</b></summary>

| Run | Databricks run ID | Started (IST) | Took | Input | Result | Gold revenue |
|---:|---|---|---|---|---|---:|
| 1 | `271472564743308` | 18:03 | 9 min | Batch 1 | Success: first load | 220.00 |
| 2 | `255005564793671` | 18:12 | 10 min | Batch 2, `demo_fail=YES` | Failed at reconciliation | 330.00 |
| 3 | `302128944439592` | 18:22 | 1.5 min | Batch 3 | Failed at setup: unfinished Batch 2 | 330.00 |
| 4 | `482551258872874` | 18:24 | 9 min | Batch 2 | Success: recovery, two rejects | 330.00 |
| 5 | `866990916838523` | 18:33 | 9 min | Batch 3 | Success: corrected order | 440.00 |
| 6 | `784463421579888` | 18:41 | 9 min | Batch 3 again | Success: no duplicate sales | 440.00 |

</details>

"Run 1" to "Run 6" are the demonstration order. The long number is the Databricks run ID, which appears in the control tables.

<details>
<summary><b>Reference — Verify the six run outcomes</b></summary>

**Validation query: what did the six runs record?**

```sql
SELECT pipeline_run_id, batch, status, revenue
FROM cl_ex_29.ecomsphere17_s29_governance.pipeline_run_audit ORDER BY start_time;
```

Result: six rows, four `SUCCESS` and two `FAILED`.

</details>

| Batch | Change in the source |
|---|---|
| 1 | Customers `C001`, `C002`; orders `O001`, `O002`, each with a sales line of 110.00. |
| 2 | `C001` changes email; valid order `O003`; order `O004` has an incorrect total of 999 instead of 110. |
| 3 | Corrects order `O004` to 110. |

We will use the same records and runs throughout the session.

---

## 2. Delivery and CI/CD

> **Interview question:** How does a code change reach your production environment?

### In simple words

We keep code in GitHub. Automated tests check the code. A separate validation workflow deploys the selected commit to Test and checks its real output. Only a commit that passed Test is eligible for release.

Deployment installs the code and job definitions. It does **not** automatically mean that the job has processed data.

```mermaid
flowchart LR
    PR["Pull request"] --> CI["CI: unit tests"]
    CI -->|After review and merge| C["Commit on main"]
    C --> V["Deploy and run on Test"]
    V --> D{"Validation passed?"}
    D -->|No| N["Release refused"]
    D -->|Yes| R["Release tag v1"]
    R --> P["Deploy released job"]
```

The PR path above describes the development workflow. The release gate in this lab checks the Test validation status of the chosen commit; Branch protection and mandatory PR approval are not established by this exercise.

### Understand the terms

| Term | Meaning in EcomSphere |
|---|---|
| Commit | A saved version of the repository. |
| SHA | The unique identifier of a Git commit. |
| Tag | A name, such as `v1`, pointing to a particular commit. Keep release tags fixed. |
| CI (Continuous Integration) | Automatically test changes, for example when a pull request is opened or updated. |
| CD (Continuous Delivery/Deployment) | Make tested code ready for release or automate its deployment. In this lab, someone starts the release workflow; the deployment is then automated. |
| Runner | The temporary machine on which GitHub Actions executes a workflow. |
| Bundle | Code and configuration that together describe the Databricks application. |
| Target | A named deployment configuration, such as Test or the release environment. Dependencies and business logic can stay the same while environment settings change. |

### Explore the implementation

**A. Bundle configuration — open `code/databricks.yml` and `code/resources/jobs.yml`.**

| Configuration | Meaning |
|---|---|
| `bundle` | Application identity and deployment engine. |
| `include: resources/*.yml` | Loads the resource definitions, including the pipeline and reset jobs. |
| `variables` | Values that can be supplied for different deployments. |
| `targets` | Groups of environment-specific values. |

| Target | Catalog | Purpose |
|---|---|---|
| `s29_test` | `cl_ex_29_test` | Validate a commit using isolated test data. |
| `s29_prod` | `cl_ex_29` | Install the approved release for this demo. |
| `s27_secure` | `cl_ex_27` | Earlier service-principal demo; not deployed in this session. |

Follow one variable from configuration to code:

```text
databricks.yml   target s29_prod: catalog = cl_ex_29
jobs.yml         base_parameters.catalog = ${var.catalog}
task.py          reads the catalog widget
context.py       builds the qualified table name
                 cl_ex_29.ecomsphere17_s29_silver.silver_order_line
```

**Bundle name:** `ecomsphere-session17`. **Job keys in `jobs.yml`:** `ecomsphere_pipeline` (the pipeline) and `ecomsphere_reset` (the reset).

<details>
<summary><b>Reference — Complete bundle variables and target values</b></summary>

**Bundle variables** (declared under `variables` in `databricks.yml`, used as `${var.name}`):

| Variable | Default | Value in `s29_test` | Value in `s29_prod` | Purpose |
|---|---|---|---|---|
| `catalog` | none | `cl_ex_29_test` | `cl_ex_29` | Catalog for the tables |
| `prefix` | `ecomsphere17_dev` | `ecomsphere17_s29_test` | `ecomsphere17_s29` | Start of every schema name |
| `release_sha` | `local-check` | Given by `S29 Validate` | Given by `S29 Release` | Commit that was deployed |
| `duration_warning_seconds` | 1800 | 1800 | 1800 | Long-run warning limit |
| `runner_id` | `not-set` | Not used | Not used | Service principal for `s27_secure` |

</details>

A **bundle variable** is filled in at deployment. A task’s **base parameters** pass the resolved settings to its notebook. A **widget** is how the notebook receives those parameter values. The `stage` value tells the entry point which processing function to call. A job **tag** is a label attached to the job, such as the release SHA; it is different from a Git tag.

**B. GitHub workflows — open `.github/workflows/`.**

| File | Trigger | Main responsibility |
|---|---|---|
| `s29-ci.yml` | Pull request | Run 14 unit tests without connecting to Databricks. |
| `s29-validate.yml` | Manual, with commit ID | Test, deploy to Test, execute the job, compare output with expected values. |
| `s29-release.yml` | Manual, with tag | Require successful Test validation, run tests and deploy the selected commit. |

A **unit test** checks a small part of application logic. **Test validation** checks the actual stored results after the application runs. Both are useful: a program can pass its local unit tests but still fail when it runs against real tables. `scripts/s29_check.py` is the separate script that compares the expected business numbers with the results.

A **commit status** is a result attached to a particular Git commit. This lab uses the context name `release-validation` with a success or failure result.

**C. Identity and access — GitHub Settings → Secrets and variables → Actions.**

<details>
<summary><b>Reference — GitHub variables, secrets and workflow inputs</b></summary>

**Names used by the workflows:**

| Kind | Name in GitHub | Name inside the workflow | Purpose |
|---|---|---|---|
| Repository variable | `DATABRICKS_HOST` | `DATABRICKS_HOST` | Workspace address |
| Repository variable | `S29_EXPECTED_USER` | `EXPECTED_USER` | The identity the deploy must run as |
| Repository secret | `DATABRICKS_TOKEN` | `DATABRICKS_TOKEN` | Sign-in token |
| Workflow setting | — | `DATABRICKS_AUTH_TYPE=pat` | Sign in with a token |
| Workflow input | `commit_id` (`S29 Validate`) | `COMMIT_ID` | Commit to check |
| Workflow input | `tag` (`S29 Release`) | `TAG` | Tag to release |

</details>

The workflows use separate `concurrency` groups, `s29-test` and `s29-prod`. Overlapping workflow deployments in each group are controlled. This does not block unrelated manual deployments.

- **Authentication:** proves who is connecting. The lab runner uses a Databricks token stored as a GitHub secret. A secret is a protected credential, not a normal configuration variable. Never reveal its value.
- **Authorization:** decides what that identity can do.
- **Service principal:** an identity for an application rather than an individual. The `s27_secure` target demonstrates `run_as`, which controls the identity under which a job executes.
- **Least privilege:** give an identity only the access it needs. Job permissions control who can run/manage a job; Unity Catalog grants control data access.

> `s29_prod` is a development-mode teaching target, not a real production workspace. The current lab uses its configured user identity. In a production design, use appropriately isolated environments, non-human identities and controlled access.

### Verify the result

1. In GitHub, open **Actions → S29 Validate → Check the numbers**. Compare expected and actual values: 2 orders, 2 lines, 220.00 revenue and 110.00 average.
2. In `s29-release.yml`, locate **Check the commit is on main and passed on Test**. This is the release gate.
3. In the Databricks job details, find the `release_sha` tag. It identifies the installed commit.

**What happened for release `v1` (commit `ef80454`):**

| Time (IST) | Event | Result |
|---|---|---|
| 17:56 | `S29 Validate` | Success, about 6 minutes |
| — | Commit status `release-validation` | `success`: "Numbers matched on Test" |
| 18:02 | `S29 Release` of `v1` | Success, about 30 seconds |

`S29 CI` has no run in this repository, because no pull request was opened.

**Validation query: the numbers on Test**

```sql
SELECT total_orders, total_order_items, total_revenue, avg_order_value
FROM cl_ex_29_test.ecomsphere17_s29_test_gold.mart_daily_sales;
```

Result: 2, 2, 220.00, 110.00.

**Check your understanding:** Why are successful unit tests alone not enough? They do not prove that the deployed application can produce correct data in the target workspace.

---

## 3. Orchestration and application design

> **Interview question:** How have you designed your pipeline so that its steps can be configured, reused and controlled?

### In simple words

Our application separates **orchestration** from **business logic**. The Databricks job controls the order of tasks, parallel work, retries and decisions. The Python modules perform the actual processing.

The pipeline is **metadata-driven** because it reads dataset names, keys and load settings from a configuration table. The ingestion code uses that metadata instead of hardcoding every load setting into each task. This implementation supports predefined sources and business rules; adding new types may still require code changes.

### Explore the job graph

Open **Jobs & Pipelines → pipeline → Tasks**, and compare with `code/resources/jobs.yml`.

```mermaid
flowchart TD
    A["setup"] --> B["generate_sources"]
    B --> C["ingest_relational"]
    B --> D["ingest_files"]
    C --> E["select_datasets"]
    D --> E
    E --> F["validate_datasets (For each)"]
    F --> G["quality_and_silver"]
    G --> H["gold_modeling"]
    H --> I["reconciliation"]
    I --> J["finalize"]
    G -. reject_count .-> K{"has_rejects"}
    J --> K
    K -->|true| L["quarantine_report"]
    K -->|false| N["Report excluded"]
```

The separate `record_failure` task monitors its configured core-task dependencies, not just setup or finalize. "Report excluded" is not another task; it means the report is intentionally skipped.

| Task result | What it means |
|---|---|
| Succeeded | The task completed successfully. |
| Failed | The task ran and returned an error. |
| Upstream failed | A required earlier task failed, so this task could not run. |
| Excluded | The task did not need to run because its condition was not met. |

<details>
<summary><b>Reference — Task-level outcomes in Runs 2, 3 and 4</b></summary>

**Task results in the three kinds of run:**

| Task | Run 2 | Run 3 | Run 4 |
|---|---|---|---|
| `setup` | Succeeded | **Failed** | Succeeded |
| Ingestion to Gold | Succeeded | Upstream failed | Succeeded |
| `reconciliation` | **Failed**, 2 attempts | Upstream failed | Succeeded |
| `finalize` | Upstream failed | Upstream failed | Succeeded |
| `quarantine_report` | Upstream failed | Upstream failed | Succeeded |
| `record_failure` | Succeeded | Succeeded | Excluded |

</details>

| Task | Responsibility |
|---|---|
| `setup` | Create missing lab objects; verify ownership and batch order. |
| `generate_sources` | Simulate changes to the source tables and event files. |
| `ingest_relational`, `ingest_files` | Load the two source routes in parallel into Bronze. |
| `select_datasets`, `validate_datasets` | Select three names and check that Bronze contains rows for each. |
| `quality_and_silver` | Apply quality rules and prepare trusted data. |
| `gold_modeling` | Build customer history, sales facts and serving tables. |
| `reconciliation`, `finalize` | Check the output, then advance committed progress. |
| `has_rejects`, `quarantine_report` | Decide whether to produce a reject summary. |
| `record_failure` | Record a failed or committed-with-error core run. |

### How the orchestration works

| Term / configuration | Simple meaning | Where to find it |
|---|---|---|
| Job parameter | A value supplied at the start of a run. | `batch`, `demo_fail` |
| Dependency (`depends_on`) | A task waits for required upstream tasks. | Both ingestion tasks before selection |
| Parallel execution | Independent tasks can run at the same time. | Relational and file ingestion |
| Task value | A small value that one task publishes for another task in the same run. | Dataset names and `reject_count`; find the publishing logic in `runtime.py` and the task entry point |
| For each (`for_each_task`) | Run a nested task once per item in a list. | Three datasets: customer, order_event_log, orders; two at a time |
| If/else (`condition_task`) | Choose a path based on a condition. | `has_rejects`: count greater than zero |
| Retry (`max_retries`) | Automatically attempt a failed task again within the run. | Reconciliation has one configured retry |
| Run if | Controls when a dependent task is eligible to run. | `record_failure` on a failed core dependency |
| Concurrency and queue | This job allows one active run; extra runs wait. | Job settings |
| Schedule | A time-based trigger. | Paused for the lab |
| Notification | A message to alert someone about failures or long runs. | Job email settings |

The one-run setting protects this job against overlapping runs of itself. It does not prevent other jobs or users from writing to the same tables.

**Values in the deployed job:** schedule `0 0/30 * * * ?` (Asia/Kolkata, paused), emails on failure and on a run longer than 1800 seconds, reconciliation `max_retries: 1`.

**Run 3 observation:** `setup` shows two attempts although its configured `max_retries` is 0. The extra attempt is consistent with serverless automatic optimization/retry behavior. Reconciliation has `disable_auto_optimization: true` in this lab, in addition to its configured retry setting.

### From a job task to Python

```mermaid
flowchart LR
    T["Job task"] -->|stage + catalog + prefix + run ID| N["task.py"]
    N --> C["Context object"]
    C --> F["Selected Python function"]
    F --> D["Delta tables"]
```

A **context object** carries the shared settings needed by a function. In this app it carries the catalog, prefix, batch, run ID and helper functions that build table names. Each notebook task starts its own execution session. Tables preserve business data between tasks, and task values carry small orchestration outputs.

The job enters through `code/notebooks/task.py` or `code/notebooks/runtime_task.py`. The `stage` parameter selects the processing function in `code/notebooks/ecomsphere/`.

<details>
<summary><b>Reference — Complete Python module map</b></summary>

**Code map — paths are relative to the lab repository.**

| File | Responsibility |
|---|---|
| `code/notebooks/task.py` | Main entry point: read widgets and choose an action based on `stage`. |
| `code/notebooks/runtime_task.py` | Entry point for dataset selection, validation and reporting. |
| `code/notebooks/ecomsphere/context.py` | Shared settings and qualified table-name helpers. |
| `code/notebooks/ecomsphere/contracts.py` | Source names, columns, keys and schemas. |
| `code/notebooks/ecomsphere/fixtures.py` | Three simulated batches and known expected totals. |
| `code/notebooks/ecomsphere/setup.py` | Initialize and guard the lab. |
| `code/notebooks/ecomsphere/simulate.py` | Create source changes for the demo. |
| `code/notebooks/ecomsphere/ingestion.py` | Relational and file ingestion. |
| `code/notebooks/ecomsphere/runtime.py` | Select, validate and report. |
| `code/notebooks/ecomsphere/silver.py` | DQ checks and trusted tables. |
| `code/notebooks/ecomsphere/gold.py` | Dimensions, facts and reports. |
| `code/notebooks/ecomsphere/operations.py` | Reconcile, finalize, record failure and reset. |
| `code/tests/` | Local automated tests. |

</details>

### Configuration, parameters and task values

| Type | When it is used | Example |
|---|---|---|
| Bundle variable | Deployment | Which catalog the job uses |
| Job parameter | Start of a run | `batch=2`, `demo_fail=NO` |
| Task value | During a run | `reject_count` from Silver |

<details>
<summary><b>Reference — Full job parameter, widget, stage and task-value mappings</b></summary>

**Job parameters** (set for each run):

| Parameter | Default | Job | Purpose |
|---|---|---|---|
| `batch` | `1` | Pipeline | Which test batch to process: 1, 2 or 3 |
| `demo_fail` | `NO` | Pipeline | `YES` makes reconciliation fail |
| `confirmation` | `NO` | Reset | Must be `RESET_<prefix>` before anything is dropped |

**Widgets** (the names a notebook reads with `dbutils.widgets.get`):

| Widget | Filled by | Read by |
|---|---|---|
| `stage` | Task base parameter | `task.py`, `runtime_task.py` |
| `catalog` | Base parameter `${var.catalog}` | `task.py`, `runtime_task.py` |
| `prefix` | Base parameter `${var.prefix}` | `task.py`, `runtime_task.py` |
| `run_id` | Base parameter `{{job.run_id}}` | `task.py`, `runtime_task.py` |
| `module_path` | Base parameter `${workspace.file_path}/notebooks` | `task.py`, `runtime_task.py` |
| `batch` | Job parameter | `task.py`, `runtime_task.py` |
| `demo_fail` | Job parameter | `task.py` |
| `confirmation` | Job parameter of the reset job | `task.py` |
| `dataset` | Base parameter `{{input}}` in the For each task | `runtime_task.py` |
| `reject_count` | Base parameter `{{tasks.quality_and_silver.values.reject_count}}` | `runtime_task.py` |

**Value of `stage` for each task:**

| Task | `stage` | Notebook | Function |
|---|---|---|---|
| `setup` | `setup` | `task.py` | `setup` |
| `generate_sources` | `simulate` | `task.py` | `generate_sources` |
| `ingest_relational` | `ingest_relational` | `task.py` | `ingest` (DELTA) |
| `ingest_files` | `ingest_files` | `task.py` | `ingest` (JSON) |
| `select_datasets` | `select` | `runtime_task.py` | `select_datasets` |
| `validate_one_dataset` (inside `validate_datasets`) | `validate` | `runtime_task.py` | `validate_dataset` |
| `quality_and_silver` | `silver` | `task.py` | `process_silver`, then `publish_reject_count` |
| `gold_modeling` | `gold` | `task.py` | `model_gold` |
| `reconciliation` | `reconcile` | `task.py` | `reconcile` |
| `finalize` | `finalize` | `task.py` | `finalize` |
| `quarantine_report` | `report` | `runtime_task.py` | `report_rejects` |
| `record_failure` | `failure` | `task.py` | `record_failure` |
| `reset` (reset job) | `reset` | `task.py` | `reset` |

`has_rejects` is a condition task, so it has no notebook and no `stage`.

**Task values** (passed between tasks in one run):

| Task value | Set by | Used by |
|---|---|---|
| `datasets` | `select_datasets` | `validate_datasets`, as `{{tasks.select_datasets.values.datasets}}` |
| `reject_count` | `quality_and_silver` | `has_rejects` and `quarantine_report` |

</details>

### Verify the result

Open **Run 4 → validate_datasets**. Each nested iteration has a row count in its output:

| Iteration | Line printed in Run 4 |
|---|---|
| `customer` | `customer: Bronze rows=4` |
| `order_event_log` | `order_event_log: Bronze rows=2` |
| `orders` | `orders: Bronze rows=6` |

Compare the reject branch in Run 4 and Run 5:

| Run | Reject count | Report task |
|---|---:|---|
| 4 | 2 | Runs |
| 5 | 0 | Excluded |

**Check your understanding:** Does successful dataset validation prove the records are correct? No. It only checks that the selected Bronze tables contain rows. Business rules run separately in Silver.

---

## 4. Incremental ingestion

> **Interview question:** How do you process only new or modified data without creating duplicates?

### In simple words

We load relational changes using query-based CDC and a stored watermark. We load event files using Auto Loader and its checkpoint. The pipeline keeps the source values in Bronze and prevents the same logical change from being inserted twice during a retry or replay.

| Term | Simple meaning |
|---|---|
| CDC (Change Data Capture) | Identify records that were inserted, updated or deleted. Our query-based approach reads changed records by timestamp and handles represented soft deletes. It does not capture every intermediate update like a transaction-log CDC system can. |
| Business key | The source identifier for a record, such as `order_id`. |
| Sequence column | A field such as `updated_at` that helps decide which record version is newer. |
| Watermark | The stored position from which the next relational extraction continues. |
| Overlap window | Read some already-covered time again to catch late changes. This lab uses 30 minutes. |
| Hash | A fingerprint made from record values, used to help detect repeated versions. |
| Lineage | Information about where a row came from, such as its source, file or ingestion run. |
| MERGE | Compare source rows with target rows, then apply the specified insert/update actions. |
| Auto Loader | Databricks file ingestion that discovers new files. |
| Checkpoint | Durable file-processing progress used by the streaming query to resume. |
| Idempotency | Repeating an operation has no additional unwanted business effect. |

### Explore the implementation

Open `code/notebooks/ecomsphere/setup.py`, `simulate.py` and `ingestion.py`.

Setup creates missing lab schemas, tables and volumes, records the lab ownership marker, initializes configuration and watermarks, checks the permitted batch, marks it pending, and records a running audit entry. It does not reset existing data. The reset job is not needed for this read-only review.

The source tables are simulated using Delta. They represent what a current-state relational source would expose. The JSON files represent a separate file source.

```mermaid
flowchart LR
    W["Read committed watermark"] --> O["Start 30 min earlier"]
    O --> X["Read changes up to batch limit"]
    X --> H["Add key, batch, hash and lineage"]
    H --> M["Insert-only MERGE"]
    M --> B["Bronze"]
    F["New JSON files"] --> A["Auto Loader"]
    A --> B
    A -. progress .-> C["Checkpoint"]
```

Bronze keeps the versions the pipeline actually observes, including overlapping batch observations; it does not clean raw business fields. The relational merge avoids an extra insert for an already-recorded key, batch and fingerprint. The file checkpoint prevents normal reprocessing of files already tracked by that stream; if the checkpoint is reset, replay behavior changes.

**Metadata objects — inspect in Catalog Explorer under `cl_ex_29`:**

| Object | Question it answers |
|---|---|
| `meta.lab_owner` | Does this namespace belong to our lab? |
| `meta.pipeline_config` | Which datasets, keys and load types are configured? |
| `meta.cdc_watermark` | What is the current committed relational processing position? |
| `meta.load_control` | What did each load read and write? |
| `source.landing` volume | Where do source event files land? |
| `source.checkpoints` volume | Where does file-processing progress persist? |

The tables are under schemas named `ecomsphere17_s29_meta`, `ecomsphere17_s29_source`, etc.

<details>
<summary><b>Reference — Ownership marker and dataset configuration</b></summary>

```sql
SELECT owner_marker FROM cl_ex_29.ecomsphere17_s29_meta.lab_owner;
```

Recorded result: `TG117_ECOMSPHERE_SESSION17_V3`. The reset logic also checks this marker.

```sql
SELECT source_object, source_type, target_object, load_type, business_key, sequence_column, is_active
FROM cl_ex_29.ecomsphere17_s29_meta.pipeline_config ORDER BY source_object;
```

Recorded result: seven rows (six DELTA and one JSON). `business_key` identifies a record; `sequence_column` identifies recency. All seven must be active for this integrated exercise.

| Dataset | Type | Business key | Sequence column |
|---|---|---|---|
| `customer` | DELTA | `customer_id` | `updated_at` |
| `orders` | DELTA | `order_id` | `updated_at` |
| `order_item` | DELTA | `order_item_id` | `updated_at` |
| `payment` | DELTA | `payment_id` | `updated_at` |
| `shipment` | DELTA | `shipment_id` | `updated_at` |
| `product_variant` | DELTA | `product_variant_id` | `updated_at` |
| `order_event_log` | JSON | `event_id` | `event_timestamp` |

</details>

### Verify the result A — Watermarks

```sql
SELECT source_object, last_watermark_ts_utc, overlap_minutes, last_committed_batch, pending_batch, last_successful_run_id
FROM cl_ex_29.ecomsphere17_s29_meta.cdc_watermark ORDER BY source_object;
```

Recorded result: six rows (one for each relational dataset).

| Field | State after Run 6 |
|---|---|
| `last_committed_batch` | 3 |
| `pending_batch` | Empty (NULL) |
| `last_watermark_ts_utc` | 2026-08-20 12:00 (a date inside the test data) |
| `last_successful_run_id` | `784463421579888` (Run 6) |
| `overlap_minutes` | 30 |

File ingestion tracks its own checkpoint instead of having a row in this relational watermark table. The lab does not atomically commit the checkpoint and all Delta tables together.

### Verify the result B — Read versus write

```sql
SELECT pipeline_run_id, dataset_name, lower_watermark_ts, upper_watermark_ts, records_read, records_written, status
FROM cl_ex_29.ecomsphere17_s29_meta.load_control ORDER BY load_start_ts, dataset_name;
```

Recorded result: load records for Runs 1, 2, 4, 5 and 6, while Run 3 loaded nothing.

| Run | What happens |
|---|---|
| 2 | Batch 2 data was already ingested, even though the job later failed. |
| 4 | Replays Batch 2; previously inserted relational changes do not need another insert. |
| 6 | Replays Batch 3; no new logical Bronze changes are written. |

`records_read` can be greater than zero even when `records_written` is zero.

| Run | Relational rows read | Relational rows written |
|---:|---:|---:|
| 1 | 11 | 11 |
| 2 | 15 | 15 |
| 4 | 15 | 0 |
| 5 | 5 | 5 |
| 6 | 1 | 0 |

Run 4 proves replay safety: **15 rows read, 0 new rows written**.

<details>
<summary><b>Reference — Per-dataset counts, totals query and extraction windows</b></summary>

**Read / written per dataset:**

| Dataset | Run 1 | Run 2 (failed) | Run 4 | Run 5 | Run 6 |
|---|---|---|---|---|---|
| `customer` | 2 / 2 | 2 / 2 | 2 / 0 | 1 / 1 | 0 / 0 |
| `orders` | 2 / 2 | 4 / 4 | 4 / 0 | 2 / 2 | 1 / 0 |
| `order_item` | 2 / 2 | 4 / 4 | 4 / 0 | 2 / 2 | 0 / 0 |
| `payment` | 2 / 2 | 2 / 2 | 2 / 0 | 0 / 0 | 0 / 0 |
| `shipment` | 2 / 2 | 2 / 2 | 2 / 0 | 0 / 0 | 0 / 0 |
| `product_variant` | 1 / 1 | 1 / 1 | 1 / 0 | 0 / 0 | 0 / 0 |
| **Total** | **11 / 11** | **15 / 15** | **15 / 0** | **5 / 5** | **1 / 0** |

**Validation query: totals per run**

```sql
SELECT pipeline_run_id, sum(records_read) AS read_rows, sum(records_written) AS written_rows, max(status) AS status
FROM cl_ex_29.ecomsphere17_s29_meta.load_control GROUP BY pipeline_run_id ORDER BY min(load_start_ts);
```

**Where each load window started:**

| Run | From | To | Reason |
|---:|---|---|---|
| 1 | 1900-01-01 | 10:00 | No watermark yet |
| 2 | 09:30 | 11:10 | Watermark 10:00, minus 30 minutes |
| 4 | 09:30 | 11:10 | Run 2 failed, so the watermark had not moved |
| 5 | 10:40 | 12:00 | Watermark 11:10, minus 30 minutes |
| 6 | 11:30 | 12:00 | Watermark 12:00, minus 30 minutes |

</details>

### Verify the result C — Source history

```sql
SELECT customer_id, email, updated_at, cdc_run_id, pipeline_run_id
FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_customer ORDER BY customer_id, cdc_run_id;
```

Recorded result: five Bronze customer rows for two customers. These are observations across batches, not five distinct customers. `C001` changes email; raw spaces and capital letters remain in Bronze.

| Customer | `email` as stored | `cdc_run_id` | Loaded by |
|---|---|---|---|
| `C001` | `' ASHA@EXAMPLE.COM '` | `batch_001` | Run 1 |
| `C001` | `' ASHA.NEW@EXAMPLE.COM '` | `batch_002` | Run 2 |
| `C001` | `' ASHA.NEW@EXAMPLE.COM '` | `batch_003` | Run 5 |
| `C002` | `rohan@example.com` | `batch_001` | Run 1 |
| `C002` | `rohan@example.com` | `batch_002` | Run 2 |

<details>
<summary><b>Reference — File ingestion evidence</b></summary>

```sql
SELECT event_id, order_id, event_type, event_timestamp, _source_file
FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_order_event_log ORDER BY event_id;
```

Recorded result: `E001`, `E002`, `E003`, one event from each batch file, with source file lineage.

| Event | Order | Type |
|---|---|---|
| `E001` | `O001` | CREATED |
| `E002` | `O003` | CREATED |
| `E003` | `O004` | CORRECTED |

</details>

**Check your understanding:** Why repeat part of the extraction window if we already processed it? To reduce the chance of missing late changes. The insert-only merge protects against repeated observations within the logical batch. The overlap is a limited safety window, not a guarantee against all late arrivals.

---

## 5. Data quality and modeling

> **Interview question:** How do you make sure incorrect data does not reach the business report?

### In simple words

Silver checks the latest source version, rejects records that break important rules and prepares trusted business entities. Gold uses these trusted entities to build dimensions, facts and summaries with consistent business definitions.

### Explore the implementation — Silver

Open `code/notebooks/ecomsphere/silver.py` and `code/config/dq_rule_catalog.json`.

```mermaid
flowchart LR
    B["Bronze versions"] --> L["Select latest by key"]
    L --> D["Filter deletes"]
    D --> Q{"Business rules pass?"}
    Q -->|No| R["Quarantine + reasons"]
    Q -->|Yes| C["Standardize and join"]
    C --> S["Trusted Silver"]
```

Picking the latest version before checking the rules prevents a newer invalid record from silently falling back to an old valid one.

| Term | Simple meaning |
|---|---|
| Data quality (DQ) | Check whether the data can be trusted for a particular business purpose. |
| Deduplication | Choose the correct record when multiple versions or duplicate records exist. |
| Referential integrity | A record must refer to a valid related record; for example, an order line must belong to a trusted order. |
| Quarantine | Separate rejected records so they can be investigated and corrected. |
| Reconciliation | Compare values, counts and totals that should agree across related records or tables. |
| Grain | What exactly one row represents. |

The rule catalog lists 50 planned rules; this training code applies a selected subset. Examples:

| Code rule | Meaning |
|---|---|
| `MANDATORY_CUSTOMER`, `MANDATORY_ORDER`, `MANDATORY_ORDER_ITEM` | Required values must be present. |
| `ORDER_CUSTOMER_REFERENCE`, `ORDER_ITEM_ORDER_REFERENCE`, `ORDER_ITEM_VARIANT_REFERENCE` | Related customer, order and product/variant records must be valid. |
| `INVALID_ORDER_AMOUNT`, `INVALID_LINE_AMOUNT_OR_QUANTITY` | Required numbers must be valid. |
| `DQ36_ORDER_TOTAL`, `LINE_TOTAL` | Amounts must reconcile within 0.01. |
| `INVALID_EVENT`, `EVENT_ORDER_REFERENCE` | Event data and referenced orders must be valid. |

### Verify the result A — Why was order O004 rejected?

```sql
SELECT pipeline_run_id, batch, source_object, source_record_key, failed_rules
FROM cl_ex_29.ecomsphere17_s29_quarantine.reject_history ORDER BY detected_ts, source_object;
```

Recorded result: four history rows — two rejected records on each of Runs 2 and 4.

| Record | Rule | Reason |
|---|---|---|
| `O004` | `DQ36_ORDER_TOTAL` | 100 − 10 + 18 + 2 = 110, but the source sent 999. |
| `OI004` | `ORDER_ITEM_ORDER_REFERENCE` | The line itself is valid, but its order is rejected. |

Batch 3 corrects the order. There are then no current rejects, but the earlier reasons remain in history.

Bronze retains both the original total of 999.00 (Batch 2) and the corrected total of 110.00 (Batch 3).

<details>
<summary><b>Reference — Trace both Bronze versions of order O004</b></summary>

**Validation query: Bronze keeps both totals of `O004`**

```sql
SELECT order_id, grand_total_amount, updated_at, cdc_run_id
FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_orders WHERE order_id = 'O004' ORDER BY cdc_run_id;
```

| `grand_total_amount` | `cdc_run_id` | Loaded by |
|---:|---|---|
| 999.00 | `batch_002` | Run 2 |
| 110.00 | `batch_003` | Run 5 |

</details>

**Amount tolerance:** Order O002 is accepted because 110.01 differs from the calculated 110.00 by exactly 0.01, within the configured limit.

<details>
<summary><b>Reference — Amount tolerance of 0.01</b></summary>

**The 0.01 limit:** order `O002` has a total of 110.01 where 110.00 is calculated. It is accepted.

```sql
SELECT order_id, grand_total_amount,
  total_item_amount - total_discount_amount + total_tax_amount + total_shipping_amount AS calculated
FROM cl_ex_29.ecomsphere17_s29_source.orders ORDER BY order_id;
```

| Order | Stored | Calculated | Decision |
|---|---:|---:|---|
| `O001` | 110.00 | 110.00 | Accepted |
| `O002` | 110.01 | 110.00 | Accepted: difference is 0.01 |
| `O003` | 110.00 | 110.00 | Accepted |
| `O004` | 110.00 (999.00 in Batch 2) | 110.00 | Accepted after correction |

</details>

<details>
<summary><b>Reference — Current rejects and quality audit</b></summary>

```sql
SELECT source_object, source_record_key, failed_rules, raw_record_json
FROM cl_ex_29.ecomsphere17_s29_quarantine.current_rejects;
```

Recorded result: zero current rejects after Batch 3.

```sql
SELECT pipeline_run_id, table_name, total_records_checked, failed_records_count, passed_records_count, status
FROM cl_ex_29.ecomsphere17_s29_silver.silver_data_quality_audit ORDER BY run_timestamp, table_name;
```

Result: 20 rows, four for each run that reached Silver. Each cell shows checked / failed:

| Check | Run 1 | Run 2 | Run 4 | Run 5 | Run 6 |
|---|---|---|---|---|---|
| `customer` | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| `orders` | 2 / 0 | 4 / 1 | 4 / 1 | 4 / 0 | 4 / 0 |
| `order_item` | 2 / 0 | 4 / 1 | 4 / 1 | 4 / 0 | 4 / 0 |
| `order_event_log` | 1 / 0 | 2 / 0 | 2 / 0 | 3 / 0 | 3 / 0 |

</details>

### Protect the sales grain

One order can have multiple payments and multiple shipments. Joining them directly to an order line can multiply the line and inflate revenue.

```mermaid
flowchart LR
    O["O001: one line, 110"] --> A["Join 2 payments and 2 shipments"]
    A --> X["4 rows: 440 (wrong)"]
    O --> B["Select 1 payment and 1 shipment first"]
    B --> Y["1 row: 110 (correct)"]
```

Open the trusted write logic in `silver.py`. It chooses one payment and one shipment for each relevant order before joining to the line. This keeps exactly one row per order item.

**Compare A — Joining all payments and shipments (incorrect)**

```sql
SELECT count(*) AS joined_rows, sum(i.line_total_amount) AS revenue
FROM cl_ex_29.ecomsphere17_s29_source.order_item i
LEFT JOIN cl_ex_29.ecomsphere17_s29_source.payment p ON p.order_id = i.order_id
LEFT JOIN cl_ex_29.ecomsphere17_s29_source.shipment s ON s.order_id = i.order_id
WHERE i.order_id = 'O001';
```

Result: 4 rows, 440.00.

**Compare B — Querying the trusted Silver table (correct)**

```sql
SELECT count(*) AS silver_rows, sum(line_total_amount) AS revenue
FROM cl_ex_29.ecomsphere17_s29_silver.silver_order_line WHERE order_id = 'O001';
```

Result: 1 row, 110.00.

<details>
<summary><b>Reference — Verify the trusted sales grain</b></summary>

```sql
SELECT order_item_id, order_id, customer_id, payment_id, payment_status_code, shipment_id, line_total_amount
FROM cl_ex_29.ecomsphere17_s29_silver.silver_order_line ORDER BY order_item_id;
```

Recorded result: four lines of 110.00, with `O001` using `PAY002` and `S002`.

`O001` had `PAY001` (failed), `PAY002` (success), `S001` (created) and `S002` (shipped). The other orders have no payment or shipment in the test data, so those columns are empty.

</details>

### Explore the implementation — Gold

Open `code/notebooks/ecomsphere/gold.py`.

| Analytical model | One row represents | Why we use it |
|---|---|---|
| `dim_customer` | One customer version | Preserve historical customer attributes. |
| `fact_sales_order_item` | One order line | Store the canonical sales measures. |
| `ecommerce_sales_obt` | One enriched order line | Simplify wider reporting queries. |
| `mart_daily_sales` | One sales date | Provide ready-to-use daily totals. |

| Term | Meaning |
|---|---|
| Dimension | Describes an entity, such as a customer. |
| Fact | Records a measurable business event, such as one sale. |
| Star Schema | Connects facts to dimensions using keys. |
| Surrogate key | An artificial identifier for a specific dimension row, separate from the business key. |
| SCD Type 2 (Slowly Changing Dimension) | Preserves historical values by creating dimension versions with effective dates. |
| OBT (One Big Table) | Combines commonly used details into one wide table for simpler reporting. |
| Summary mart | Stores calculated business totals at a chosen level, such as one row per day. |

The Gold tables in this small lab are rebuilt with `CREATE OR REPLACE TABLE` during eligible runs. That is an implementation choice for the demo; larger production tables may need an incremental modeling strategy.

### Verify the result B — Customer history and historical fact joins

```sql
SELECT f.order_id, f.order_date, d.email, f.net_line_amount
FROM cl_ex_29.ecomsphere17_s29_gold.fact_sales_order_item f
JOIN cl_ex_29.ecomsphere17_s29_gold.dim_customer d ON f.customer_key = d.customer_key
ORDER BY f.order_id;
```

Recorded result: `O001` displays the old email and `O003` the new email. The fact points to the dimension version that was valid when the order was placed.

| Order | Email at order time | `net_line_amount` |
|---|---|---:|
| `O001` | `asha@example.com` | 110.00 |
| `O002` | `rohan@example.com` | 110.00 |
| `O003` | `asha.new@example.com` | 110.00 |
| `O004` | `asha.new@example.com` | 110.00 |

```mermaid
flowchart LR
    O1["O001: earlier order"] --> D1["C001: previous version"]
    O3["O003: later order"] --> D2["C001: current version"]
```

<details>
<summary><b>Reference — Inspect customer dimension versions</b></summary>

```sql
SELECT customer_id, email, effective_from_ts, effective_to_ts, is_current
FROM cl_ex_29.ecomsphere17_s29_gold.dim_customer ORDER BY customer_id, effective_from_ts;
```

Recorded result: three dimension rows (two for C001, one for C002). C001's previous version has an end time, and the new one is current.

| Customer | Email | From | To | Current |
|---|---|---|---|---|
| `C001` | `asha@example.com` | 10:00 | 11:00 | false |
| `C001` | `asha.new@example.com` | 11:00 | empty | true |
| `C002` | `rohan@example.com` | 10:00 | empty | true |

</details>

### Verify the result C — What does the business see?

```sql
SELECT sales_date, total_orders, total_order_items, total_revenue, avg_order_value
FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

Recorded sales mart after Run 6:

| Orders | Order items | Total revenue | Average order value |
|---:|---:|---:|---:|
| 4 | 4 | 440.00 | 110.00 |

Average order value = total revenue ÷ order count = 440 ÷ 4. OBT and the mart are derived from the same trusted sales fact so they reuse the business measure.

Silver, the sales fact, OBT and the daily mart each report **4 lines and 440.00 revenue**.

<details>
<summary><b>Reference — Reconcile the four analytical outputs</b></summary>

**Validation query: do all four outputs agree?**

```sql
SELECT 'silver_order_line' AS output, count(*) AS line_count, sum(line_total_amount) AS revenue FROM cl_ex_29.ecomsphere17_s29_silver.silver_order_line
UNION ALL SELECT 'fact_sales_order_item', count(*), sum(net_line_amount) FROM cl_ex_29.ecomsphere17_s29_gold.fact_sales_order_item
UNION ALL SELECT 'ecommerce_sales_obt', count(*), sum(net_line_amount) FROM cl_ex_29.ecomsphere17_s29_gold.ecommerce_sales_obt
UNION ALL SELECT 'mart_daily_sales', sum(total_order_items), sum(total_revenue) FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

Result: each of the four shows 4 lines and 440.00.

</details>

**Check your understanding:** Why not simply join all facts to the latest customer record? That would show new customer information even for earlier orders, losing the historical meaning of those sales.

---

## 6. Production operations and troubleshooting

> **Interview question:** What happens if your job fails after writing data to Gold?

### In simple words

The job can fail even though some earlier writes committed successfully. We need to identify which step failed, which data changed, and whether the processing watermark advanced.

Each Delta table write has its own transaction. A multi-task job is not automatically one transaction covering all tables. A failed reconciliation does not automatically undo a successful earlier Gold write.

### Explore the implementation

Open `code/notebooks/ecomsphere/operations.py`.

| Function / stage | Responsibility |
|---|---|
| Reconciliation | Check that counts and revenue agree across Silver, facts, OBT and mart; check dimension keys, current versions and the fixture-specific expected numbers. |
| Finalize | Recheck the metrics, advance all six relational watermarks in one update, and update load/audit status. |
| Record failure | Record a failed core run without advancing the watermark. If progress was already committed before a later failure, record `COMMITTED_WITH_ERROR` where the handler can do so. |

A **pipeline commit** here means the application has saved its new processing position. This is different from a Git commit, which records a version of the code. It is not a single transaction for all the pipeline tables. Reconciliation against fixed fixture totals is useful in the lab; in real production, checks must use appropriate source/control totals and business expectations instead.

```mermaid
flowchart TD
    W["Silver and Gold writes"] --> R{"Reconciliation passes?"}
    R -->|Yes| F["Finalize: advance watermark"]
    F --> S["Update audit status"]
    R -->|No| E["Record failure"]
    E --> P["Watermark stays at last committed batch"]
    P --> A["Retry the unfinished work"]
```

### Verify the result A — Audit and failed job runs

```sql
SELECT pipeline_run_id, batch, start_time, end_time, status, trusted_lines, revenue, rejects, error_message
FROM cl_ex_29.ecomsphere17_s29_governance.pipeline_run_audit ORDER BY start_time;
```

**Recorded result:** six audit rows — four `SUCCESS` and two `FAILED`. Failed runs have no finalized sales metrics.

<details>
<summary><b>Reference — Complete audit output with run IDs and UTC times</b></summary>

Audit results (times in the table are UTC; add 5:30 for IST):

| Run | Run ID | Batch | Start – end (UTC) | Status | Lines | Revenue | Rejects |
|---:|---|---:|---|---|---:|---:|---:|
| 1 | `271472564743308` | 1 | 12:34 – 12:42 | SUCCESS | 2 | 220.00 | 0 |
| 2 | `255005564793671` | 2 | 12:43 – 12:51 | FAILED | — | — | — |
| 3 | `302128944439592` | 3 | 12:53 – 12:53 | FAILED | — | — | — |
| 4 | `482551258872874` | 2 | 12:54 – 12:57 | SUCCESS | 3 | 330.00 | 2 |
| 5 | `866990916838523` | 3 | 13:03 – 13:11 | SUCCESS | 4 | 440.00 | 0 |
| 6 | `784463421579888` | 3 | 13:12 – 13:20 | SUCCESS | 4 | 440.00 | 0 |

</details>

Both failed rows have the message `Inspect failed task output in Jobs UI`.

The failed audit rows have no finalized metrics. This does not mean that Gold was unchanged. Use the actual `pipeline_run_id` to open the corresponding Databricks run. Check the failed task's output for the meaningful error.

| | Run 2 | Run 3 |
|---|---|---|
| Failed task | Reconciliation | Setup |
| Recorded error | `SESSION20_DEMO_FAILURE` | `Batch order violation: committed=1, pending=2, requested=3` |
| Cause | Intentional failure switch | Prior batch unfinished |
| Business tables changed? | Yes | No |
| Watermark advanced? | No | No |
| Recovery | Run Batch 2 without failure switch | Finish Batch 2 before processing Batch 3 |

Open Runs 2 and 3. Inspect the failed task, its error message and the downstream tasks that did not run. Run 3 still produces failure/audit evidence, but does not load business records.

### Verify the result B — Did the failed run change Gold?

```sql
DESCRIBE HISTORY cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

Recorded result: five rebuild versions, corresponding to Runs 1, 2, 4, 5 and 6. Run 3 stopped before modeling Gold.

| Version | Time (IST) | Written by |
|---:|---|---|
| 0 | 18:11 | Run 1 |
| 1 | 18:20 | Run 2, which failed |
| 2 | 18:27 | Run 4 |
| 3 | 18:41 | Run 5 |
| 4 | 18:50 | Run 6 |

A **Delta version** is a historical state of one table. **Time travel** reads a previous version without changing the current table.

In this lab, version 1 is the failed Run 2:

```sql
SELECT total_orders, total_revenue
FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales VERSION AS OF 1;
```

Result: 3 orders and 330.00, even though Run 2 failed. If you have a different table history, identify the relevant version in `DESCRIBE HISTORY` before using it in the time-travel query.

| Run | Gold revenue after run | Committed batch |
|---|---:|---:|
| 1 | 220.00 | 1 |
| 2 | 330.00 | 1 |
| 3 | 330.00 | 1 |
| 4 | 330.00 | 2 |
| 5 | 440.00 | 3 |
| 6 | 440.00 | 3 |

### How should a production team respond?

| Concept | Meaning |
|---|---|
| Monitoring | Observe runs, durations, freshness and quality metrics. |
| Logging | Keep messages and errors that help investigate a particular run. |
| Audit | Persist a structured record of run outcomes and processing evidence. |
| Retry | Automatically retry a task after failure, within the same run. |
| Repair or rerun | After fixing a problem, run the affected work again. Run 4 is a fresh rerun of Batch 2, not a Databricks Repair Run. |
| Rollback | Return code or data to an earlier known-good state. Redeploying old code by itself does not undo existing table writes. |
| Publication gate | Expose a new version to downstream consumers only after its checks pass. |

In this lab, replay and the watermark guard help recover the unfinished workload. In a production system that must keep bad intermediate data away from readers, write to an unpublished staging area and publish an approved version after checks, using an appropriate controlled publication design.

**Check your understanding:** Why was Run 3 refused? Batch 2 was still pending. Batch numbers are how the fixture demonstrates the guard; in a real system, a new run would continue from durable source progress and recovery state rather than relying on manual batch numbers.

---

## 7. Project interview summary

> **Interview question:** Can you describe the project, your design decisions and how you handled failures in about two minutes?

### Build your answer

Use this order when describing your project:

1. **Problem:** What business problem did we solve?
2. **Architecture:** How did data move from source to Gold?
3. **Implementation:** How did ingestion, quality and modeling work?
4. **Operations:** How did we deploy, orchestrate, monitor and recover?
5. **Trade-off:** What would we change for a larger production workload?

### Example interview answer

> In my EcomSphere training project, I implemented a Databricks Medallion pipeline for an e-commerce business. We simulated relational source tables and JSON events. We used query-based CDC with a watermark for relational changes, Auto Loader with checkpoints for files, and Delta tables for storage. Bronze preserved source observations. Silver applied deduplication, business rules and quarantine. Gold prepared customer history using SCD Type 2, a sales fact table, an OBT and daily sales summaries.
>
> We configured GitHub Actions for CI and ran Test validation, then deployed approved versions through Databricks Bundles. Databricks Jobs handled dependencies, parallel ingestion, task values and conditional reporting. We used audit and load-control tables to track each run and reconciliation before advancing the watermark.
>
> We deliberately demonstrated a failure after Gold had changed, recovered the pending work, corrected rejected records and repeated a batch without increasing sales. This taught us why a successful Delta write and a successfully committed pipeline run are different. In a real production system, I would adapt source connectors, access controls, monitoring, incremental Gold modeling and publication controls to the business requirements.

**Interview principle:** describe what you implemented and verified. The sources are simulated, and the project is a training implementation rather than a real company deployment.

### Recorded results you can discuss in an interview

| Point | Number from this lab | Where to prove it |
|---|---|---|
| Sources | Six relational datasets and one JSON feed | `meta.pipeline_config` |
| Job runs | Six: four succeeded, two failed | `governance.pipeline_run_audit` |
| Replay safety | Run 4 read 15 rows and wrote 0 | `meta.load_control` |
| Data quality | 2 records rejected, then 0 after correction | `quarantine.reject_history` |
| Sales grain | A wrong join gives 440.00 for one 110.00 order | Source tables |
| Result | 4 orders, 440.00 revenue | `gold.mart_daily_sales` |
| Failure | Gold showed 330.00 while the watermark stayed at batch 1 | Table history |

These figures describe the test data and demonstrate correctness, not production scale.

### Quick lookup — where to find the evidence

| Question | Location |
|---|---|
| Which code is deployed? | Job tag `release_sha` |
| Did that commit pass Test? | GitHub commit status `release-validation` |
| Which datasets are configured? | `meta.pipeline_config` |
| What did ingestion read and write? | `meta.load_control` |
| How far has processing committed? | `meta.cdc_watermark` |
| Which file produced an event? | Bronze event table, `_source_file` |
| Which rule rejected an order? | `quarantine.reject_history` |
| Was a job run successful? | `governance.pipeline_run_audit` + job run page |
| Did a failed run change the report? | Gold table `DESCRIBE HISTORY` and time travel |

### Check your understanding

Answer in your own words, using the code, configuration and recorded results to support your answers.

1. What is the difference between unit tests and Test validation?
2. How does a task value differ from a job parameter?
3. Why can an extraction read records but write zero new rows?
4. Why was the valid line `OI004` rejected, and how did it return to Gold?
5. Why did Run 2 change Gold without advancing the watermark, and how can we avoid exposing unapproved data?

<details>
<summary><b>Answer key</b></summary>

1. Unit tests check individual logic. Test validation checks that the deployed application produces the expected actual data.
2. A job parameter is input to a run. A task value is a small output from a task that another task can consume in the same run.
3. The overlap window or replay rereads observations. The merge finds the previously recorded business key, batch and fingerprint, so it inserts nothing new.
4. The linked order was rejected. Batch 3 corrected its total, allowing the order and related line to pass the quality checks.
5. Gold writes took place before reconciliation. The failure prevented finalization and watermark advancement. A controlled publication gate can keep unapproved intermediate output from consumers.

</details>

**Final takeaway:** You can now explain why the pipeline was designed this way, locate its implementation, use the results as evidence and describe how to recover it.
