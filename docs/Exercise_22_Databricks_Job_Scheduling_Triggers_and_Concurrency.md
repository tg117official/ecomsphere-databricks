# Session 22 — EcomSphere: Job Scheduling, Triggers and Concurrency

## 1. What we will learn today

**Goal:** Start a pipeline automatically at a fixed time and control what happens when another run is requested before the previous run finishes.

| Concept | Meaning in simple language | Where to see it |
|---|---|---|
| **Trigger** | The reason a job starts. | Job details → Schedules & Triggers |
| **Schedule** | Start a job at a particular time or interval. | Scheduled trigger; `resources/jobs.yml` → `schedule` |
| **Quartz Cron** | A short expression that describes the schedule. | `quartz_cron_expression` |
| **Time zone** | Which clock the schedule follows. | `timezone_id` |
| **Maximum concurrent runs** | How many executions of the same job can be active at once. | `max_concurrent_runs` |
| **Queue** | Hold an execution request until capacity is available. | `queue.enabled` |
| **Pause / resume** | Stop / restart automatic triggering without deleting the job. | Schedules & Triggers; `pause_status` |

### Our one-hour flow

| Part | Time | What we will prove |
|---|---:|---|
| Start here and create a small lab job | 8 min | One manual job run |
| Schedule, Cron, time zone, pause and resume | 15 min | At least one automatically triggered run |
| Concurrency and queuing | 17 min | Queued vs skipped execution requests |
| Apply settings to EcomSphere | 15 min | Correct schedule deployed in paused state |
| Compare approaches, recap and cleanup | 5 min | Explain the engineering decision |
| **Total** | **60 min** | |

The one-hour flow assumes that the completed Session 21 code is already merged, the CLI is authenticated and the workspace has available compute. Complete the baseline readiness check before class. Scheduler and compute start times can vary; use the waiting periods to discuss the diagrams and FAQs.

---

## 2. Start here — workspace and application baseline

### Step 1A — Workspace and tools

- Databricks Free Edition, serverless notebook jobs, Python notebook language. Use an eligible learning workspace with permission to create and run jobs and notebooks; Free Edition has compute quotas and a limit of five concurrent job tasks per account.
- Git Bash, Python, GitHub CLI and Databricks CLI, using the existing `FREE` profile.
- Use the existing EcomSphere repository. No new repository, package, data pipeline or external RDBMS connection is required.
- The small scheduling lab is independent of EcomSphere. It needs **no catalog, tables, volumes or streaming checkpoint**. Only the bundle exercise uses a dedicated catalog variable.
- Stop active or queued EcomSphere rehearsal runs and pause any existing automatic triggers before modifying or deploying its job definition. Do not run the reset job.

### Step 1B — Verify the completed Session 21 baseline

| Item | Expected value |
|---|---|
| Repository | `tg117official/ecomsphere-databricks` |
| Local path | `/d/TG117/Projects/ecomsphere-databricks` |
| Starting branch | Clean, synchronized `main` |
| Baseline | Completed Session 21 application, including later documentation-only commits |
| Baseline ZIP | `Session_21_EcomSphere_Baseline.zip` (after Session 21 is merged) |
| Tests | 14 passing |
| New task definitions already present | `select_datasets`, `validate_datasets`, `has_rejects`, `quarantine_report` |
| Today's feature branch | `session22-scheduling` |

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
git fetch origin --prune
git branch -avv
gh pr list --state open
```

**If the Session 21 changes still exist only on your local feature branch:** finish and merge those changes before starting the EcomSphere portion of this session. Do not discard local work, force-push, or start from an older ZIP. See the recovery instructions in Section 8 if needed. You may still complete the independent notebook lab in Sections 3–5.

From a clean working tree, run:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
grep -nE '^        - task_key: (select_datasets|validate_datasets|has_rejects|quarantine_report)$' resources/jobs.yml
```

**Expected:** clean `main`, synchronized with `origin/main`, `Ran 14 tests` and `OK`, and all four task names in the output. If only 10 tests pass, Session 21 is not yet integrated. Do not apply today's YAML update until the baseline is correct.

The exact post-Session 21 merge commit will depend on your repository. Record the commit shown by `git log -1` rather than guessing a commit ID.

### Step 1C — Save the baseline and set environment variables

From the verified clean `main`:

```bash
git branch backup/session22-baseline-$(date +%Y%m%d-%H%M%S) HEAD
git switch -c session22-scheduling
```

If the branch already exists, inspect its status and use `git switch session22-scheduling` instead. Do not recreate it or apply the same change twice.

**Git Bash — environment setup:**

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_22
export PREFIX=ecomsphere17_s22
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"

