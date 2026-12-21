# Session 26 — Pipeline monitoring, logging, and notifications

**60 minutes · Databricks Jobs, email notifications, Databricks SQL alerts, Databricks bundle, Databricks CLI**

## Today at a glance

**The problem**

- The EcomSphere job can fail at night, and nobody knows until someone opens the **Runs** page.
- A job that never starts raises no error at all. The sales tables stay old, and nothing turns red.

**What you build**

- Two emails from the job: one when a run **fails**, one when a run takes **too long**.
- A **SQL alert** that emails you when no run has succeeded for too long.

**What you will see**

| Run | What happens | Result |
|---|---|---|
| Run 1 | Batch 1 runs normally, and you set the "too long" limit very low | Success. A **Duration warning** email |
| Run 2 | The same batch, with a failure switched on | `reconciliation` fails. A **Failure** email. Nothing is committed |
| Run 2, repaired | You repair only what failed | Success. 2 trusted lines, revenue 220, 0 rejects |
| Freshness alert | You lower its limit | The alert shows `TRIGGERED` and emails you |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. Open the Runs page and look.** Steps 6–8. | You read the run, the task output, and the audit table. | A failure waits until somebody looks. |
| **2. The job emails you.** Steps 3–9 and 12–14. | An email on failure, and one when a run is slow. | A run that never starts sends nothing. |
| **3. An alert watches the data.** Steps 10, 11, and 15. | A query checks how old the last success is, on a schedule. | It emails one person. |
| **4. What a team adds.** Discussed in the FAQ. | A shared chat or paging channel, and long-term run history. | It needs administrator setup that this class does not do. |