echo "$BUNDLE_VARS"
databricks current-user me -p FREE
```

**Expected:** `catalog=cl_ex_22,prefix=ecomsphere17_s22` and your Free Edition identity. Confirm that the browser and CLI point to the same workspace. If authentication has expired, use `databricks auth login --profile FREE` with the correct Free Edition workspace host. Do not substitute the Azure workspace accidentally.

The catalog will be created only in Step 7, when we configure the actual EcomSphere job. No business data will be written by today's deployment. Keep the same `ecomsphere-session17` bundle name, `dev` target and `direct` engine.

---

## 3. Scenario 1 — Understand triggers using a small notebook job

### Concept 1 — What starts a job?

A job definition describes **what to do**. A trigger determines **when to do it**. A run is one actual execution of that job.

| Trigger | Example |
|---|---|
| Manual | A data engineer clicks Run now to test a pipeline. |
| Scheduled | Process sales every 30 minutes. |
| Event-driven | Start a job when new files arrive. |

Today we use **one schedule for both EcomSphere source types**. Event-driven triggers are an alternative, not a second trigger we will configure today.

### Step 2A — Create a notebook with a predictable duration

**Workspace:** Workspace → your user folder → Create → Notebook.

| Setting | Value |
|---|---|
| Notebook name | `s22_scheduler_probe` |
| Language | Python |
| Compute | Serverless |

Paste the following into one Python cell. The notebook only prints timestamps and waits for one minute. The wait makes overlapping job requests easy to observe. It performs no Spark reads, writes, or external requests.

```python
from datetime import datetime, timezone
from time import sleep

# Use UTC timestamps in logs so different job runs are easy to compare.
print('START UTC:', datetime.now(timezone.utc).isoformat(), flush=True)

# Keep the task running long enough to submit a second request.
sleep(60)

print('END UTC:', datetime.now(timezone.utc).isoformat(), flush=True)
```

The notebook can be saved without an interactive run; its first execution will be through the job. Do not repeatedly run the notebook interactively while demonstrating the job.

**Expected job output (example timestamps):**

```text
START UTC: 2026-12-05T12:00:00+00:00
END UTC:   2026-12-05T12:01:00+00:00
```

Actual timestamps will differ. The task itself takes about 60 seconds after Python begins; total job duration also includes compute setup and scheduling overhead.

### Step 2B — Create a manual job

**Jobs & Pipelines → Create → Job → Notebook** (if necessary, choose Notebook under Add another task type).

| Setting | Value |
|---|---|
| Job name | `S22_Scheduling_Lab` |
| Task name | `hold_for_demo` |
| Notebook path | Select `s22_scheduler_probe` from the workspace |
| Compute | Serverless |
| Schedule | None initially |

Save the task and rename the job. In Job details → Advanced settings, set **maximum concurrent runs = 1** and **Queue = On**. Do not change any EcomSphere job settings for this lab.

Click **Run now** once. Open the run from the Runs tab, select `hold_for_demo`, and inspect its output.

**Expected:** run progresses from queued/pending/running to success (some intermediate states may be brief). The two timestamps show that one request resulted in one execution. In run history, the **Launched** field or run details should identify the manual trigger.

Continue once that run finishes. Keep the job page open for the rest of the lab.

---

## 4. Scenario 2 — Schedule, Cron, time zone, pause and resume

### Concept 2 — Simple vs advanced schedule

| Simple schedule | Advanced schedule |
|---|---|
| Run every N minutes/hours/days. | Control clock time, calendar days and time zone. |
| Easy to configure. | Useful for business-specific times such as 7 AM IST. |

For the exercise we use the advanced schedule because we want to see and understand the actual Cron expression.

### Concept 3 — Read a Quartz Cron expression

Databricks uses Quartz syntax, which normally has six fields (an optional seventh year field exists). Do not confuse it with the five-field Unix Cron format.

```text
  0       0/2       *         *          *         ?
  │        │        │         │          │         │
Seconds  Minutes   Hours  Day of month  Month  Day of week
```

| Symbol | Meaning |
|---|---|
| `*` | All allowed values in that field. |
| `?` | No specific value, used in day-of-month or day-of-week. |
| `0/2` | Start at 0 and repeat every 2 units of that field. |
| `MON` | Monday. |

| Quartz Cron | Meaning in the selected time zone |
|---|---|
| `0 0/2 * * * ?` | Every 2 minutes, at second 0. |
| `0 0/30 * * * ?` | At minute 0 and minute 30 of every hour. |
| `0 0 7 * * ?` | Every day at 7:00 AM. |
| `0 0 9 ? * MON` | Every Monday at 9:00 AM. |

**Time zone matters:** `0 0 7 * * ?` with `Asia/Kolkata` is 7:00 AM IST (01:30 UTC). With `UTC`, it is 7:00 AM UTC (12:30 PM IST). The schedule time zone and the time zone printed in our notebook are independent.

### Step 3A — Configure a two-minute schedule

**Jobs & Pipelines → `S22_Scheduling_Lab` → Job details → Schedules & Triggers → Add trigger.**

| Setting | Value |
|---|---|
| Trigger type | Scheduled |
| Schedule type | Advanced |
| Period | Every 2 minutes (or use Show Cron Syntax) |
| Quartz Cron | `0 0/2 * * * ?` |
| Time zone | `Asia/Kolkata` (may display as Kolkata / India Standard Time) |

Select **Show Cron Syntax**, enter or verify the expression, and save. If the UI requires a different route to advanced options, use the Scheduled trigger dialog. Verify that the trigger is active, not paused.

**Before:** the lab had only a manual execution.

**After:** without clicking Run now, watch the Runs tab for a new scheduled run. At the next eligible two-minute boundary, a run should be requested. Scheduler delays or serverless startup can shift the observed start time; it is not a real-time guarantee.

| Evidence in Runs / run details | Meaning |
|---|---|
| New run ID | A separate execution was created. |
| Launched: schedule / periodic | The scheduler, not our manual click, triggered it. |
| Start/end timestamps | The notebook ran; they may differ from the scheduled time. |

**If no run appears:** verify the trigger is enabled, the Cron and time zone are correct, and compute is available. Allow for scheduler delay (which may be several minutes). Do not create duplicate schedules. If it still does not appear during class, record the actual status, pause the trigger and proceed; a manual run proves the notebook works, not that the scheduler fired.

### Step 3B — Pause, then resume the schedule

After observing a scheduled request, open **Job details → Schedules & Triggers → trigger menu → Pause**. If the UI shows an edit dialog or toggle instead, use its pause control.

**Expected:** trigger displays Paused; existing running or queued requests are not automatically cancelled by pausing. Wait for accepted runs to finish or cancel unwanted runs of this lab only from the Runs tab. Check that no other run is active before continuing.

Click **Resume** in the same trigger menu. Confirm the schedule is active again. Observe the next eligible scheduled request if time permits. Pause it again immediately after that observation.

**Final state for the next exercise:** schedule **Paused**, no active or queued lab runs. The job still exists and Run now remains available. We need a paused schedule so automatic requests cannot interfere with the queuing demonstration.

---

## 5. Scenario 3 — Control overlapping executions

### Concept 4 — Maximum concurrent runs

Assume a job is requested every five minutes and takes eight minutes to finish. This example is illustrative; the lab notebook takes one minute.

```mermaid
flowchart LR
    A[Run 1 starts at 00:00] --> B[Still running at 00:05]
    C[Run 2 requested at 00:05] --> D{Active run limit reached?}
    B --> D
    D -->|Yes, queue on| E[Run 2 waits]
    D -->|Yes, queue off| F[Request skipped]
    D -->|No| G[Run 2 may start]