| Time | What you do | Section |
|---|---|---|
| Before class | Copy the baseline, check your sign-in, create the catalog | [Steps 1–2](#before-class) |
| 0–5 min | Learn what the application already records | [Part A](#part-a--know-what-is-already-recorded) |
| 5–15 min | Add the notifications and deploy | [Part B](#part-b--add-the-notifications) |
| 15–25 min | Run batch 1 and read the run | [Part C](#part-c--watch-a-run) |
| 25–40 min | Start the failing run, and build the freshness alert while it runs | [Part D](#part-d--switch-on-a-failure), [Part E](#part-e--while-run-2-runs-catch-the-run-that-never-happens) |
| 40–55 min | Find the failure, repair it, and make the alert fire | [Part F](#part-f--find-the-failure-repair-it-and-ring-the-alarm) |
| 55–60 min | Clean up | [Step 16](#step-16--clean-up) |

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s25-release-validation/code/    existing: the source of your copy

Your working folder: /d/TG117/Work/s26-monitoring
└── code/                           NEW: a copy of s25-release-validation/code
    ├── databricks.yml              MODIFIED (Step 3): target s26_ops and a duration limit
    ├── resources/jobs.yml          MODIFIED (Step 4): two emails and a duration rule
    └── tests/                      existing (14 tests)
```

| Object | What it is | Why it exists |
|---|---|---|
| `s26_ops` | A bundle target | Today's own copy of the jobs, with catalog `cl_ex_26` |
| Job notifications | A list of who gets an email, for which event | So a problem comes to you |
| Duration rule | A limit on how many seconds a run should take | The **Duration warning** email needs a limit |
| `EcomSphere freshness` | A Databricks SQL alert | Watches for the run that never happens |

| Term | What it means |
|---|---|
| **Run** | One execution of the job. It has its own `run_id`. |
| **Task output** | What one task printed, and its error if it failed. |
| **Audit table** | `pipeline_run_audit`: one row per run with its status and totals. The application writes it. |
| **Watermark** | The point up to which data is committed. A failed run does not move it. The code calls the table `cdc_watermark`. |
| **Leaf task** | A task that no other task depends on. Leaf tasks decide the result of the run. |
| **Repair run** | Run only the failed tasks again, inside the same run. |
| **Freshness** | How long ago the data was last loaded successfully. |

```mermaid
flowchart LR
 A[Job run] -->|fails| B[Failure email]
 A -->|runs long| C[Duration warning email]
 A --> D[Audit table]
 D --> E{Last success too old?}
 E -->|yes| F[SQL alert email]
```

A GitHub workflow run is not a Databricks job run. GitHub tells you whether a deployment worked. It says nothing about a job that runs later on its schedule. Today you work with the Databricks job only, and you deploy from your laptop.

The pipeline schedule stays **PAUSED**. Batch numbers only simulate data arriving. Today does not change the data logic.

<details>
<summary><b>If you took Session 25: what changes</b></summary>

- You start from `s25-release-validation/code`, in a new working folder.
- There is no GitHub repository, token, or workflow today. You use your own CLI sign-in.
- There is one new target, `s26_ops`, with its own catalog, `cl_ex_26`.
- The notifications are part of the job definition, so every target you deploy later sends them to whoever deployed it.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | An isolated learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Tools | Git Bash, Python 3.10 or newer, Git, Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| Email | The inbox of the address you sign in to Databricks with | Your mail |
| Catalog | `cl_ex_26`, created by you | Step 2 |
| SQL warehouse | The one your workspace already has | Step 2 |
| Data | Simulated data only | — |

---

## Before class

### Step 1 — Copy the baseline into a new working folder

**Who:** you.  
**Starting state:** you have a clone of the course repository at `/d/TG117/Projects/ecomsphere-databricks`, or no clone yet. `/d/TG117/Work/s26-monitoring` does not exist.  
**Why:** a separate folder means nothing you do today changes the course repository.

1. First time only: in Git Bash, clone the course repository.  
   *Skip this if the folder already exists.*

```bash
cd /d/TG117/Projects
git clone https://github.com/tg117official/ecomsphere-databricks.git
```

2. Update the clone without a merge commit and check the source folder:  
   *`--ff-only` stops instead of creating a merge of your own.*

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git switch main
git fetch origin
git merge --ff-only origin/main
ls -d s25-release-validation/code
```

**Expected:** `Already up to date.` or a fast-forward, then `s25-release-validation/code`. If you read `Not possible to fast-forward`, stop and ask the trainer.

3. Copy the Session 25 code into a new folder:  
   *The command stops if `code` exists, so a repeat never overwrites your work.*

```bash
mkdir -p /d/TG117/Work/s26-monitoring
cd /d/TG117/Work/s26-monitoring
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s25-release-validation/code code
ls code
```

**Expected:** `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

4. Run the tests and check the starting state:  
   *The two `grep -c` lines count any `s26` target and any notification block.*

```bash
cd /d/TG117/Work/s26-monitoring/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
grep -c '^  s26_ops:' databricks.yml
grep -c 'email_notifications' resources/jobs.yml
grep -A 3 '^      schedule:' resources/jobs.yml
```

**Expected:** `Ran 14 tests` and `OK`. Then `0` and `0`. Then the schedule block, which ends with `pause_status: PAUSED`. If anything differs, do not edit. Use **Start again**.

### Step 2 — Check your sign-in and create the catalog

**Who:** you.  
**Starting state:** `code` is copied and the 14 tests pass.  
**Why:** today's jobs and tables need your sign-in and a catalog of their own.

1. In Git Bash, check the CLI version and who you are signed in as:  
   *The emails go to the address this prints.*

```bash
databricks --version
databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])'
```

**Expected:** `Databricks CLI v0.298.0` or newer, then your email address. If the sign-in has expired, run `databricks auth login -p FREE`.

2. In your Databricks workspace, select **SQL Editor** in the left sidebar and open a new query.
3. Run this statement with your SQL warehouse, which creates today's catalog:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_26;
```

4. Run this statement, which lists the catalog:

```sql
SHOW CATALOGS LIKE 'cl_ex_26';
```

**Expected:** one row, `cl_ex_26`. If your workspace does not allow catalogs, ask the trainer for one you may use and replace `cl_ex_26` in the lesson.

---

## Part A — Know what is already recorded

The application already records a lot. What it does not do is tell you.

| Record | What it holds | What to watch for |
|---|---|---|
| Job run page | Each task's state, output, error, and duration | Databricks keeps run history for 60 days |
| `pipeline_run_audit` | One row per run: status, trusted lines, revenue, rejects | A repair changes the same row |
| `cdc_watermark` | The committed batch and the pending batch | Its timestamps come from the sample data, so they do not show freshness |
| GitHub Actions run | Tests and deployment steps | Says nothing about a later job run |

---

## Part B — Add the notifications

### Step 3 — Add today's target and a duration limit

**Who:** you.  
**Starting state:** `databricks.yml` has no `s26_ops` target.  
**Why:** today needs its own jobs and catalog, and a limit you can lower for class without editing the file again.

1. In Git Bash, run this block, which adds a variable and the target to `databricks.yml`:  
   *It stops with a message if the target is already there.*

```bash
cd /d/TG117/Work/s26-monitoring/code
python - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
text = p.read_text(encoding='utf-8')
if '\n  s26_ops:' in text:
    raise SystemExit('s26_ops already exists: no change')
anchor = '\nvariables:\n'
assert text.count(anchor) == 1, 'unexpected databricks.yml: stop and ask the trainer'
variable = '''  duration_warning_seconds:
    description: Send a warning email when a pipeline run takes longer than this
    default: 1800
'''
target = '''  s26_ops:
    mode: development
    variables:
      catalog: cl_ex_26
      prefix: ecomsphere17_s26
    presets:
      name_prefix: "[s26 ${workspace.current_user.short_name}] "
'''
text = text.replace(anchor, anchor + variable).rstrip('\n') + '\n' + target
p.write_text(text, encoding='utf-8')
print('databricks.yml updated')
PY
```

**Expected:** `databricks.yml updated`.

### Step 4 — Add the two emails and the duration rule

**Who:** you.  
**Starting state:** the pipeline job in `resources/jobs.yml` has no notifications.  
**Why:** the job definition is where Databricks learns whom to tell, and about what.

1. Run this block, which adds the settings just before the pipeline's task list:  
   *The address is your own sign-in name, so no email is written in any file.*

```bash
cd /d/TG117/Work/s26-monitoring/code
python - <<'PY'
from pathlib import Path
p = Path('resources/jobs.yml')
text = p.read_text(encoding='utf-8')
if 'email_notifications' in text:
    raise SystemExit('notifications already exist: no change')
anchor = '      tasks:\n        - task_key: setup\n'
assert text.count(anchor) == 1, 'unexpected jobs.yml: stop and ask the trainer'
block = '''      # Tell the person who deployed when a run fails or runs long.
      email_notifications:
        on_failure:
          - ${workspace.current_user.userName}
        on_duration_warning_threshold_exceeded:
          - ${workspace.current_user.userName}
      # The duration warning email needs a limit to compare with.
      health:
        rules:
          - metric: RUN_DURATION_SECONDS
            op: GREATER_THAN
            value: ${var.duration_warning_seconds}
'''
p.write_text(text.replace(anchor, block + anchor), encoding='utf-8')
print('jobs.yml updated')
PY
```

**Expected:** `jobs.yml updated`.

<details>
<summary><b>Why there is no Success email</b></summary>

An email for every good run trains people to ignore email. Send mail for things that need an action.

</details>

### Step 5 — Deploy and check the job

**Who:** you.  
**Starting state:** both files are changed. No `[s26 …]` job exists.  
**Why:** a setting in a file does nothing until it is deployed, so you read it back from the workspace.

1. Validate the bundle for today's target:  
   *It checks the files before anything is created.*

```bash
cd /d/TG117/Work/s26-monitoring/code
databricks bundle validate -t s26_ops -p FREE
```

**Expected:** `Validation OK!`

2. Deploy with a 60-second limit:  
   *A very low limit, only for class, so you see the warning today.*

```bash
cd /d/TG117/Work/s26-monitoring/code
databricks bundle deploy -t s26_ops -p FREE --var="duration_warning_seconds=60"
```

**Expected:** the output ends with `Deployment complete!`

3. Read the settings back from the deployed job:

```bash
cd /d/TG117/Work/s26-monitoring/code
JOB_ID=$(databricks bundle summary -t s26_ops -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["resources"]["jobs"]["ecomsphere_pipeline"]["id"])' | tr -d '\r')
databricks jobs get "$JOB_ID" -p FREE -o json | python -c '
import json,sys
s=json.load(sys.stdin)["settings"]
print(s["name"])
print("schedule:", s["schedule"]["pause_status"])
for event, who in s["email_notifications"].items():
    if isinstance(who, list): print(event, "->", ", ".join(who))
print(s["health"]["rules"])'
```

**Expected:** the job name starts with `[s26`, the schedule is `PAUSED`, both `on_failure` and `on_duration_warning_threshold_exceeded` show your address, and the rule shows `RUN_DURATION_SECONDS`, `GREATER_THAN`, `60`.

4. In the workspace, select **Jobs & Pipelines**, open the `[s26 …] ecomsphere-session17-pipeline` job, and find **Job notifications** in the **Job details** panel on the right.  
   *Seeing it here helps you explain it to others. Change it in the file, not here.*

**Expected:** your address, for failure and duration warning.

---

## Part C — Watch a run

### Step 6 — Start run 1

**Who:** you.  
**Starting state:** the job is deployed and has never run.  
**Why:** one good run shows what normal looks like, and it creates the audit table.

1. Start batch 1 and do not wait for it:  
   *It takes about 5 minutes. You use that time in the next step.*

```bash
cd /d/TG117/Work/s26-monitoring/code
databricks bundle run -t s26_ops -p FREE --no-wait ecomsphere_pipeline --params batch=1,demo_fail=NO
```

**Expected:** a run URL. Open it.

### Step 7 — Find the tasks that decide the result

**Who:** you.  
**Starting state:** run 1 is running.  
**Why:** an email depends on the run's result, and only some tasks decide that result.

1. On the run page, look at the **Graph** view and write down the tasks that have no arrow going out.

**Expected:** `quarantine_report` and `record_failure`. They are the **leaf tasks**.

2. Read this table and predict: if `reconciliation` fails, what is the result of the run?

| Run result | When | Which email |
|---|---|---|
| **Succeeded** | Nothing failed | Success |
| **Succeeded with failures** | A task failed, but every leaf task succeeded | Success, **not** Failure |
| **Failed** | A leaf task failed or could not run | Failure |

**Expected:** **Failed**. `record_failure` succeeds, but `quarantine_report` cannot run, because the tasks before it did not succeed. You check this in Step 12.

> [!IMPORTANT]
> Picture this job with `record_failure` as its only leaf task. It would end **Succeeded with failures** after a real failure, and the Failure email would never arrive. Check the leaf tasks of every job that you expect to email you.

### Step 8 — Read the good run

**Who:** you.  
**Starting state:** run 1 is finished or nearly finished.  
**Why:** you cannot spot a strange run until you have read a normal one.

1. Refresh the run page until the run shows **Succeeded**.
2. Select the `reconciliation` task and read its output.

**Expected:** a line that starts with `PASS: trusted lines=2; revenue=220.00; current rejects=0`.

3. Check your inbox, including the spam folder.  
   *The run took longer than your 60-second limit.*

**Expected:** one email from Databricks that warns about the duration of this job.

> [!NOTE]
> If no email arrives after 5 minutes, carry on. The run page still shows everything. Tell the trainer at the end.

4. In the **SQL Editor**, run this query, which reads the audit row and the watermark:

```sql
SELECT a.status, a.batch, a.trusted_lines, a.revenue, a.rejects,
       w.last_committed_batch, w.pending_batch
FROM cl_ex_26.ecomsphere17_s26_governance.pipeline_run_audit a
CROSS JOIN (
  SELECT DISTINCT last_committed_batch, pending_batch
  FROM cl_ex_26.ecomsphere17_s26_meta.cdc_watermark
) w
ORDER BY a.start_time;
```

**Expected:** one row: `SUCCESS`, batch 1, 2 lines, 220.00, 0 rejects, committed batch 1, pending empty (`null`).

---

## Part D — Switch on a failure

### Step 9 — Start run 2 with a failure switched on

**Who:** you.  
**Starting state:** batch 1 is committed.  
**Why:** you test an alarm on purpose, so you trust it when the failure is real.

> [!NOTE]
> `demo_fail=YES` is a teaching switch from Session 20. It makes `reconciliation` fail before anything is committed. Replaying batch 1 is allowed and changes no totals.

1. Start the run:

```bash
cd /d/TG117/Work/s26-monitoring/code
databricks bundle run -t s26_ops -p FREE --no-wait ecomsphere_pipeline --params batch=1,demo_fail=YES
```

2. Open the run URL, then carry on with the next step.  
   *The run takes about 10 minutes. You come back to it in Step 12.*

**Expected:** the run page shows the tasks starting.

## Part E — While run 2 runs, catch the run that never happens

### Step 10 — Ask how old the data is

**Who:** you.  
**Starting state:** run 1 succeeded, and run 2 is still running.  
**Why:** no failure email comes from a job that never starts, so something else must check the data's age.

1. In the **SQL Editor**, run this query, which counts the minutes since the last successful run:

```sql
SELECT coalesce(timestampdiff(MINUTE, max(end_time), current_timestamp()), 999999) AS minutes_since_success
FROM cl_ex_26.ecomsphere17_s26_governance.pipeline_run_audit
WHERE status = 'SUCCESS';
```

**Expected:** one small number, the minutes since run 1 ended. `999999` would mean that no run has ever succeeded.

<details>
<summary><b>Why not use the watermark timestamp</b></summary>

The watermark values come from the sample data, so they are the same whenever you run the lab. The audit `end_time` is the real clock time of the run. In a real system you also check the newest business timestamp in the data.

</details>

### Step 11 — Create the freshness alert

**Who:** you.  
**Starting state:** the query returns a small number.  
**Why:** an alert runs that query for you on a schedule and emails you when the answer is bad.

1. Select **Alerts** in the left sidebar, then **Create Alert**.
2. Give the alert the name `EcomSphere freshness`, at the top of the page.
3. Paste this query into the alert's query editor:

```sql
SELECT coalesce(timestampdiff(MINUTE, max(end_time), current_timestamp()), 999999) AS minutes_since_success
FROM cl_ex_26.ecomsphere17_s26_governance.pipeline_run_audit
WHERE status = 'SUCCESS';
```

4. Select your SQL warehouse, then **Run all**.
5. Under **Condition**, set: first row of `minutes_since_success`, operator `>`, static value `60`.  
   *The job's schedule, when active, runs every 30 minutes.*
6. Select **Test condition**.

**Expected:** the result is **OK**, because your last run is recent.

7. Select the calendar icon, set the schedule to every 5 minutes, and save the schedule.
8. Under **Notifications**, search for your own user name and select it. Then select **View alert** to save the alert.

**Expected:** the alert page opens, with **Run now** and **Edit** at the upper right.

---

## Part F — Find the failure, repair it, and ring the alarm

### Step 12 — Find the cause

**Who:** you.  
**Starting state:** run 2 has ended.  
**Why:** the email says that something broke. The task output says what.

1. Refresh the run page of run 2.

**Expected:** `reconciliation` is red, `record_failure` is green, `quarantine_report` did not run, and the run is **Failed**.

2. Select the red `reconciliation` task and read the error.

**Expected:** `SESSION20_DEMO_FAILURE`. The task ran twice, because it has one retry.

3. Read the same error from Git Bash:  
   *Useful when you cannot open the workspace, and for scripts.*

```bash
cd /d/TG117/Work/s26-monitoring/code
JOB_ID=$(databricks bundle summary -t s26_ops -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["resources"]["jobs"]["ecomsphere_pipeline"]["id"])' | tr -d '\r')
RUN_ID=$(databricks jobs list-runs --job-id "$JOB_ID" --limit 1 -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)[0]["run_id"])' | tr -d '\r')
TASK_RUN_ID=$(databricks jobs get-run "$RUN_ID" -p FREE -o json | python -c 'import json,sys; print([t["run_id"] for t in json.load(sys.stdin)["tasks"] if t["task_key"]=="reconciliation"][-1])' | tr -d '\r')
databricks jobs get-run-output "$TASK_RUN_ID" -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin).get("error","no error text")[:200])'
```

**Expected:** a line that contains `SESSION20_DEMO_FAILURE`.

4. Check your inbox.

**Expected:** an email that says the run failed, with a link to it. You may also see a duration warning for this run.

### Step 13 — Read what the failure left behind

**Who:** you.  
**Starting state:** run 2 is **Failed**.  
**Why:** before you repair anything, you need to know whether bad data was committed.

1. In the **SQL Editor**, run this query:

```sql
SELECT a.status, a.batch, a.error_message,
       w.last_committed_batch, w.pending_batch
FROM cl_ex_26.ecomsphere17_s26_governance.pipeline_run_audit a
CROSS JOIN (
  SELECT DISTINCT last_committed_batch, pending_batch
  FROM cl_ex_26.ecomsphere17_s26_meta.cdc_watermark
) w
ORDER BY a.start_time;
```

**Expected:** two rows. The newer one is `FAILED` with `Inspect failed task output in Jobs UI`. Committed batch is still 1 and pending batch is 1, which means batch 1 was started again and not committed.

2. Note that the audit row does not hold the real error.  
   *It points you to the task output, which you read in Step 12.*

### Step 14 — Repair the run

**Who:** you.  
**Starting state:** run 2 is **Failed**, and pending batch is 1.  
**Why:** a repair runs only what failed, so the good tasks are not paid for twice.

1. Repair run 2 with the failure switched off:  
   *The command waits until the repaired run ends.*

```bash
cd /d/TG117/Work/s26-monitoring/code
JOB_ID=$(databricks bundle summary -t s26_ops -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["resources"]["jobs"]["ecomsphere_pipeline"]["id"])' | tr -d '\r')
RUN_ID=$(databricks jobs list-runs --job-id "$JOB_ID" --limit 1 -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)[0]["run_id"])' | tr -d '\r')
databricks jobs repair-run -p FREE --json "{\"run_id\": $RUN_ID, \"rerun_all_failed_tasks\": true, \"job_parameters\": {\"batch\": \"1\", \"demo_fail\": \"NO\"}}" > /dev/null && echo "repair finished"
```

**Expected:** `repair finished`, after about a minute. On the run page, the run is **Succeeded** and shows a repair in its history.

2. In the **SQL Editor**, run this query:

```sql
SELECT a.status, a.batch, a.trusted_lines, a.revenue, a.rejects,
       w.last_committed_batch, w.pending_batch
FROM cl_ex_26.ecomsphere17_s26_governance.pipeline_run_audit a
CROSS JOIN (
  SELECT DISTINCT last_committed_batch, pending_batch
  FROM cl_ex_26.ecomsphere17_s26_meta.cdc_watermark
) w
ORDER BY a.start_time;
```

**Expected:** two rows, both `SUCCESS`, each with 2 lines, 220.00, and 0 rejects. Committed batch 1, pending `null`.

<details>
<summary><b>Where did the FAILED status go?</b></summary>

The repair is part of the same run, with the same `run_id`, so the application updates the same audit row. The audit table shows the latest state of each run. The job run page keeps the history of each attempt.

</details>

### Step 15 — Make the alert fire

**Who:** you.  
**Starting state:** the alert is saved with the limit `60`, and the repaired run succeeded.  
**Why:** an alarm that has never rung is not proven.

1. Select **Edit**, change the static value from `60` to `1`, and save.  
   *Now any run older than one minute counts as too old.*
2. Select **Run now**.

**Expected:** the status is `TRIGGERED`. If it is `OK`, your last run ended less than two minutes ago: wait two minutes and select **Run now** again.

3. Check your inbox.

**Expected:** an alert email. If none arrives after the next scheduled run, 5 minutes at most, carry on and tell the trainer.

> [!IMPORTANT]
> The alert wakes the SQL warehouse every 5 minutes, which uses your quota. Do the cleanup now.

---

## After class

### Step 16 — Clean up

**Who:** you.  
**Starting state:** one alert, two jobs, and the data in `cl_ex_26`.  
**Why:** a forgotten alert keeps using compute and keeps sending email.

1. Delete the alert:  
   *The block finds it by its name and deletes only that one.*

```bash
ALERT_ID=$(databricks alerts-v2 list-alerts -p FREE -o json | python -c 'import json,sys; print(next((a["id"] for a in json.load(sys.stdin) if a["display_name"]=="EcomSphere freshness"), ""))' | tr -d '\r')
[ -n "$ALERT_ID" ] && databricks alerts-v2 trash-alert "$ALERT_ID" -p FREE && echo "alert deleted" || echo "no alert with that name"
```

**Expected:** `alert deleted`.

2. Remove today's jobs and deployed files:  
   *The data stays. The jobs and their run history go.*

```bash
cd /d/TG117/Work/s26-monitoring/code
databricks bundle destroy -t s26_ops -p FREE
```

3. Read the list of what will be deleted, then type `y`.

**Expected:** `Destroy complete!`

> [!CAUTION]
> The next statements delete today's tables. Check that every line says `cl_ex_26.ecomsphere17_s26_` before you run them.

4. Optional: remove today's data in the **SQL Editor**:

```sql
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_source CASCADE;
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_bronze CASCADE;
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_silver CASCADE;
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_gold CASCADE;
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_quarantine CASCADE;
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_governance CASCADE;
DROP SCHEMA IF EXISTS cl_ex_26.ecomsphere17_s26_meta CASCADE;
```

### Start again

1. If the alert exists, delete it with item 1 of Step 16.
2. If the job exists, run `databricks bundle destroy -t s26_ops -p FREE` in `/d/TG117/Work/s26-monitoring/code`.
3. Run the seven `DROP SCHEMA` statements in item 4 of Step 16.
4. Use a new folder, `/d/TG117/Work/s26-monitoring-2`, in Step 1 and in every later `cd`.

## Check your understanding

1. A task fails, but the only leaf task succeeds. Which email arrives?
2. The schedule is paused by mistake for a week. Which of today's signals tells you?
3. After a repair, where can you still see that the run failed once?

<details>
<summary><b>Answers</b></summary>

1. A **Success** email, if you asked for one. The run is **Succeeded with failures**, so no Failure email is sent.
2. Only the freshness alert. No run means no job email.
3. In the run's repair history on the job run page. The audit row now says `SUCCESS`.

</details>

## FAQ

<details>
<summary><b>Do I get one email for every retry?</b></summary>

No. A job-level email is not sent when a failed task is retried. It is about the run. Task notifications exist if you need each attempt.

</details>

<details>
<summary><b>Can the job send the message to Slack or Teams?</b></summary>

Yes, through a notification destination that a workspace administrator sets up. A team usually sends failures to a shared channel or a paging tool, so it does not depend on one inbox. Free Edition limits outbound internet access, so this class does not build it.

</details>

<details>
<summary><b>Does Databricks keep a history of all runs for reports?</b></summary>

The job pages keep 60 days. For longer history, Databricks has system tables under `system.lakeflow`, which need the right access and can be up to an hour behind. They are not part of today's exercise.

</details>

<details>
<summary><b>Should the alert limit be exactly the schedule interval?</b></summary>

No. Leave room for one slow or queued run. With a 30-minute schedule, a limit of about 60 minutes means two runs in a row were missed.

</details>

## References

- [Add notifications on a job](https://docs.databricks.com/aws/en/jobs/notifications)
- [Monitor Lakeflow Jobs](https://docs.databricks.com/aws/en/jobs/monitor)
- [Databricks SQL alerts](https://docs.databricks.com/aws/en/sql/user/alerts/)
- [Create an alert](https://docs.databricks.com/aws/en/sql/user/alerts/create)