```

| Setting | What happens if Run 1 is still active? |
|---|---|
| Max runs = 1, queue on | Run 2 waits; starts when capacity becomes available. |
| Max runs = 1, queue off | Run 2 is skipped when the limit is reached for normal manual/scheduled requests. |
| Max runs = 2 | Run 2 may overlap with Run 1 if resources are available. |

Queuing is not a retry. A queued run has not started executing its tasks. A retry repeats a task that has already attempted execution. A run may remain queued for up to 48 hours when capacity is unavailable; this is not an unlimited backlog or a guaranteed start time.

### Step 4A — Queue enabled: submit two requests

**Before:** `S22_Scheduling_Lab` schedule paused; no active runs.

**Jobs & Pipelines → `S22_Scheduling_Lab` → Job details → Advanced settings**:

- Edit concurrent runs: `1`
- Queue toggle: `On`

Click **Run now**. As soon as the first task is actually running, return to the job page and click **Run now** again. Do not wait for the first run to finish before submitting the second request.

If the UI makes the second request difficult, copy this lab's job ID from Job details (not the EcomSphere ID) and submit both requests quickly in Git Bash instead, starting from no active runs:

```bash
read -r -p 'Enter S22_Scheduling_Lab job ID: ' LAB_JOB_ID
databricks jobs get "$LAB_JOB_ID" -p FREE -o json
```

Verify `name` is `S22_Scheduling_Lab`, `max_concurrent_runs` is `1` and `queue.enabled` is `true` before executing:

```bash
databricks jobs run-now "$LAB_JOB_ID" -p FREE --no-wait
databricks jobs run-now "$LAB_JOB_ID" -p FREE --no-wait
```

Use either the UI or the CLI for the pair, not both. Open Runs to observe the two distinct run IDs.

```text
Time ───────────────────────────────────────────►
Run 1   [ RUNNING ────── SUCCESS ]
Run 2          [ QUEUED ──────── ][ RUNNING ── SUCCESS ]
```

**Expected evidence:**

| Moment | Run 1 | Run 2 |
|---|---|---|
| Shortly after the second request | Running / active | Queued |
| After Run 1 completes | Success | Starts when capacity is available |
| At completion | Success | Success |

Use the run output timestamps to confirm that the notebook executions did not overlap. A run can also queue because of workspace capacity, so inspect its queue reason if shown. If Run 1 finished before the second request, repeat once with a new pair. Do not generate many runs.

Wait for both runs to finish before Step 4B.

### Step 4B — Queue disabled: repeat the same experiment

**Before:** no active lab runs, schedule still paused.

In the same Job details → Advanced settings:

- Keep maximum concurrent runs = `1`.
- Change Queue to **Off**.

Submit two requests again while the first is active, using Run now or the same two CLI commands from Step 4A. If using the CLI, recheck `queue.enabled` is `false` first.

```text
Time ───────────────────────────────────────────►
Run 1   [ RUNNING ────── SUCCESS ]
Run 2          [ SKIPPED — concurrency limit ]
```

**Expected:** the first run executes; the second request is skipped because another run already occupies the slot. Depending on the UI/API, the second request may show a skipped run or a concurrency-limit rejection. Inspect the run status/message rather than expecting a specific color. There should be no second notebook execution while the first occupies the only slot.

If the second run executes normally, check whether Run 1 had already completed. Repeat only once while Run 1 is active. If unrelated quota or permission limits prevent the test, retain the actual error and do not claim the experiment succeeded.

Restore **Queue = On**, keep maximum concurrent runs = `1` and leave the schedule paused. Wait for the running job to finish.

### Concept 5 — Job concurrency vs task parallelism vs For Each concurrency

These three controls do different things. Open the actual EcomSphere file `resources/jobs.yml` to locate the keys below.

| Level | EcomSphere setting / code location | Meaning |
|---|---|---|
| Entire job | `ecomsphere_pipeline.max_concurrent_runs: 1` | One active pipeline run. |
| Tasks within a run | `ingest_relational` and `ingest_files` both depend on `generate_sources` | Independent ingestion tasks can run in parallel. |
| Iterations within a task | `validate_datasets.for_each_task.concurrency: 2` | Up to two validation iterations at once. |

```mermaid
flowchart TB
    A[Pipeline run A] --> B[Relational ingestion]
    A --> C[JSON ingestion]
    B --> D[Validation For Each: up to 2 iterations]
    C --> D
    D --> E[Silver / Gold / Reconciliation]
    F[Pipeline run B: queued] -. waits for run A .-> E
```

In our real pipeline, job concurrency remains **1** even though the tasks inside a run can be parallel. Concurrent pipeline runs might read the same watermark and attempt conflicting writes. A queue is useful to avoid losing accepted execution requests, but a sustained backlog needs operational attention. Never increase job concurrency simply to clear a backlog without checking data isolation.

---

## 6. Scenario 4 — Apply scheduling to EcomSphere

### Concept 6 — One schedule, two incremental ingestion methods

We will use a schedule every 30 minutes for the production-style configuration. The ingestion tasks decide **what is new**; the scheduler only decides **when to request a run**.

```mermaid
flowchart LR
    S[Schedule every 30 min] --> R[RDBMS: changed records]
    S --> F[Files: unprocessed files]
    R --> B[Bronze]
    F --> B
    B --> G[Silver and Gold]
    G --> C[Reconcile and commit progress]
```

| Source | How production identifies new data | Where to show the existing implementation |
|---|---|---|
| RDBMS | CDC position or a reliable watermark, with a bounded extraction window and safe overlap/deduplication as appropriate | `notebooks/ecomsphere/ingestion.py` → `ingest_relational()`; search `last_watermark_ts_utc`, `overlap_minutes`, `source_record_ts` |
| File source | Auto Loader tracks discovered and processed files using its persistent checkpoint | Same file → `ingest_events()`; search `checkpointLocation`, `availableNow=True`, `awaitTermination()` |
| Commit progress | Relational progress advances only after successful core reconciliation | `notebooks/ecomsphere/operations.py` → `finalize()` |

In our lab, relational sources are simulated Delta tables, and the fixture batch selects a predetermined time boundary. In a real source-connected application, the source system and ingestion logic determine the extraction boundary. We are **not** adding `AUTO`, incrementing artificial batch numbers, or modifying the business logic today.

**Auto Loader `AvailableNow`:** when invoked, process the data available for that triggered stream run using the same durable checkpoint, then stop. It does not schedule the job. Keep the checkpoint stable across normal runs. A file-arrival trigger is another way to start a job, not a replacement for Auto Loader's ingestion and checkpoint logic.

### Why a single schedule?

| Single schedule for both sources (our choice) | Separate event-driven pipelines |
|---|---|
| Common processing cycle and one job to monitor. | Lower latency for a source with its own event-driven SLA. |
| Straightforward coordination before shared Silver/Gold stages. | More coordination needed when inputs arrive independently. |
| May start a run even if there are no new changes. | May reduce unnecessary runs but needs event handling and safe recovery. |

A common schedule does not by itself guarantee a consistent cross-source snapshot. That still requires appropriate extraction boundaries, late-data handling, idempotent writes and reconciliation. Schedule frequency is a business decision based on data freshness, volume, job duration and cost.

### Step 5 — Inspect the existing configuration

**Git Bash — from the Session 22 feature branch and verified 14-test baseline:**

```bash
git branch --show-current
git status --short
sed -n '1,25p' resources/jobs.yml
```

**Expected before-state:** `session22-scheduling`, no application changes yet, and this structure in `resources/jobs.yml`:

```yaml
resources:
  jobs:
    ecomsphere_pipeline:
      name: ecomsphere-session17-pipeline
      max_concurrent_runs: 1
      queue:
        enabled: true
      parameters:
        - name: batch
          default: "1"
```

We already use a one-run limit and a queue. Today we add only a schedule to this job. Keep the reset job manual. Do not change parameters, task definitions, Python modules, tests or fixture data.

### Step 6 — Add a paused schedule to the bundle

**File:** `resources/jobs.yml` → `resources.jobs.ecomsphere_pipeline`.

The new YAML is inserted at the same level as `queue` and `parameters`, not inside `tasks`.

```yaml
      # Run every 30 minutes in production-style configuration.
      # Keep this training job paused: its source batches are simulated.
      schedule:
        quartz_cron_expression: "0 0/30 * * * ?"
        timezone_id: Asia/Kolkata
        pause_status: PAUSED
```

To apply the edit safely, execute this short Git Bash block. It preserves everything else in the file, including all Session 21 tasks.

```bash
python -X utf8 - <<'PY'
from pathlib import Path

p = Path('resources/jobs.yml')
s = p.read_text(encoding='utf-8')
anchor = ('    ecomsphere_pipeline:\n'
          '      name: ecomsphere-session17-pipeline\n'
          '      max_concurrent_runs: 1\n'
          '      queue:\n        enabled: true\n      parameters:\n')
if '      schedule:\n' in s:
    raise SystemExit('A schedule already exists; inspect instead of repeating')
if s.count(anchor) != 1:
    raise SystemExit('Unexpected job configuration; inspect jobs.yml')
required = ('select_datasets', 'validate_datasets', 'has_rejects', 'quarantine_report')
if not all(f'        - task_key: {key}' in s.splitlines() for key in required):
    raise SystemExit('Session 21 tasks are missing; verify the baseline')

new = anchor.replace('      parameters:\n', '''      # Run every 30 minutes in production-style configuration.
      # Keep this training job paused: its source batches are simulated.
      schedule:
        quartz_cron_expression: "0 0/30 * * * ?"
        timezone_id: Asia/Kolkata
        pause_status: PAUSED
      parameters:
''')
p.write_text(s.replace(anchor, new, 1), encoding='utf-8', newline='\n')
print('Paused EcomSphere schedule added')
PY
```

**Expected:** `Paused EcomSphere schedule added`.

```bash
git diff -- resources/jobs.yml
git diff --stat
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** only six lines added to the job YAML, 14 tests pass. The four Session 21 task definitions, maximum concurrent runs, queue, original default batch and failure switch are unchanged. The reset job has no automatic schedule.

### Concept 7 — `PAUSED` vs `UNPAUSED`

| YAML setting | Meaning |
|---|---|
| `pause_status: PAUSED` | Deploy the schedule but do not trigger runs automatically. |
| `pause_status: UNPAUSED` | Enable automatic triggering according to the schedule. |

Open `databricks.yml` → `targets.dev.mode: development`. Development mode pauses triggers by default, although an explicit resource-level `UNPAUSED` can override that default. We explicitly use `PAUSED` to make the intended training behavior clear. **Do not unpause the EcomSphere fixture job.** The independent lab already demonstrated actual scheduled execution. A future production job connected to real sources can use `UNPAUSED` only after readiness checks.

### Step 7A — Create a dedicated catalog and set deployment variables

The bundle still needs an existing catalog variable. Use a separate Session 22 catalog to keep earlier exercise data untouched, even though we will not execute the pipeline today.

**Databricks → SQL notebook**, connected to an available SQL-capable compute resource:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_22;
SHOW SCHEMAS IN cl_ex_22;
```

**Expected:** catalog exists; default schemas may be present. The scheduling exercise does not create the EcomSphere business schemas or tables. If the catalog already exists from a rehearsal, do not delete it; we are not executing any data-processing task.

**Git Bash — repeat the environment setup before deployment:**

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_22
export PREFIX=ecomsphere17_s22
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
echo "$BUNDLE_VARS"
```

Confirm `catalog=cl_ex_22,prefix=ecomsphere17_s22`. Verify no active or queued EcomSphere jobs (including reset) and no live lab runs before deploying. If you previously used the `dev` target, this deployment updates the existing job configuration, rather than creating a new independent copy of it.

### Step 7B — Validate and deploy

```bash
databricks bundle validate -t dev -p FREE --var="$BUNDLE_VARS"
```

**Expected:** correct bundle name, target and Free Edition host, validation succeeds without relevant errors or warnings. Fix errors before continuing.

```bash
databricks bundle deploy -t dev -p FREE --var="$BUNDLE_VARS"
```

**Expected:** deployment succeeds. It uploads source/configuration and creates or updates the job definition; it does not run the pipeline or move the existing catalog's data. Do not execute `bundle run` for EcomSphere in this session.

### Step 7C — Mandatory verification: inspect the deployed job

Changing `BUNDLE_VARS` locally does not update the existing job. Even a successful `bundle validate` does not prove the new settings reached the workspace. Verify after deploy.

```bash
databricks bundle summary -t dev -p FREE --var="$BUNDLE_VARS"
```

Open the link for `ecomsphere_pipeline` from the summary (or locate `[dev <username>] ecomsphere-session17-pipeline` in Jobs & Pipelines). Do not reuse an old job ID after recreating a workspace resource. Copy the current pipeline and reset IDs from their Job details pages.

**Git Bash — read actual deployed settings (no changes):**

```bash
read -r -p 'Enter deployed EcomSphere pipeline job ID: ' PIPELINE_JOB_ID
databricks jobs get "$PIPELINE_JOB_ID" -p FREE -o json
```

Search the response for `schedule`, `max_concurrent_runs`, `queue`, `base_parameters` and the four dynamic task keys.

| Deployed setting | Expected |
|---|---|
| Job name | `[dev <username>] ecomsphere-session17-pipeline` |
| `quartz_cron_expression` | `0 0/30 * * * ?` |
| `timezone_id` | `Asia/Kolkata` |
| `pause_status` | `PAUSED` |
| `max_concurrent_runs` | `1` |
| `queue.enabled` | `true` |
| Task catalog / prefix | `cl_ex_22` / `ecomsphere17_s22` |
| Dynamic tasks | `select_datasets`, `validate_datasets`, `has_rejects`, `quarantine_report` |

Verify the reset job as well:

```bash
read -r -p 'Enter deployed EcomSphere reset job ID: ' RESET_JOB_ID
databricks jobs get "$RESET_JOB_ID" -p FREE -o json
```

**Expected:** reset job is manual (no active schedule), its task targets `cl_ex_22` / `ecomsphere17_s22`. Do not run it.

**UI evidence:** Job details → Schedules & Triggers shows a paused schedule; Advanced settings shows one concurrent run and queue on. The task graph still includes the dynamic tasks from Session 21. Compare these values with `resources/jobs.yml`.

If any setting is wrong, verify profile, variables, target and bundle identity; correct the local YAML and redeploy. Do not edit a bundle-managed job through the UI, where it may be locked, or manually override its schedule. If an unexpected active schedule is visible, stop further testing and pause it safely through the managed configuration. Do not execute the fixture pipeline to test scheduling.

---

## 7. Compare the choices and check your understanding

### Native Databricks scheduling vs Airflow

| Databricks Lakeflow Jobs | External orchestration with Airflow |
|---|---|
| Best fit when most tasks and dependencies live in Databricks. | Useful when a workflow spans many platforms or services. |
| Native notebook/task/run history and scheduling. | A central DAG can coordinate different systems and submit Databricks jobs through operators/APIs. |
| Fewer orchestration components to maintain for this application. | More flexibility, but an additional orchestration platform to operate. |

Our choice: native Databricks scheduling for this Databricks-centered project. If an external orchestrator owns the trigger in the future, keep the internal schedule paused unless there is a deliberately designed reason for both. Otherwise two schedulers could submit duplicate execution requests. Databricks tasks can still manage dependencies inside the job.

### FAQ — common questions from a production perspective

| Question | Answer |
|---|---|
| Is a schedule a guarantee that the job starts at the exact second? | No. It defines the intended trigger time. Scheduler delays, queuing and compute provisioning can shift actual execution. |
| If a job runs every 30 minutes, does it automatically process only the last 30 minutes of data? | No. The scheduler does not choose data boundaries. Watermarks, offsets, checkpoints and ingestion logic do. |
| Why not pass a batch number for each scheduled production run? | Our batch numbers select fixed teaching fixtures. In a real pipeline we normally derive incremental progress from source and durable control state. |
| What happens when no new files arrive? | A scheduled run can still start. Auto Loader with its existing checkpoint has no new files to ingest, but the rest of the job executes unless logic explicitly avoids unnecessary work. |
| Will Auto Loader automatically start the next job? | No. `AvailableNow` stops after processing available data for the triggered run. Lakeflow Jobs or another scheduler starts the next run. |
| Does queueing prevent duplicate source data? | No. It serializes runs subject to limits; idempotent ingestion and progress tracking are still required. |
| Does a queue guarantee every request is processed? | No. A queued run may wait up to 48 hours for capacity; cancellation, expiry and failures are possible. Monitor and recover missed work using the data progress state. |
| Does max concurrent runs = 1 stop all jobs in the workspace from overlapping? | No. It limits this job, not other jobs or the separate reset job. |
| Does max concurrent runs = 1 mean only one task can execute? | No. Independent tasks and For Each iterations within that run can still overlap, subject to compute capacity. |
| Is a queued run the same as a failed run? | No. A queued run is waiting to start; a failed run attempted execution and encountered a failure. |
| Does pausing a schedule cancel the currently running job? | No. Pause stops future automatic triggers; cancel an accepted run separately if required. Manual runs remain possible. |
| If the previous run fails, will the next scheduled run necessarily repair it? | No. The scheduler creates another execution request; the application and operational recovery policy determine how to resume safely. |
| When should we use a file arrival trigger instead? | When file arrival is unpredictable and a separate latency requirement justifies an event-driven ingestion cycle. Our shared scheduled pipeline is simpler for the current use case. |
| Should a schedule be managed from the UI or YAML? | Either can be used for an independent job. For a bundle-managed job, keep YAML as the source of truth; deployment applies that configuration. |

### Three active-recall questions

Try answering these before reading the answer key.

1. A pipeline is scheduled every five minutes, needs eight minutes to finish and has max concurrent runs = 1. What changes when the queue is switched from On to Off? Does task parallelism have to change?
2. A run starts at 10:30 AM, but the last successfully committed RDBMS watermark is 9:20 AM. A new JSON file was uploaded at 10:05 AM. How should each ingestion method determine what it processes, and what does the schedule control?
3. A bundle has `pause_status: PAUSED`, `timezone_id: Asia/Kolkata` and `quartz_cron_expression: "0 0/30 * * * ?"`. Will it run automatically after deployment? What must you verify before enabling a real production schedule?

<details>
<summary>Answer key — check your explanation</summary>

1. With queue on, a second request waits for capacity; with queue off, a normal overlapping request is skipped when the job is at its limit. The first run remains active. Parallel tasks and For Each iterations inside the run do not need to change.
2. RDBMS ingestion starts from its durable last committed watermark (possibly with an overlap) and uses a safe upper extraction boundary, not the scheduler's 30-minute interval. Auto Loader uses its persistent checkpoint to discover and ingest files not already processed; the new file is eligible if visible and not previously processed. The schedule only requests the job run at the intended time.
3. No. The schedule is configured but paused. Verify the actual deployed settings, target catalog and credentials, real source connectivity, valid production extraction logic, runtime and SLA, safe concurrency, recovery/monitoring, and the intended time zone. Enable automatic runs only when the application is ready; our simulated EcomSphere job stays paused.

</details>

---

## 8. Cleanup, Git completion and baseline ZIP

### Step 8A — Leave the workspace safe

- `S22_Scheduling_Lab`: confirm the schedule is paused; cancel any unwanted accepted lab runs, or let them finish. Keep maximum concurrent runs = 1 and Queue = On. Delete the independent lab job and notebook if no longer needed (only those two lab-owned objects).
- EcomSphere bundle job: confirm its 30-minute schedule is **PAUSED**, both data ingestion branches and Session 21 tasks are present, and the reset job has no active schedule.
- No catalog, data, watermark or checkpoint deletion is needed. No EcomSphere data-processing run was requested for this exercise.

### Step 8B — Retain the validated change

Once bundle validation and the deployed configuration checks have succeeded, review the local Git changes. If the scheduler demonstration was unavailable, document that limitation rather than claiming successful scheduled execution.

```bash
git status -sb
git diff -- resources/jobs.yml
python -X utf8 -m unittest discover -s tests -v
git add resources/jobs.yml
git diff --cached --stat
git commit -m "Session 22: Configure paused EcomSphere schedule"
git push -u origin session22-scheduling
```

**Expected:** one configuration file changed, 14 existing tests pass, and the feature branch is pushed. Open a PR if one does not already exist:

```bash
gh pr create --base main --head session22-scheduling \
  --title "Session 22: Databricks scheduling and concurrency" \
  --body "Add a paused schedule while preserving the dynamic job and tests."
gh pr view --web
```

Review Files changed and the CI status; merge using the permitted GitHub method only after required checks and reviews pass. If the PR is not merged, do not archive a feature-branch build as the completed session baseline.

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
grep -A 4 'schedule:' resources/jobs.yml
```

**Expected:** synchronized clean `main`, 14 passing tests, paused schedule in Git. The new merge commit is the Session 22 checkpoint for Session 23. Git merging does not deploy to another environment; we will cover that in the CD session.

### Step 8C — Generate the completed Session 22 baseline ZIP

From the verified clean `main`, after the PR merge and all tests pass:

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git archive --format=zip \
  --output="$ZIP_DIR/Session_22_EcomSphere_Baseline.zip" HEAD
ls -lh "$ZIP_DIR/Session_22_EcomSphere_Baseline.zip"
git log -1 --oneline
```

Record the commit ID with the ZIP name. It contains tracked source code and configuration (and docs if committed), not Git history or untracked local deployment files, nor workspace data. Check that tracked files contain no credentials before distribution. Keep one final ZIP per completed session.

### Restart and troubleshooting

| Situation | What to do |
|---|---|
| Session 21 is not merged (only 10 tests on `main`) | Use the recovery instructions immediately below; the independent lab may be completed first. |
| Lab job cannot start | Check the selected workspace, serverless quota and notebook path. Do not use paid compute without approval. |
| No automatic run | Check the trigger state, Cron/time zone and run history; scheduled starts may be delayed. Pause after testing. |
| Both requests run one after another with queue off | Confirm they actually overlapped at submission; inspect the job's concurrency and queue settings. |
| Azure DNS/OAuth error instead of Free Edition | Check the `FREE` profile and workspace host. Use explicit `-p FREE`. |
| YAML update says schedule exists | Inspect the diff and current schedule; do not repeat the block. Resume at validation if already applied. |
| Bundle shows old catalog or task graph | Recheck variables, target and actual deployment; run deploy and verify again. A run command alone does not update deployed configuration. |
| Need to repeat the lab | Pause, drain or cancel only lab runs, restore queue on and max runs 1. Reuse the same lab notebook and job. |

**If Session 21 still needs merging:** from the repository, inspect `git status -sb`, `git branch -avv` and `gh pr list --state open`. If the delivered Session 21 changes are still uncommitted on `session21-dynamic-execution`, run the tests there and confirm 14 pass. Review the diff, then stage the five intended files only:

```bash
git add notebooks/task.py resources/jobs.yml \
  notebooks/ecomsphere/runtime.py notebooks/runtime_task.py tests/test_runtime.py
git diff --cached --stat
git commit -m "Session 21: Dynamic job execution"
git push -u origin session21-dynamic-execution
```

Create or reuse its PR into `main`, wait for successful CI, review and merge. If the changes were already committed, skip the commit and use the existing branch/PR. If there are unrelated changes, preserve and resolve them separately. Do not recreate missing implementation files from memory. Once merged, follow Step 1B and create the missing Session 21 ZIP from the verified post-Session 21 `main` if needed:

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git archive --format=zip \
  --output="$ZIP_DIR/Session_21_EcomSphere_Baseline.zip" HEAD
```

Only run this archive command before Session 22 changes are merged, while `HEAD` is the verified Session 21 baseline. Do not overwrite an existing correct baseline ZIP unnecessarily.

**Completion evidence:** a scheduled run (or clearly recorded scheduler limitation), a queue-on and queue-off comparison, paused lab trigger, a verified paused bundle schedule, and 14 passing tests after merging.

---

## References

- [Databricks — Run jobs on a schedule](https://docs.databricks.com/aws/en/jobs/scheduled)
- [Databricks — Configure and edit Lakeflow Jobs (queueing and concurrent runs)](https://docs.databricks.com/aws/en/jobs/configure-job)
- [Databricks — Automate jobs with schedules and triggers](https://docs.databricks.com/aws/en/jobs/triggers)
- [Databricks — Monitor Lakeflow Jobs](https://docs.databricks.com/aws/en/jobs/monitor)
- [Databricks — Declarative Automation Bundles deployment modes](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes)
- [Databricks — Bundle resources configuration](https://docs.databricks.com/aws/en/dev-tools/bundles/resources)
- [Databricks — Configure Auto Loader for production workloads](https://docs.databricks.com/aws/en/ingestion/cloud-object-storage/auto-loader/production)
- [Databricks — Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Quartz CronTrigger tutorial](https://www.quartz-scheduler.org/documentation/quartz-2.3.0/tutorials/crontrigger.html)
