# Session 25 — Automated data quality and release validation

**60 minutes · GitHub Actions, GitHub CLI, Databricks CLI, Databricks bundle, Databricks SQL API**

## Today at a glance

**The problem**

- Your unit tests pass, and your release still can be wrong. The tests never run the pipeline, so they never see the data.
- Session 24 moved a commit ID from Dev to Test, but nothing checked what that commit produced.

**What you build**

- A workflow, `S25 Validate`, that takes one commit ID, deploys it to Test, runs two batches of data, and compares the results with numbers written down in advance.
- A **commit status** on that commit. `success` means validated. `failure` means not validated. A small gate script reads it and refuses a commit that did not pass.

**What is a commit ID (SHA)?**

- Git gives every saved version of your code a **commit ID**, also called the **SHA**. It has 40 characters of letters and digits.
- Two commits with the same ID hold exactly the same files. Today the commit ID is also the thing you validate and the thing the gate judges.
- The code calls it `release_sha` (the bundle variable and the job tag) and `GITHUB_SHA` or `COMMIT_ID` (workflow variables). All of them hold a commit ID.

**What you will see**

| Run | What happens | Result |
|---|---|---|
| Release 1 merged | The pull request runs the 14 tests | Green |
| Release 1 validated | Test is reset, batch 1 and batch 2 run. You make Release 2 while it runs | Batch 1: 2 lines, 220, 0 rejects. Batch 2: 3 lines, 330, 2 rejects. Status `success` |
| Release 2 merged | A one-line change loosens a quality rule. The pull request runs the same 14 tests | Still green |
| Release 2 validated | Batch 2 lets a bad order through | 4 lines, 440, 0 rejects. Status `failure`. The gate says `REFUSED` |
| Release 3 validated | The change is reverted | The numbers match again. Status `success` |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. Green unit tests.** Sessions 19 and 24. | The tests run on every pull request. | They never run the pipeline. Wrong data can pass them (Step 14). |
| **2. Run the pipeline on Test by hand and read the result.** Discussed in Part A. | A person starts the job and looks at the tables. | Nobody can repeat it the same way, and nothing records which commit it proved. |
| **3. A workflow validates one commit ID and records the result on it.** Steps 7–20. | The workflow deploys the commit, runs both batches, compares fixed numbers, and sets a commit status. | One workspace, one token, and a small set of checks. A team adds more checks and separate identities (Sessions 27 and 28). |

| Time | What you do | Section |
|---|---|---|
| Before class | Copy the baseline, create your repository, a token, and the Test catalog | [Steps 1–5](#before-class) |
| 0–5 min | Learn what Test must hold | [Part A](#part-a--know-what-test-must-hold) |
| 5–15 min | Add the Test target and the three helper scripts | [Part B](#part-b--add-the-test-target-and-the-helper-scripts) |
| 15–25 min | Build the workflow and merge Release 1 | [Part C](#part-c--build-the-workflow-and-merge-release-1) |
| 25–45 min | Start Release 1's validation, make and merge Release 2 while it runs, read Release 1's result | [Part D](#part-d--validate-release-1-and-prepare-release-2-while-it-runs) |
| 45–65 min | Make Release 3 while Release 2 is validated, then read the failure and see the gate refuse it | [Part E](#part-e--fix-release-2-while-test-judges-it) (Steps 17–18) |
| After class | Release 3's validation ends about 20 minutes after Release 2's. Read it, ask the gate, and clean up | Steps 19–20 |

> [!NOTE]
> One Test can hold one validation at a time. Each takes about 20 minutes, so the three runs go one after the other. You do not wait for them: you work while they run.

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s24-environment-promotion/code/     existing: the source of your copy

Your working folder and private repository: /d/TG117/Work/s25-validation
├── .github/workflows/
│   └── s25-validate.yml                NEW (Step 10): tests on pull requests, validation by hand
├── scripts/                            NEW: kept outside code/, so the code under test cannot change them
│   ├── s25_check.py                    NEW (Step 8): reads Test and compares the numbers
│   ├── s25_gate.py                     NEW (Step 9): asks whether a commit ID may move on
│   └── s25_run.sh                    NEW (Step 9): starts a validation, or waits for one
└── code/                               NEW: a copy of s24-environment-promotion/code
    ├── databricks.yml                  MODIFIED (Step 7): target s25_test
    ├── notebooks/ecomsphere/silver.py  changed in Release 2, changed back in Release 3
    └── tests/                          existing (14 tests)
```

| Object | What it is | Why it exists |
|---|---|---|
| `tg117-s25-validation` | A private GitHub repository created for this session | Holds the workflow, the secret, the commit statuses, and the runs, apart from the course repository |
| `s25_test` | A bundle target | The Test environment for today, with its own catalog `cl_ex_25_test` |
| `s25-validate.yml` | A workflow, `S25 Validate` | Runs the tests on a pull request. Validates one commit ID on Test when you start it |
| `s25_check.py` | A Python script | Reads Test through the SQL API and compares it with the expected numbers |
| `s25_gate.py` | A Python script | Reads the commit status and says `ACCEPTED` or `REFUSED` |
| `s25_run.sh` | A shell script | Starts the workflow for one commit ID, or waits for a run that was started |
| `release-validation` | A commit status name | Records on the commit whether it was validated |

| Term | What it means |
|---|---|
| **Validation** | Running the real pipeline on Test for one commit ID and comparing the data with numbers written down in advance. |
| **Expected numbers** | The trusted sales lines, the revenue, and the current rejects that Test must hold after each batch. |
| **Batch 1, batch 2** | Two simulated loads of source data. Batch numbers only simulate data arriving. |
| **Reject** | A source row that fails a quality rule. It goes to quarantine and not to trusted data. |
| **Commit status** | A label that GitHub keeps on one commit ID. Here: `release-validation` with a state `success` or `failure`. |
| **Gate** | A check that decides whether a commit ID may move to the next stage. Here: `s25_gate.py`. |
| **SQL warehouse** | A Databricks compute resource that answers SQL. The check script uses it to read the tables. Free Edition gives you one. |
| **Release 1, 2, 3** | The commit that appears on `main` when each pull request merges. |
| **Runner** | The machine that runs a workflow job. Here it is `runs-on: ubuntu-latest`. |

```mermaid
flowchart LR
 A[Commit ID] --> B[Tests on that commit]
 B --> C[Deploy to Test]
 C --> D[Reset Test]
 D --> E[Run batch 1, check numbers]
 E --> F[Run batch 2, check numbers]
 F -->|all match| G[Status: success]
 E -->|any mismatch| H[Status: failure]
 F -->|any mismatch| H
 G --> I[Gate: ACCEPTED]
 H --> J[Gate: REFUSED]
```

A GitHub workflow is not a Databricks job. The workflow runs commands on a GitHub runner. Those commands start the Databricks job on Test and read its tables. The EcomSphere schedule stays **PAUSED**. Today does not change ingestion, watermarks, or the 50 quality rules. Release 2 changes one rule on purpose and Release 3 changes it back.

<details>
<summary><b>If you took Session 24: what changes</b></summary>

- You start from the finished Session 24 code, `s24-environment-promotion/code`, in a new working folder with a new private repository.
- There is one new target, `s25_test`, with its own catalog, `cl_ex_25_test`, so nothing from Session 24 is touched.
- There is no Dev workflow today. Session 24 built the gate that moves a commit from Dev to Test. Today's workflow checks what a commit does on Test.
- Session 24 never started a job. Today's workflow starts the pipeline job on Test.
- The token, the pinned CLI version 0.298.0, and the paused schedule work as before.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | An isolated learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Accounts | A GitHub account, with `gh auth login` already done, and your Databricks workspace account | github.com and your Databricks account |
| Tools | Git Bash, Python 3.10 or newer, GitHub CLI (`gh`), Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| Course clone | `/d/TG117/Projects/ecomsphere-databricks`, with the folder `s24-environment-promotion/code` | Step 1 |
| Credential | A short-lived Databricks token for your lab identity | Step 3 |
| Catalog | `cl_ex_25_test`, created by you | Step 5 |
| SQL warehouse | The one your workspace already has | Step 5 |
| Data | Simulated data only. The pipeline runs on Test and nowhere else. | — |

If your workspace does not allow tokens, stop at Step 3 and ask the trainer. Do not bypass the restriction. If it does not allow catalogs, ask the trainer for one you may use and replace `cl_ex_25_test` in the lesson.

---

## Before class

### Step 1 — Copy the baseline into a new working folder

**Who:** you.  
**Starting state:** you have a clone of the course repository at `/d/TG117/Projects/ecomsphere-databricks`, or no clone yet. `/d/TG117/Work/s25-validation` does not exist.  
**Why:** a separate folder with its own repository means nothing you do today can clash with the course repository.

> [!WARNING]
> Never use `git reset`, `git clean`, or `--force` to make an update work. If a command below stops, stop too and ask the trainer.

1. First time only: in Git Bash, clone the course repository.

```bash
cd /d/TG117/Projects
git clone https://github.com/tg117official/ecomsphere-databricks.git
```

2. Update the clone without a merge commit and check the source folder:  
   *`--ff-only` stops instead of creating a merge if your local `main` has commits of its own.*

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git switch main
git fetch origin
git merge --ff-only origin/main
git status -sb
ls -d s24-environment-promotion/code
```

**Expected:** `Already up to date.` or a fast-forward, the line `## main...origin/main`, and the line `s24-environment-promotion/code`. If you read `Not possible to fast-forward`, stop and ask the trainer.

3. Create the working folder and make it a Git repository:

```bash
mkdir -p /d/TG117/Work/s25-validation
cd /d/TG117/Work/s25-validation
git init -b main
```

**Expected:** `Initialized empty Git repository` or `Reinitialized existing Git repository`.

4. Copy the Session 24 code into `code`:  
   *The command stops if `code` exists, so a repeat never overwrites your work.*

```bash
cd /d/TG117/Work/s25-validation
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s24-environment-promotion/code code
ls code
```

**Expected:** the names `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

5. Run the tests and check the starting state:  
   *The first line prints only the test summary. The three `grep -c` lines count the `promo_test` target, any `s25` target, and the `release_sha` variable.*

```bash
cd /d/TG117/Work/s25-validation/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
grep -c '^  promo_test:' databricks.yml
grep -c '^  s25_test:' databricks.yml
grep -c '^  release_sha:' databricks.yml
grep -A 3 '^      schedule:' resources/jobs.yml
```

**Expected:** `Ran 14 tests` and `OK`. Then `1`, `0`, and `1`. Then the schedule block, which ends with `pause_status: PAUSED`. If anything differs, do not edit. Use **Start again**.

### Step 2 — Create your private repository

**Who:** you.  
**Starting state:** `/d/TG117/Work/s25-validation` holds `code` and has no commit and no remote.  
**Why:** workflows, secrets, commit statuses, and runs live in a repository you own. One command creates it and uploads your first commit.

> [!NOTE]
> A private repository uses your account's monthly Actions minutes. Each validation run takes several minutes of runner time, and you start three.

1. In Git Bash, check that Git knows your name and email:  
   *Git needs both to make a commit.*

```bash
git config user.name
git config user.email
```

**Expected:** two lines. If one is empty, run `git config --global user.name "<your name>"` or `git config --global user.email "<your email>"` with your own values.

2. Commit the copy:  
   *Later changes then show only what you edit.*

```bash
cd /d/TG117/Work/s25-validation
git add code
git commit -m "Start Session 25 from s24-environment-promotion/code"
git log -1 --oneline
```

**Expected:** the last line reads `... Start Session 25 from s24-environment-promotion/code`.

3. Check that your GitHub token may push workflow files:  
   *Without the `workflow` scope, GitHub refuses a push that adds a workflow.*

```bash
gh auth status
```

**Expected:** the token scopes include `workflow`. If not, run `gh auth refresh -s workflow` and check again.

4. Create the private repository, add it as `origin`, and push:  
   *Run it from the working folder, so `gh` uses it and not the course repository.*

```bash
gh repo create tg117-s25-validation --private --source=. --remote=origin --push
```

**Expected:** a link to `https://github.com/<your-user>/tg117-s25-validation`. If the name already exists, use `tg117-s25-validation-2` here and wherever the lesson says `tg117-s25-validation`.

5. Check the repository:

```bash
gh repo view --json nameWithOwner,visibility --jq '.nameWithOwner + " " + .visibility'
git remote -v
```

**Expected:** `<your-user>/tg117-s25-validation PRIVATE`, and `origin` pointing at it.

<details>
<summary><b>Do item 4 in the browser instead</b></summary>

1. In GitHub, select **+** (top right) → **New repository**.
2. Enter the name `tg117-s25-validation` and select **Private**.
3. Leave **Add a README file**, **.gitignore**, and **license** off, then select **Create repository**.
4. In Git Bash, run `git remote add origin https://github.com/<your-user>/tg117-s25-validation.git`, then `git push -u origin main`. Replace the placeholder first.

</details>

### Step 3 — Create a token

**Who:** you, with a workspace administrator if your policy needs one.  
**Starting state:** you can sign in on your laptop. A GitHub runner has no Databricks login.  
**Why:** a runner starts fresh, cannot open a browser, and needs its own authorized identity to deploy and to run jobs.

> [!CAUTION]
> Never paste a token into YAML, a notebook, a command, chat, or Git. Do not show the token screen while you share your screen.

> [!WARNING]
> If the token page is missing or the token is rejected, stop. Do not bypass the restriction. Do not export a cached browser-login token.

> [!NOTE]
> Create the token on the day of class. A token that has expired makes the first run fail with a 401 error.

1. In Git Bash, check your laptop sign-in:  
   *This proves the profile works before you create a second credential.*

```bash
databricks --version
databricks current-user me -p FREE -o json
```

**Expected:** a CLI version of 0.298.0 or newer, and your identity with your `userName`. Do not share this output.

2. If your sign-in has expired, run `databricks auth login --profile FREE --host <your-workspace-url>`. Replace the placeholder first.
3. In Databricks, open the user menu (top right) → **Settings** → **Developer** → **Access tokens** → **Manage**.
4. Select **Generate new token** if the page shows it and your policy allows it.
5. Name the token `session25-validate-lab`.  
   *The name tells you which token to revoke in Step 20.*
6. Set a lifetime of two days, or the nearest value your workspace allows.
7. Copy the token into a password manager. You paste it in Step 4.

### Step 4 — Add the variables and the secret

**Who:** you.  
**Starting state:** your repository `tg117-s25-validation` exists and has no variables or secrets. You have a token.  
**Why:** the runner cannot see your laptop. Variables hand it the settings, and one secret hands it the token.

1. In Git Bash, set the switch. It stays `false` until Step 13:  
   *While it is `false`, the validation job is skipped and cannot use the token.*

```bash
cd /d/TG117/Work/s25-validation
gh variable set VALIDATE_ENABLED --body false
```

2. Set your Databricks user name:  
   *The workflow checks that the token belongs to this user before it deploys.*

```bash
EXPECTED_USER="$(databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])')"
gh variable set VALIDATE_EXPECTED_USER --body "$EXPECTED_USER"
```

3. Set the workspace address. Copy the start of your workspace address from the browser, such as `https://<your-workspace>.cloud.databricks.com`. It has no `/` path after it. Replace the placeholder first:  
   *The runner needs the address to find your workspace.*

```bash
gh variable set DATABRICKS_HOST --body "<your-workspace-address>"
```

> [!CAUTION]
> The token goes in **Secrets**, never in **Variables**. Variable values show in plain text.

4. Store the token as a secret. The prompt hides what you paste:  
   *`unset` removes the token from your shell afterwards.*

```bash
read -rs -p "Paste the token (hidden): " DBX_TOKEN; echo
printf '%s' "$DBX_TOKEN" | gh secret set DATABRICKS_TOKEN
unset DBX_TOKEN
```

5. List the names you added:

```bash
gh variable list
gh secret list
```

**Expected:** the variables `VALIDATE_ENABLED`, `VALIDATE_EXPECTED_USER`, and `DATABRICKS_HOST`, and the secret name `DATABRICKS_TOKEN`. GitHub never shows the secret value.

<details>
<summary><b>Do items 1–4 in the browser instead</b></summary>

1. In GitHub, open your repository `tg117-s25-validation` → **Settings** → **Secrets and variables** → **Actions**.
2. Select the **Variables** tab, then **New repository variable**. Add `VALIDATE_ENABLED` with the value `false`, `VALIDATE_EXPECTED_USER` with your `userName`, and `DATABRICKS_HOST` with the workspace address.
3. Select the **Secrets** tab, then **New repository secret**. Name it `DATABRICKS_TOKEN`, paste the token, and select **Add secret**.
4. To change a variable later, select the pencil icon next to it. To delete a secret, select the bin icon next to it.

</details>

### Step 5 — Create the Test catalog and find the SQL warehouse

**Who:** you.  
**Starting state:** you are signed in on your laptop with the profile `FREE`. The catalog `cl_ex_25_test` does not exist.  
**Why:** today's pipeline writes its tables into this catalog, and the check script reads them through a SQL warehouse. You find a missing piece now and not in the middle of a run.

> [!NOTE]
> Creating a catalog needs a permission your workspace may restrict. `databricks catalogs create` does not work on a workspace with Default Storage, so the catalog is created with SQL. If SQL fails, use the browser steps below the list, or ask the trainer.

1. In Git Bash, list your SQL warehouses:  
   *The SQL that creates the catalog needs a warehouse. The check script reads Test through one too.*

```bash
databricks warehouses list -p FREE
```

**Expected:** at least one row, such as `Serverless Starter Warehouse`. It may show `STOPPED`: the next command starts it. If the list is empty, open **SQL Warehouses** in Databricks and create or start one, then run the command again.

2. Create the catalog with SQL:  
   *Test gets its own catalog, so today's data never mixes with Session 24. `MSYS_NO_PATHCONV=1` stops Git Bash from rewriting the `/api/...` path.*

```bash
WAREHOUSE_ID="$(databricks warehouses list -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')"
MSYS_NO_PATHCONV=1 databricks api post /api/2.0/sql/statements -p FREE --json "{\"warehouse_id\":\"$WAREHOUSE_ID\",\"statement\":\"CREATE CATALOG IF NOT EXISTS cl_ex_25_test\",\"wait_timeout\":\"50s\"}" | python -c 'import json,sys; print(json.load(sys.stdin)["status"]["state"])'
```

**Expected:** `SUCCEEDED`. A stopped warehouse can take a minute to start. If you read `PENDING`, wait a minute and go to item 3.

3. Check that the catalog exists:

```bash
databricks catalogs get cl_ex_25_test -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["name"])'
```

**Expected:** `cl_ex_25_test`. If it says the catalog does not exist, run item 2 again.

<details>
<summary><b>Create the catalog in the browser instead</b></summary>

1. In Databricks, select **Catalog** → **Catalogs** → **Create catalog**.
2. Choose **Standard**, enter the name `cl_ex_25_test`, and use the workspace's default storage.
3. Select **Create**, and check that the name appears in the catalog list.

</details>

---

## Part A — Know what Test must hold

Read the tables, then do Step 6.

| Question | Today's answer |
|---|---|
| What does a green unit test prove? | The Python helpers work on small inputs. |
| What does it not prove? | That the pipeline, run on real tables, produces the right data. |
| What proves the data? | Run the pipeline on Test and compare the tables with numbers written down in advance. |

**Approach 2, by hand:** a person starts the job on Test and reads the tables. It works once. It breaks when the person forgets which commit was deployed, or reads the wrong number, or does it differently next week. Today a workflow does the same thing the same way every time.

| After | Trusted sales lines | Revenue (INR) | Current rejects | Why |
|---|---:|---:|---:|---|
| Batch 1 | 2 | 220 | 0 | Two orders with one line each. Each line is worth 110. |
| Batch 2 | 3 | 330 | 2 | One new valid order adds 110. One new order has a wrong total (999 instead of 110). The order and its line go to quarantine. |

| Rule of validation | Why |
|---|---|
| Start from a clean Test every time | The batches must run in order. A clean start makes the result repeatable. |
| Write the expected numbers outside the code under test | If the code could edit its own expected numbers, a bad release could make itself pass. |
| Validate a commit ID, not a branch name | `main` moves. A commit ID always points to the same files. |
| Record the result on the commit | Then any later stage can ask whether this exact commit passed. |

### Step 6 — Find the expected numbers and the rule in the code

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s25-validation` on `main`. The code is the Session 24 code, unchanged.  
**Why:** you open the three places Release 2 will touch, so the later failure is not a surprise.

1. In Git Bash, find the numbers that the job's own check uses:  
   *`grep -n` prints the line with its number.*

```bash
cd /d/TG117/Work/s25-validation
grep -n '^EXPECTED' code/notebooks/ecomsphere/fixtures.py
```

**Expected:** one line, `EXPECTED = {1: (2, 220, 0, 1, 2), 2: (3, 330, 2, 2, 3), 3: (4, 440, 0, 3, 3)}`. Read each tuple as: trusted lines, revenue, rejects, events, customer versions. Today's workflow checks the first three of batch 1 and batch 2.

2. Find where the job compares its data with those numbers:

```bash
grep -n 'def reconcile\|Fixture check failed' code/notebooks/ecomsphere/operations.py
```

**Expected:** two lines. The job already has its own check, and a failure there stops the job before it commits. The workflow adds a second check that does not live in `code/`.

3. Find the order-total rule that Release 2 will loosen:  
   *`-o` prints only the part that matches.*

```bash
grep -n -o "abs(o.grand_total_amount[^']*'DQ36_ORDER_TOTAL'" code/notebooks/ecomsphere/silver.py
```

**Expected:** one line that ends `>CAST(0.01 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'`. An order whose total differs from its parts by more than 0.01 is rejected. Order `O004` in batch 2 has a total of 999 and is rejected today.

---

## Part B — Add the Test target and the helper scripts

### Step 7 — Add the Test target

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s25-validation` on `main`. `code/databricks.yml` has the targets `dev`, `cd_lab`, `promo_dev`, and `promo_test`, and no `s25_test`.  
**Why:** Test keeps its own catalog, prefix, and job names in one target. Then the workflow cannot send Session 24 data into today's environment.

1. In Git Bash, start the branch for Release 1:  
   *Every change today goes through a branch and a pull request.*

```bash
cd /d/TG117/Work/s25-validation
git switch -c s25-release-1
git branch --show-current
```

**Expected:** `Switched to a new branch 's25-release-1'` and the name `s25-release-1`. If the branch exists, run `git switch s25-release-1`.

> [!WARNING]
> Run the script in item 2 once. It stops if the target already exists, so inspect the file instead of repeating it.

2. Run the script. It adds one target to `code/databricks.yml`, and stops if the file does not have the expected shape:

```bash
cd /d/TG117/Work/s25-validation/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
s = p.read_text(encoding='utf-8')
if '  s25_test:' in s:
    raise SystemExit('The Session 25 target exists; inspect rather than repeat')
if s.count('targets:\n') != 1 or '  promo_test:' not in s:
    raise SystemExit('Unexpected bundle structure; inspect databricks.yml')
if not s.rstrip().endswith('          enabled: true') or not s.endswith('\n'):
    raise SystemExit('Unexpected baseline target; inspect databricks.yml')
with p.open('a', encoding='utf-8', newline='\n') as f:
    f.write('''  s25_test:
    mode: development
    variables:
      catalog: cl_ex_25_test
      prefix: ecomsphere17_s25_test
    presets:
      name_prefix: "[s25-test ${workspace.current_user.short_name}] "
      tags:
        environment: test
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
''')
print('Added the s25_test target')
PY
```

**Expected:** `Added the s25_test target`.

3. Review the change:

```bash
git diff -- databricks.yml
```

**Expected:** the diff shows only the new target `s25_test`. The other targets are unchanged.

4. Validate the target on your laptop:  
   *Validation reads your files and your sign-in. It deploys nothing and starts no job.*

```bash
databricks bundle validate -t s25_test -p FREE
```

**Expected:** `Target: s25_test`, your workspace, a path ending in `/s25_test`, and `Validation OK!`. If it prints an error, read the first error line and open `code/databricks.yml` at that line.

> [!WARNING]
> Validate only. Do not deploy or run from your laptop today, and never use `--force` or `--force-lock`.

<details>
<summary><b>What each key in the new target does</b></summary>

| Key in the file | What it does |
|---|---|
| `mode: development` | Prefixes job names and keeps schedules paused. |
| `variables.catalog`, `variables.prefix` | The catalog and prefix of Test. The job writes only there. The workflow passes only `release_sha`. |
| `presets.name_prefix` | Puts `[s25-test <you>]` in front of every job name. |
| `presets.tags.release_sha` | Tags each job with the commit ID. |
| `bundle.deployment.lock.enabled` | Turns the deployment lock on for this automated target. |

</details>

### Step 8 — Create the check script

**Who:** you.  
**Starting state:** you are on `s25-release-1`. The folder `scripts` does not exist.  
**Why:** this script is the second, independent check. It lives outside `code/`, so a bad release cannot change the numbers it checks against.

1. In Git Bash, confirm the branch and create the folder:  
   *A commit on the wrong branch is the most common mistake. The check stops you before the file is written.*

```bash
cd /d/TG117/Work/s25-validation
git branch --show-current
mkdir -p scripts
```

**Expected:** the name `s25-release-1`. If it shows another name, run `git switch s25-release-1` first.

2. Create `scripts/s25_check.py`. The command does nothing if the file already exists:  
   *One block, one file. It reads Test through the SQL API and prints a pass or fail table.*

```bash
cd /d/TG117/Work/s25-validation
if [ -e scripts/s25_check.py ]; then
  echo "scripts/s25_check.py exists: inspect it, do not overwrite"
else
  cat > scripts/s25_check.py <<'PY'
"""Read Test through the SQL API and compare it with the numbers a release must produce.

Usage: python scripts/s25_check.py has-lab | 1 | 2
Reads DATABRICKS_HOST and DATABRICKS_TOKEN. Uses only the Python standard library.
This file lives outside code/, so the code under test cannot change what it checks.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal

CATALOG = 'cl_ex_25_test'
PREFIX = 'ecomsphere17_s25_test'
# batch: (trusted sales lines, revenue in INR, current rejects)
EXPECTED = {'1': (2, Decimal('220'), 0), '2': (3, Decimal('330'), 2)}


def call(method, path, body=None):
    host = os.environ.get('DATABRICKS_HOST', '').rstrip('/')
    token = os.environ.get('DATABRICKS_TOKEN', '')
    if not host or not token:
        sys.exit('Missing DATABRICKS_HOST or DATABRICKS_TOKEN')
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(host + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        sys.exit(f'Databricks answered {error.code} for {path}: {error.read().decode()[:200]}')


def rows(statement):
    warehouses = call('GET', '/api/2.0/sql/warehouses').get('warehouses', [])
    if not warehouses:
        sys.exit('No SQL warehouse found. Free Edition has one: open SQL Warehouses and start it.')
    answer = call('POST', '/api/2.0/sql/statements', {
        'warehouse_id': warehouses[0]['id'], 'statement': statement,
        'wait_timeout': '50s', 'on_wait_timeout': 'CONTINUE'})
    for _ in range(36):
        state = answer['status']['state']
        if state not in ('PENDING', 'RUNNING'):
            break
        time.sleep(5)
        answer = call('GET', '/api/2.0/sql/statements/' + answer['statement_id'])
    if answer['status']['state'] != 'SUCCEEDED':
        sys.exit('Query failed: ' + str(answer['status'].get('error', answer['status']['state']))[:300])
    return answer.get('result', {}).get('data_array', [])


def table(layer, name):
    return f'`{CATALOG}`.`{PREFIX}_{layer}`.`{name}`'


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    if mode == 'has-lab':
        found = rows(f"SELECT count(*) FROM `{CATALOG}`.information_schema.tables "
                     f"WHERE table_schema = '{PREFIX}_meta' AND table_name = 'lab_owner'")
        print('yes' if int(found[0][0]) > 0 else 'no')
        return
    if mode not in EXPECTED:
        sys.exit('Usage: python scripts/s25_check.py has-lab | 1 | 2')
    fact, rejects = table('gold', 'fact_sales_order_item'), table('quarantine', 'current_rejects')
    found = rows(f'SELECT (SELECT count(*) FROM {fact}), '
                 f'(SELECT coalesce(sum(net_line_amount), 0) FROM {fact}), '
                 f'(SELECT count(*) FROM {rejects})')[0]
    actual = (int(found[0]), Decimal(found[1]), int(found[2]))
    print(f'Batch {mode} on Test ({CATALOG})')
    passed = True
    for label, want, got in zip(('trusted sales lines', 'revenue (INR)', 'current rejects'),
                                EXPECTED[mode], actual):
        ok = want == got
        passed = passed and ok
        print(f'  {label:<20} expected {want}, found {got}  {"OK" if ok else "WRONG"}')
    print('RESULT: ' + ('PASS' if passed else 'FAIL'))
    sys.exit(0 if passed else 1)


main()
PY
fi
```

**Expected:** a new file `scripts/s25_check.py`.

3. Check the syntax and the usage message:  
   *`ast.parse` reads the file without running it. Calling the script with no valid mode prints its usage and stops. Nothing contacts Databricks.*

```bash
python -X utf8 -c "import ast, sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" scripts/s25_check.py && echo "syntax ok"
python -X utf8 scripts/s25_check.py 3
```

**Expected:** `syntax ok`, then `Usage: python scripts/s25_check.py has-lab | 1 | 2`.

<details>
<summary><b>How the check script works</b></summary>

- `rows()` asks the workspace for its first SQL warehouse and sends one query to `/api/2.0/sql/statements`. If the warehouse is still starting, the answer is `PENDING` and the script asks again every 5 seconds, up to 3 minutes.
- `has-lab` asks whether Test already holds an earlier validation (the table `lab_owner`). The workflow resets Test only in that case, because the reset job refuses to run on a namespace that does not exist.
- Mode `1` or `2` reads three numbers from Test: the trusted lines and the revenue from the Gold fact table, and the current rejects from quarantine. It compares each with `EXPECTED` and exits with an error if any differs.
- The script uses only the Python standard library, and it reads the token from the environment. It never prints it.
- `EXPECTED` repeats the numbers of Step 6 on purpose. It is the independent copy.

</details>

### Step 9 — Create the gate script and the start helper

**Who:** you.  
**Starting state:** you are on `s25-release-1`. `scripts/s25_check.py` exists.  
**Why:** the gate script is what a later stage would call to ask "may this commit move on?". The start helper saves you from typing the same five commands three times.

1. In Git Bash, confirm the branch:

```bash
cd /d/TG117/Work/s25-validation
git branch --show-current
```

**Expected:** `s25-release-1`. If not, run `git switch s25-release-1` first.

2. Create `scripts/s25_gate.py`. The command does nothing if the file exists:  
   *It reads the commit status `release-validation` with the GitHub CLI and prints `ACCEPTED` or `REFUSED`.*

```bash
cd /d/TG117/Work/s25-validation
if [ -e scripts/s25_gate.py ]; then
  echo "scripts/s25_gate.py exists: inspect it, do not overwrite"
else
  cat > scripts/s25_gate.py <<'PY'
"""Ask whether one commit ID may move on. Reads the commit status 'release-validation'.

Usage: python scripts/s25_gate.py <40-character commit ID>
Run it inside your repository. It needs the GitHub CLI (gh) signed in.
"""
import json
import re
import subprocess
import sys

commit = sys.argv[1] if len(sys.argv) > 1 else ''
if not re.fullmatch(r'[0-9a-f]{40}', commit):
    sys.exit('Usage: python scripts/s25_gate.py <40-character commit ID>')
run = subprocess.run(['gh', 'api', 'repos/{owner}/{repo}/commits/' + commit + '/statuses'],
                     capture_output=True, text=True)
if run.returncode != 0:
    sys.exit('gh could not read the statuses: ' + run.stderr.strip()[:200])
mine = [s for s in json.loads(run.stdout) if s['context'] == 'release-validation']
# GitHub lists the newest status first.
state = mine[0]['state'] if mine else 'none'
print(f'Commit {commit[:7]}: release-validation = {state}')
if state == 'success':
    print('ACCEPTED: this commit may move on.')
    sys.exit(0)
reason = {'none': 'it was never validated', 'pending': 'its validation has not finished'}.get(
    state, 'its validation failed')
print(f'REFUSED: {reason}.')
sys.exit(1)
PY
fi
```

**Expected:** a new file `scripts/s25_gate.py`.

3. Create `scripts/s25_run.sh`. The command does nothing if the file exists:  
   *With the word `start` it starts the workflow for one commit ID, finds the new run, and returns. With the word `wait` it follows that run to its end.*

```bash
cd /d/TG117/Work/s25-validation
if [ -e scripts/s25_run.sh ]; then
  echo "scripts/s25_run.sh exists: inspect it, do not overwrite"
else
  cat > scripts/s25_run.sh <<'SH'
#!/usr/bin/env bash
# Start "S25 Validate" for one commit ID, or wait for a run that was started earlier.
# Usage: bash scripts/s25_run.sh <40-character commit ID> [start | wait]
#   no second word: start the run and wait for it
#   start:          start the run and return at once
#   wait:           wait for the run that "start" began for this commit ID
set -euo pipefail
COMMIT_ID="${1:?Usage: bash scripts/s25_run.sh <40-character commit ID> [start | wait]}"
MODE="${2:-both}"
NOTE="${TMPDIR:-/tmp}/s25_run_${COMMIT_ID:0:7}"
if [ "$MODE" = 'wait' ]; then
  if [ ! -f "$NOTE" ]; then
    echo 'No started run is recorded for this commit ID. Start it first.'
    exit 1
  fi
  RUN_ID="$(cat "$NOTE")"
else
  OLD_ID="$(gh run list --workflow s25-validate.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
  gh workflow run s25-validate.yml --ref main -f commit_id="$COMMIT_ID"
  RUN_ID="$OLD_ID"
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 5
    RUN_ID="$(gh run list --workflow s25-validate.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
    [ "$RUN_ID" != "$OLD_ID" ] && break
  done
  if [ "$RUN_ID" = "$OLD_ID" ]; then
    echo 'GitHub has not listed the new run. Wait ten seconds and run this command again.'
    exit 1
  fi
  echo "$RUN_ID" > "$NOTE"
fi
echo "Run page: $(gh run view "$RUN_ID" --json url --jq .url)"
if [ "$MODE" = 'start' ]; then
  echo 'Started. Use the same command with the word wait to follow it.'
  exit 0
fi
gh run watch "$RUN_ID" --exit-status
SH
fi
```

**Expected:** a new file `scripts/s25_run.sh`.

4. Check both scripts:  
   *`bash -n` reads the script without running it. The gate's usage message needs no GitHub call.*

```bash
bash -n scripts/s25_run.sh && echo "run script syntax ok"
python -X utf8 -c "import ast, sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" scripts/s25_gate.py && echo "gate script syntax ok"
python -X utf8 scripts/s25_gate.py abc1234
```

**Expected:** `run script syntax ok`, `gate script syntax ok`, and `Usage: python scripts/s25_gate.py <40-character commit ID>`.

<details>
<summary><b>How the gate and the run helper work</b></summary>

- GitHub keeps every status that was ever set on a commit and lists the newest first. The gate takes the newest `release-validation` status. `success` is `ACCEPTED`. Anything else, including no status, is `REFUSED`.
- With `start`, the run helper remembers the number of the latest run, starts the workflow, waits until a newer run appears, saves its number in a small file in your temporary folder, and returns. With `wait`, it reads that number and runs `gh run watch --exit-status`, which ends with an error code when the run fails. That is why `wait` itself turns red when a validation fails.
- Session 28 calls the same gate before a release moves on.

</details>

---

## Part C — Build the workflow and merge Release 1

### Step 10 — Create the validation workflow

**Who:** you.  
**Starting state:** you are on `s25-release-1`. The folder `.github/workflows` does not exist.  
**Why:** one workflow file holds both jobs. A pull request runs the tests. Your manual run validates one commit ID on Test.

1. In Git Bash, confirm the branch and create the folder:

```bash
cd /d/TG117/Work/s25-validation
git branch --show-current
mkdir -p .github/workflows
```

**Expected:** `s25-release-1`. If not, run `git switch s25-release-1` first.

2. Create the workflow in one block. The command does nothing if the file exists:  
   *The whole file is one command, so a half-written file cannot happen.*

```bash
cd /d/TG117/Work/s25-validation
if [ -e .github/workflows/s25-validate.yml ]; then
  echo "s25-validate.yml exists: inspect it, do not overwrite"
else
  cat > .github/workflows/s25-validate.yml <<'YML'
name: S25 Validate

# A pull request runs the tests. A manual run validates one commit ID on Test.
on:
  pull_request:
    branches: [main]
    paths: ['code/**', 'scripts/**', '.github/workflows/s25-validate.yml']
  workflow_dispatch:
    inputs:
      commit_id:
        description: 'Full 40-character commit ID (SHA) to validate on Test'
        type: string
        required: true

permissions:
  contents: read

jobs:
  tests:
    name: Tests
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - name: Checkout the pull request
        uses: actions/checkout@v6
        with:
          persist-credentials: false
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Check Python syntax
        working-directory: code
        run: python -X utf8 -m compileall -q notebooks tests
      - name: Run application tests
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v

  validate:
    name: Validate on Test
    if: github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && vars.VALIDATE_ENABLED == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 60
    # Only one validation may use Test at a time.
    concurrency:
      group: s25-test-environment
      cancel-in-progress: false
    permissions:
      contents: read
      statuses: write
    env:
      DATABRICKS_AUTH_TYPE: pat
      DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
      EXPECTED_USER: ${{ vars.VALIDATE_EXPECTED_USER }}
      COMMIT_ID: ${{ inputs.commit_id }}
      GH_TOKEN: ${{ github.token }}
    steps:
      - name: Check the commit ID format
        run: |
          set -euo pipefail
          if ! [[ "$COMMIT_ID" =~ ^[0-9a-f]{40}$ ]]; then
            echo "Enter the full 40-character commit ID, not a branch name or a short ID."
            exit 1
          fi
      - name: Checkout the commit to validate
        id: checkout
        uses: actions/checkout@v6
        with:
          ref: ${{ inputs.commit_id }}
          fetch-depth: 0
          persist-credentials: false
      - name: Check the commit is on main
        run: |
          set -euo pipefail
          test "$(git rev-parse HEAD)" = "$COMMIT_ID"
          if ! git merge-base --is-ancestor "$COMMIT_ID" origin/main; then
            echo "This commit is not on main. Only commits merged to main can be validated."
            exit 1
          fi
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Run application tests on this commit
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Sign in and deploy to Test
        working-directory: code
        shell: bash
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing DATABRICKS_HOST variable}"
          : "${DATABRICKS_TOKEN:?Missing DATABRICKS_TOKEN secret}"
          : "${EXPECTED_USER:?Missing VALIDATE_EXPECTED_USER variable}"
          databricks --version
          echo '1. Check the identity'
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          echo "2. Validate Test for commit $COMMIT_ID"
          databricks bundle validate -t s25_test --var="release_sha=$COMMIT_ID"
          echo '3. Deploy Test'
          databricks bundle deploy -t s25_test --var="release_sha=$COMMIT_ID"
          echo '4. Show the deployed resources'
          databricks bundle summary -t s25_test --var="release_sha=$COMMIT_ID"
      - name: Reset Test, run batch 1, and check the numbers
        working-directory: code
        shell: bash
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: |
          set -euo pipefail
          if [ "$(python3 ../scripts/s25_check.py has-lab)" = 'yes' ]; then
            echo 'Test holds an earlier validation: reset it first'
            databricks bundle run -t s25_test ecomsphere_reset --params confirmation=RESET_ecomsphere17_s25_test --var="release_sha=$COMMIT_ID"
          else
            echo 'Test is empty: nothing to reset'
          fi
          echo 'Run batch 1'
          RUN_EXIT=0
          databricks bundle run -t s25_test ecomsphere_pipeline --params batch=1,demo_fail=NO --var="release_sha=$COMMIT_ID" || RUN_EXIT=$?
          echo 'Check batch 1 against the expected numbers'
          CHECK_EXIT=0
          python3 ../scripts/s25_check.py 1 || CHECK_EXIT=$?
          if [ "$RUN_EXIT" -ne 0 ] || [ "$CHECK_EXIT" -ne 0 ]; then
            echo "Batch 1 failed: job exit code $RUN_EXIT, check exit code $CHECK_EXIT"
            exit 1
          fi
      - name: Run batch 2 and check the numbers
        working-directory: code
        shell: bash
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: |
          set -euo pipefail
          echo 'Run batch 2'
          RUN_EXIT=0
          databricks bundle run -t s25_test ecomsphere_pipeline --params batch=2,demo_fail=NO --var="release_sha=$COMMIT_ID" || RUN_EXIT=$?
          echo 'Check batch 2 against the expected numbers'
          CHECK_EXIT=0
          python3 ../scripts/s25_check.py 2 || CHECK_EXIT=$?
          if [ "$RUN_EXIT" -ne 0 ] || [ "$CHECK_EXIT" -ne 0 ]; then
            echo "Batch 2 failed: job exit code $RUN_EXIT, check exit code $CHECK_EXIT"
            exit 1
          fi
      - name: Mark the commit validated
        if: success()
        run: |
          gh api "repos/$GITHUB_REPOSITORY/statuses/$COMMIT_ID" -f state=success -f context=release-validation -f description='Batch 1 and batch 2 matched on Test' -f target_url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
      - name: Mark the commit not validated
        if: (failure() || cancelled()) && steps.checkout.conclusion == 'success'
        run: |
          gh api "repos/$GITHUB_REPOSITORY/statuses/$COMMIT_ID" -f state=failure -f context=release-validation -f description='Validation failed on Test' -f target_url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
      - name: Write the summary
        if: always()
        run: |
          {
            echo '### EcomSphere validated on Test'
            echo "- Commit ID (SHA): \`$COMMIT_ID\`"
            echo '- Target: `s25_test`'
            echo "- Result: ${{ job.status }}"
          } >> "$GITHUB_STEP_SUMMARY"
YML
fi
```

**Expected:** a new file `.github/workflows/s25-validate.yml`.

3. Check the shape of the file:  
   *`grep -c` counts matching lines. A tab character would break YAML.*

```bash
grep -c '^  tests:$' .github/workflows/s25-validate.yml
grep -c '^  validate:$' .github/workflows/s25-validate.yml
grep -c $'\t' .github/workflows/s25-validate.yml
wc -l .github/workflows/s25-validate.yml
```

**Expected:** `1`, `1`, `0`, and a line count of about 165. The pull request in Step 11 checks the file again, because GitHub rejects a workflow that is not valid YAML.

4. Open `.github/workflows/s25-validate.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `on: pull_request` | Runs the `tests` job when you open a pull request. It never uses the token. |
   | `on: workflow_dispatch` with `inputs.commit_id` | Lets you start the `validate` job by hand and name one commit ID. |
   | `jobs: tests` | Checks the syntax and runs the 14 tests. |
   | `jobs: validate` `if` | Runs only for a manual start on `main` while `VALIDATE_ENABLED` is `true`. |
   | `concurrency: group: s25-test-environment` | Two validations never use Test at the same time. The second waits. |
   | `permissions: statuses: write` | Lets this job set a commit status. It is the only extra permission. |
   | `steps: Check the commit ID format` | Accepts only 40 letters and digits. A branch name or a short ID fails. |
   | `steps: Check the commit is on main` | Refuses a commit that was never merged. |
   | `steps: Sign in and deploy to Test` | Checks who the token belongs to, validates, and deploys the commit to `s25_test`. |
   | `steps: Reset Test, run batch 1, and check the numbers` | Resets Test if it holds an earlier validation, runs batch 1, and calls `s25_check.py 1`. |
   | `steps: Run batch 2 and check the numbers` | Runs batch 2 and calls `s25_check.py 2`. |
   | `if: success()` and `if: failure() \|\| cancelled()` | Set the commit status `success`, or `failure`, once the steps are done. |

<details>
<summary><b>Why each batch step runs the job and the check, and fails after both</b></summary>

If the job fails, the tables may still hold the wrong numbers. The step keeps going, runs the check, and prints what it found. Only then does it fail. You read the numbers and not just "failed". The step fails if either the job or the check failed, so a green job with wrong numbers is still red.

</details>

### Step 11 — Open the pull request for Release 1

**Who:** you.  
**Starting state:** you are on `s25-release-1`. Four paths are uncommitted: `code/databricks.yml`, `scripts/`, and `.github/`. `VALIDATE_ENABLED` is `false`.  
**Why:** the pull request runs the 14 tests before the merge. The validation job is skipped there, so no credential is used.

1. In Git Bash, list the uncommitted files:  
   *`-uall` lists every file, not only folders.*

```bash
cd /d/TG117/Work/s25-validation
git branch --show-current
git status --short -uall
```

**Expected:** the branch name `s25-release-1`, then exactly these lines:

```text
 M code/databricks.yml
?? .github/workflows/s25-validate.yml
?? scripts/s25_check.py
?? scripts/s25_gate.py
?? scripts/s25_run.sh
```

2. Commit and push, only if you are on the right branch:  
   *The `if` stops a commit on `main`. If it prints a stop message, fix the branch and run the block again.*

```bash
cd /d/TG117/Work/s25-validation
if [ "$(git branch --show-current)" = "s25-release-1" ]; then
  git add code/databricks.yml scripts .github
  git diff --cached --check
  git diff --cached --stat
  git commit -m "Session 25: Add validation on Test"
  git push -u origin s25-release-1
else
  echo "STOP: you are on '$(git branch --show-current)'. Run: git switch s25-release-1"
fi
```

**Expected:** no warning from `--check`, a `--stat` list of five files, a commit, and a push of the branch `s25-release-1`. If you read `refusing to allow ... workflow` the token lacks the `workflow` scope: run `gh auth refresh -s workflow`, then push again.

3. Create the pull request:  
   *If the pull request already exists, open it instead of creating a duplicate.*

```bash
gh pr create --base main --head s25-release-1 \
  --title "Session 25: Validate releases on Test" \
  --body "Add the s25_test target, the check and gate scripts, and the S25 Validate workflow. Keep schedules paused."
```

**Expected:** a link to the pull request.

4. Wait for the checks and read the result:

```bash
gh pr checks --watch
```

**Expected:** one check line, **Tests**, with `pass`. The job **Validate on Test** shows `skipping`, because a pull request never validates. If you read `no checks reported`, wait ten seconds and run the command again. If **Tests** fails, open the run on GitHub and read the first red step.

*Web: open the pull request → **Checks** tab.*

### Step 12 — Merge Release 1 and read its commit ID

**Who:** you.  
**Starting state:** the pull request is open and **Tests** is green. `VALIDATE_ENABLED` is `false`.  
**Why:** the merge makes the workflow available on `main`, where a manual run must start. The merge commit is Release 1. Its ID is what you validate next.

1. In Git Bash, merge the pull request and delete the branch:  
   *`--merge` keeps a merge commit, which is Release 1.*

```bash
cd /d/TG117/Work/s25-validation
gh pr merge --merge --delete-branch
```

**Expected:** the pull request is merged, and your local copy returns to `main`.

*Web: open the pull request → **Merge pull request** → **Confirm merge**.*

2. Update `main` and check the branch:

```bash
git switch main
git pull --ff-only
git branch --show-current
ls scripts .github/workflows
```

**Expected:** `main`, then `s25_check.py s25_gate.py s25_run.sh` and `s25-validate.yml`.

3. Read the commit ID of Release 1:  
   *Release 1 is the merge commit on `main`. It differs from the commit you made on your branch.*

```bash
RELEASE_1="$(gh pr list --state merged --head s25-release-1 --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 1 commit ID: $RELEASE_1"
git log -1 --format='%H  %s'
```

**Expected:** a 40-character commit ID, and the same ID at the start of the last line, with a message that starts `Merge pull request`.

---

## Part D — Validate Release 1 and prepare Release 2 while it runs

A validation takes about 20 minutes. Do not sit and wait for it. Start it, then use the time.

| You | The workflow |
|---|---|
| Step 13: start Release 1's validation | Validates Release 1 |
| Step 14: make and merge Release 2 | Still validating Release 1 |
| Step 15: start Release 2's validation | Release 2 waits for Release 1 to finish |
| Step 16: follow Release 1 and read its result | Release 1 ends. Release 2 starts |

> [!WARNING]
> One validation may wait while another runs. If you start a third while one is already waiting, GitHub cancels the waiting one. Start a validation only when no other validation is waiting.

### Step 13 — Switch validation on and start Release 1's validation

**Who:** you.  
**Starting state:** you are on `main`, up to date. Release 1 is merged. `VALIDATE_ENABLED` is `false`. Test holds nothing.  
**Why:** the switch lets the validation job use the token. The helper starts the run for the exact commit ID and returns at once, so you can keep working.

> [!NOTE]
> A validation run deploys, resets Test, and runs two batches on serverless compute. It takes about 20 minutes.

1. In Git Bash, turn the switch on:  
   *Until now the validation job could not start.*

```bash
cd /d/TG117/Work/s25-validation
gh variable set VALIDATE_ENABLED --body true
```

2. Start the validation for Release 1:  
   *The helper reads the commit ID from GitHub, starts `S25 Validate` on `main`, prints the run page, and returns. The word `start` is what makes it return.*

```bash
cd /d/TG117/Work/s25-validation
git branch --show-current
RELEASE_1="$(gh pr list --state merged --head s25-release-1 --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 1 commit ID: $RELEASE_1"
bash scripts/s25_run.sh "$RELEASE_1" start
```

**Expected:** `main`, the commit ID, a line `Run page: https://github.com/...`, and `Started.` The command returns at once. If the helper says `GitHub has not listed the new run`, wait ten seconds and run the block again.

3. List the latest runs:

```bash
gh run list --workflow s25-validate.yml --limit 2 --json databaseId,event,status --jq '.[] | [.databaseId, .event, .status] | @tsv'
```

**Expected:** the top row reads `workflow_dispatch` and `in_progress` (or `queued` for a few seconds). The row below is the pull request run of Release 1, `completed`.

### Step 14 — Make Release 2 while Release 1 runs

**Who:** you.  
**Starting state:** you are on `main`, up to date. Release 1's validation is running. The rule line ends `>CAST(0.01 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'`.  
**Why:** Release 2 makes a one-line change that a tired developer could make to silence a noisy rule: the order-total tolerance goes from 0.01 to 1000. The code still compiles, and the 14 tests still pass. This is Approach 1 breaking.

1. In Git Bash, start a branch for Release 2:

```bash
cd /d/TG117/Work/s25-validation
git switch main
git pull --ff-only
git switch -c s25-release-2
git branch --show-current
```

**Expected:** `Switched to a new branch 's25-release-2'` and the name `s25-release-2`. If the branch exists, run `git switch s25-release-2`.

> [!WARNING]
> Run the script in item 2 once. It stops if the change is already in the file.

2. Run the script. It changes one number in one line of `silver.py`:  
   *It edits the bytes of the file, so line endings stay as they are.*

```bash
cd /d/TG117/Work/s25-validation/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('notebooks/ecomsphere/silver.py')
s = p.read_bytes()
old = b">CAST(0.01 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'"
new = b">CAST(1000.00 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'"
if new in s:
    raise SystemExit('The regression is already in the file; inspect rather than repeat')
if s.count(old) != 1:
    raise SystemExit('Unexpected silver.py; inspect the DQ36_ORDER_TOTAL line')
p.write_bytes(s.replace(old, new))
print('Release 2 change written: the order-total tolerance is now 1000.00')
PY
```

**Expected:** `Release 2 change written: the order-total tolerance is now 1000.00`.

3. Review the change:

```bash
git diff --stat
```

**Expected:** `1 file changed, 1 insertion(+), 1 deletion(-)`, and the file `silver.py`.

4. Run the tests:  
   *Do they notice the change?*

```bash
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
```

**Expected:** `Ran 14 tests` and `OK`. The tests build their rows in Python and never run this SQL, so they cannot see the change.

5. Commit and push, only if you are on the right branch:

```bash
cd /d/TG117/Work/s25-validation
if [ "$(git branch --show-current)" = "s25-release-2" ]; then
  git add code/notebooks/ecomsphere/silver.py
  git commit -m "Session 25: Loosen the order-total tolerance (Release 2)"
  git push -u origin s25-release-2
else
  echo "STOP: you are on '$(git branch --show-current)'. Run: git switch s25-release-2"
fi
```

**Expected:** a commit and a push of the branch `s25-release-2`.

6. Create the pull request and wait for its checks:

```bash
gh pr create --base main --head s25-release-2 \
  --title "Session 25: Release 2" \
  --body "Loosen the order-total tolerance from 0.01 to 1000.00."
gh pr checks --watch
```

**Expected:** a link, then **Tests** with `pass`. If you read `no checks reported`, wait ten seconds and run `gh pr checks --watch` again. Do not merge before **Tests** shows `pass`. The release looks safe, and it is not.

7. Merge the pull request and read the commit ID of Release 2:

```bash
gh pr merge --merge --delete-branch
git switch main
git pull --ff-only
RELEASE_2="$(gh pr list --state merged --head s25-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 2 commit ID: $RELEASE_2"
git branch --show-current
```

**Expected:** a 40-character commit ID that differs from Release 1, and `main`. Release 1's validation keeps running. It checks out its own commit and does not see this merge.

### Step 15 — Start Release 2's validation

**Who:** you.  
**Starting state:** you are on `main`, up to date. Release 2 is merged and was never validated. Release 1's validation is still running, and no other validation is waiting.  
**Why:** starting it now saves time. Only one validation may use Test at a time, so the workflow holds this one until Release 1 ends.

> [!WARNING]
> Do not start any other validation until this one is running. A third start would cancel it.

1. In Git Bash, start the validation for Release 2:

```bash
cd /d/TG117/Work/s25-validation
git branch --show-current
RELEASE_2="$(gh pr list --state merged --head s25-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 2 commit ID: $RELEASE_2"
bash scripts/s25_run.sh "$RELEASE_2" start
```

**Expected:** `main`, the commit ID, a run page link, and `Started.`

2. List the latest runs:

```bash
gh run list --workflow s25-validate.yml --event workflow_dispatch --limit 2 --json databaseId,status --jq '.[] | [.databaseId, .status] | @tsv'
```

**Expected:** two rows. The top one (Release 2) shows `pending` or `queued`. The one below it (Release 1) shows `in_progress`. `pending` means that the run waits for Test.

### Step 16 — Follow Release 1 and read its result

**Who:** you.  
**Starting state:** Release 1's validation is running. Release 2's validation is waiting.  
**Why:** a green run is only a page on GitHub. The commit status is the record that any later stage can read.

1. In Git Bash, follow Release 1's run until it ends:  
   *The word `wait` follows the run that `start` began for this commit ID.*

```bash
cd /d/TG117/Work/s25-validation
RELEASE_1="$(gh pr list --state merged --head s25-release-1 --json mergeCommit --jq '.[0].mergeCommit.oid')"
bash scripts/s25_run.sh "$RELEASE_1" wait
```

**Expected:** the run page link, then the live step list. It ends with a green check. If it says `No started run is recorded`, you started the run in another terminal: open the run page from GitHub instead.

2. Open the run page from the link. Expand each step and compare:

   | Step | Result |
   |---|---|
   | Check the commit ID format, Check the commit is on main | Green |
   | Run application tests on this commit | 14 tests pass |
   | Sign in and deploy to Test | `Databricks identity verified`, `Validation OK!`, then the deployment |
   | Reset Test, run batch 1, and check the numbers | `Test is empty: nothing to reset`, the job run, then the check table with `RESULT: PASS` |
   | Run batch 2 and check the numbers | The job run, then the check table with `RESULT: PASS` |
   | Mark the commit validated | Green |

**Expected:** two check tables. Batch 1 shows expected and found `2`, `220`, `0`. Batch 2 shows `3`, `330`, `2`. Every line ends with `OK`.

3. List the statuses on Release 1:  
   *`{owner}` and `{repo}` are filled in by `gh` from the folder you are in.*

```bash
RELEASE_1="$(gh pr list --state merged --head s25-release-1 --json mergeCommit --jq '.[0].mergeCommit.oid')"
gh api "repos/{owner}/{repo}/commits/$RELEASE_1/statuses" --jq '.[] | .context + " = " + .state + " (" + .description + ")"'
```

**Expected:** `release-validation = success (Batch 1 and batch 2 matched on Test)`.

4. Ask the gate:  
   *This is the question a later stage asks before it moves a release on.*

```bash
python -X utf8 scripts/s25_gate.py "$RELEASE_1"
```

**Expected:** `Commit ... release-validation = success` and `ACCEPTED: this commit may move on.`

5. In GitHub, open your repository → **Commits**, find the line that starts `Merge pull request`, and look at the mark beside it.

**Expected:** a green check on the Release 1 merge. Select it and read **release-validation**.

---

## Part E — Fix Release 2 while Test judges it

Release 2's validation started when Release 1 ended. You do not need to wait for it to make the fix.

### Step 17 — Make Release 3 and start its validation

**Who:** you.  
**Starting state:** you are on `main`, up to date. Release 1 is validated. Release 2's validation is running (it started when Release 1 ended). No other validation is waiting. The rule line ends `>CAST(1000.00 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'`.  
**Why:** a fix is a new commit, and a new commit needs its own validation. The old status stays on the old commit.

> [!WARNING]
> Check item 1 first. If Release 2's validation is still `pending` or `queued`, wait until it shows `in_progress`. Starting Release 3 now would cancel it.

1. In Git Bash, check that Release 2's validation is running:

```bash
cd /d/TG117/Work/s25-validation
gh run list --workflow s25-validate.yml --event workflow_dispatch --limit 2 --json databaseId,status --jq '.[] | [.databaseId, .status] | @tsv'
```

**Expected:** the top row (Release 2) shows `in_progress`. If it shows `pending` or `queued`, run the command again in a minute.

2. Start a branch for Release 3:

```bash
git switch main
git pull --ff-only
git switch -c s25-release-3
git branch --show-current
```

**Expected:** `Switched to a new branch 's25-release-3'` and the name `s25-release-3`.

3. Run the script. It changes the number back:

```bash
cd /d/TG117/Work/s25-validation/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('notebooks/ecomsphere/silver.py')
s = p.read_bytes()
bad = b">CAST(1000.00 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'"
good = b">CAST(0.01 AS DECIMAL(18,2)) THEN 'DQ36_ORDER_TOTAL'"
if good in s:
    raise SystemExit('The tolerance is already 0.01; inspect rather than repeat')
if s.count(bad) != 1:
    raise SystemExit('Unexpected silver.py; inspect the DQ36_ORDER_TOTAL line')
p.write_bytes(s.replace(bad, good))
print('Release 3 change written: the order-total tolerance is 0.01 again')
PY
```

**Expected:** `Release 3 change written: the order-total tolerance is 0.01 again`.

4. Commit, push, and open the pull request, only if you are on the right branch:

```bash
cd /d/TG117/Work/s25-validation
if [ "$(git branch --show-current)" = "s25-release-3" ]; then
  git add code/notebooks/ecomsphere/silver.py
  git commit -m "Session 25: Restore the order-total tolerance (Release 3)"
  git push -u origin s25-release-3
  gh pr create --base main --head s25-release-3 \
    --title "Session 25: Release 3" \
    --body "Restore the order-total tolerance to 0.01."
  gh pr checks --watch
else
  echo "STOP: you are on '$(git branch --show-current)'. Run: git switch s25-release-3"
fi
```

**Expected:** a commit, a push, a link, and **Tests** with `pass`. If you read `no checks reported`, wait ten seconds and run `gh pr checks --watch` again. Do not merge before **Tests** shows `pass`.

5. Merge the pull request, read the commit ID of Release 3, and start its validation:  
   *It waits for Release 2's validation to end.*

```bash
gh pr merge --merge --delete-branch
git switch main
git pull --ff-only
RELEASE_3="$(gh pr list --state merged --head s25-release-3 --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 3 commit ID: $RELEASE_3"
git branch --show-current
bash scripts/s25_run.sh "$RELEASE_3" start
```

**Expected:** a 40-character commit ID that differs from Releases 1 and 2, `main`, a run page link, and `Started.`

### Step 18 — Follow Release 2 and read the failure

**Who:** you.  
**Starting state:** Release 2's validation is running. Release 3's validation is waiting.  
**Why:** the validation runs the real pipeline and sees what the tests could not.

> [!NOTE]
> This run ends red on purpose. The helper command ends with an error message. That is the expected result.

1. In Git Bash, follow Release 2's run until it ends:

```bash
cd /d/TG117/Work/s25-validation
RELEASE_2="$(gh pr list --state merged --head s25-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
bash scripts/s25_run.sh "$RELEASE_2" wait || echo "The validation failed, as expected."
```

**Expected:** the run page link, then a red run. The last line is `The validation failed, as expected.`

2. Read the numbers that the workflow found:  
   *Release 2's run is the last run that started before Release 3's. `--log` prints the whole run. `grep` keeps the lines about the check, for both batches.*

```bash
RUN_ID="$(cat "${TMPDIR:-/tmp}/s25_run_${RELEASE_2:0:7}")"
gh run view "$RUN_ID" --log | grep -E 'Batch . on Test|expected [0-9]|RESULT|Batch . failed' | grep -v 'echo '
```

**Expected:** the batch 1 table with `RESULT: PASS`, then the batch 2 table with three `WRONG` lines and `RESULT: FAIL`. GitHub adds the job name, a step name (it can read `UNKNOWN STEP`), and a time stamp at the start of each line. The text after them reads:

```text
  trusted sales lines  expected 3, found 4  WRONG
  revenue (INR)        expected 330, found 440.00  WRONG
  current rejects      expected 2, found 0  WRONG
```

Batch 1 passed. Only batch 2 contains the bad order, so only batch 2 shows the damage.

3. Read the status on Release 2:

```bash
gh api "repos/{owner}/{repo}/commits/$RELEASE_2/statuses" --jq '.[] | .context + " = " + .state + " (" + .description + ")"'
```

**Expected:** `release-validation = failure (Validation failed on Test)`.

4. Ask the gate about Release 2:

```bash
python -X utf8 scripts/s25_gate.py "$RELEASE_2"
```

**Expected:** `Commit ... release-validation = failure` and `REFUSED: its validation failed.` The command ends with an error code.

5. In Databricks, select **Jobs & Pipelines**, open the job `[s25-test ...] ecomsphere-session17-pipeline`, and open the batch 2 run of Release 2.

**Expected:** the task `reconciliation` is red, and `finalize` did not run. The job's own check found the same problem. Watermarks did not advance. Release 3's validation has not reset Test yet, so these runs are still visible.

<details>
<summary><b>Why the workflow check matters if the job already failed</b></summary>

Here both checks fail, because the expected numbers inside the code are correct. A release could also change `EXPECTED` in `fixtures.py` to match its bad data. Then the job's own check would pass. The workflow check reads its numbers from `scripts/`, outside `code/`, so it still fails. A check that the code under test can edit does not protect anything.

</details>

### Step 19 — Follow Release 3 and ask the gate about every commit

**Who:** you.  
**Starting state:** Release 2 has the status `failure`. Release 3's validation is running.  
**Why:** the record only matters if something reads it. The gate is that reader.

1. In Git Bash, follow Release 3's run until it ends:

```bash
cd /d/TG117/Work/s25-validation
RELEASE_3="$(gh pr list --state merged --head s25-release-3 --json mergeCommit --jq '.[0].mergeCommit.oid')"
bash scripts/s25_run.sh "$RELEASE_3" wait
```

**Expected:** the run page link and a green run. Open it: both check tables end with `RESULT: PASS`.

2. Ask the gate about Release 3:

```bash
python -X utf8 scripts/s25_gate.py "$RELEASE_3"
```

**Expected:** `release-validation = success` and `ACCEPTED: this commit may move on.`

3. Ask the gate about Release 2 again:

```bash
RELEASE_2="$(gh pr list --state merged --head s25-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
python -X utf8 scripts/s25_gate.py "$RELEASE_2"
```

**Expected:** `release-validation = failure` and `REFUSED: its validation failed.` The fix did not change the old commit's status.

4. Ask the gate about a commit that was never validated:  
   *Your first commit never ran on Test.*

```bash
FIRST="$(git rev-list --max-parents=0 HEAD)"
python -X utf8 scripts/s25_gate.py "$FIRST"
```

**Expected:** `release-validation = none` and `REFUSED: it was never validated.`

5. Check that the code is back to the baseline:  
   *Release 3 should leave only today's target as a difference from Session 24.*

```bash
git diff --stat "$FIRST" HEAD -- code
```

**Expected:** one changed file, `code/databricks.yml`, with insertions only.

### Step 20 — Switch validation off and clean up

**Who:** you.  
**Starting state:** all three releases have a status. Release 3 is `success`. No validation is running.  
**Why:** the next exercise should start with no automatic validation and no credential left behind.

> [!CAUTION]
> If a token was ever exposed, revoke it at once, find out how it leaked, and replace it.

1. In Git Bash, switch validation off:  
   *This stops future runs. It does not cancel a run that is already going, so wait for any current run to finish.*

```bash
cd /d/TG117/Work/s25-validation
gh variable set VALIDATE_ENABLED --body false
```

2. Delete the secret and check that it is gone:

```bash
gh secret delete DATABRICKS_TOKEN
gh secret list
```

**Expected:** the list does not show `DATABRICKS_TOKEN`.

*Web: your repository → **Settings** → **Secrets and variables** → **Actions** → **Secrets** → the bin icon next to `DATABRICKS_TOKEN`.*

3. In Databricks, open the user menu (top right) → **Settings** → **Developer** → **Access tokens** → **Manage**, and revoke `session25-validate-lab`.
4. In Databricks, select **Jobs & Pipelines**, type `[s25-` in the search box, and open each pipeline job.

**Expected:** the pipeline schedule reads **PAUSED**, and the reset job has no schedule. Do not delete jobs or catalogs from earlier sessions.

5. Update your working folder and check it:  
   *Keep this folder. Its `code` is your Session 25 baseline.*

```bash
cd /d/TG117/Work/s25-validation
git switch main
git pull --ff-only
git status -sb
git log --oneline -6
```

**Expected:** a clean `main`, and six log lines: the merges of Releases 3, 2, and 1 and their commits, newest first.

<details>
<summary><b>Optional: remove the Test jobs from the workspace</b></summary>

`bundle destroy` deletes only the resources of this bundle and one target. Type `y` only when the prompt names `ecomsphere-session17` and the target `s25_test`. The catalog `cl_ex_25_test` and its tables stay.

1. In Git Bash, remove the Test jobs:

```bash
cd /d/TG117/Work/s25-validation/code
databricks bundle destroy -t s25_test -p FREE
```

</details>

---

## Part F — What changed and what comes next

You do not type anything in this part.

| File | Status | What changed |
|---|---|---|
| `code/databricks.yml` | Modified | One new target, `s25_test`, with its own catalog, prefix, and tags |
| `.github/workflows/s25-validate.yml` | New | Tests on pull requests. Validates one commit ID on Test and sets a commit status |
| `scripts/s25_check.py` | New | Reads Test and compares it with the expected numbers |
| `scripts/s25_gate.py` | New | Reads the commit status and says `ACCEPTED` or `REFUSED` |
| `scripts/s25_run.sh` | New | Starts a validation, or waits for one that was started |
| `code/notebooks/ecomsphere/silver.py` | Unchanged at the end | Changed in Release 2 and changed back in Release 3 |
| Everything else in `code/` | Unchanged | Ingestion, watermarks, reconciliation, and the other quality rules never changed |

Your trainer shares the finished Session 25 code in the course repository after the session. Today a workflow decided on the data, and a script read its decision. Session 26 adds monitoring, logging, and notifications, so that a failed validation or a failed run tells a person without anyone watching a screen.

---

## Troubleshooting

Restart from the step that failed.

| Symptom | What to check |
|---|---|
| `Not possible to fast-forward` in Step 1 | Your local `main` has commits of its own. Stop and ask the trainer. Do not reset. |
| Fewer than 14 tests in Step 1 | `code` is not a full copy of `s24-environment-promotion/code`. Use **Start again** below. |
| `grep -c '^  s25_test:'` prints more than `0` | The target already exists. Do not run Step 7 again. Inspect `databricks.yml`. |
| `gh repo create` says the name exists | Use `tg117-s25-validation-2` everywhere the lesson says `tg117-s25-validation`. |
| `git push` is refused for a workflow file | Your token lacks the `workflow` scope. Run `gh auth refresh -s workflow`, then push again. |
| The catalog SQL in Step 5 fails | Your workspace may restrict catalog creation. Use the browser steps, or ask the trainer for a catalog and replace `cl_ex_25_test` everywhere. |
| `bundle validate` fails in Step 7 | Read the first error. A path or indentation error means `databricks.yml` differs from Step 7. |
| The **Tests** check is missing on the pull request | Wait ten seconds. Check that the file is `.github/workflows/s25-validate.yml` and that the pull request changes a path under `code/`, `scripts/`, or `.github/`. |
| `gh workflow run` cannot find the workflow | The file must be on `main` in your repository. Check that Step 12 merged. |
| The validation run shows **skipped** | `VALIDATE_ENABLED` is `false`, or you started the run on a branch other than `main`. Set the variable to `true` and start it again with `scripts/s25_run.sh`. |
| A validation never starts, or Test is busy | Only one validation uses Test at a time. A second waits. If a third is started while one waits, GitHub cancels the waiting one: start it again once the other is running. |
| `Enter the full 40-character commit ID` | You gave a short ID or a branch name. Use the full ID from `echo "$RELEASE_1"`. |
| `This commit is not on main` | The commit is not part of `main`. Validate a merged release. |
| 401 or 403 | Check the workspace address, the token, and the identity. The token may have expired: create a new one (Step 3) and store it again (Step 4, item 4). Do not bypass workspace policy. |
| `No SQL warehouse found` | Open **SQL Warehouses** in Databricks, create or start one, and start the validation again. |
| `Query failed` with `CATALOG_DOES_NOT_EXIST` or `SCHEMA_NOT_FOUND` | The catalog is missing, or the job did not run. Check Step 5. Read the job's run page for the task error. |
| The check says `WRONG` and the job is green | The job ran, and the data differs from the expected numbers. Read the three lines and open the failed task in Databricks. |
| `reset` task fails with `Reset refused` | The ownership marker or the confirmation text did not match. Do not edit the text. Read the run page, and ask the trainer. |
| A deployment says the bundle is locked | An earlier run stopped before it released the lock. Wait for any running workflow to finish, and ask the trainer. Never use `--force-lock`. |
| Release 2 validation passes | The change did not reach `silver.py`. Run `git log -3 --oneline` and `git show HEAD~1 --stat`, then check that Release 2 merged before you started the run. |
| The gate says `none` after a green run | The status step did not run. Open the run, check **Mark the commit validated**, and check that the job had `statuses: write`. |
| A job runs unexpectedly | Pause the right schedule, look for active runs, and cancel only unwanted lab runs. |

## Check your understanding

1. The 14 tests pass on Release 2, and the validation fails. What does each result tell you?
2. Why does `s25_check.py` live in `scripts/` and not in `code/`?
3. A teammate says: "The commit has a green check on GitHub, so it was validated." What do you ask them?

<details>
<summary><b>Check your answers after you try</b></summary>

1. The tests prove that the Python helpers work on small inputs. The validation proves what the pipeline does to real tables. The release is not safe, because the one check that watches the data failed.
2. The code under test must not be able to edit its own check. If the numbers lived in `code/`, a bad release could change them to match its own bad data.
3. Which check is green? A green pull request check means the tests passed. Only the status `release-validation = success` on that exact commit ID means the data was validated.

</details>

## FAQ

<details>
<summary><b>Why does the workflow repeat numbers the job already checks?</b></summary>

The job's check is part of the code under test. A release can change it. The workflow's check is outside `code/`, so it is the one you can trust when you review a release.

</details>

<details>
<summary><b>Why reset Test every time?</b></summary>

Batches must run in order, 1 and then 2. A clean start gives the same result for every commit, so two validations are comparable.

</details>

<details>
<summary><b>Why only batch 1 and batch 2?</b></summary>

They show a normal load and a load with bad data, in about the time a class has. Batch 3 (a corrected order) uses the same pattern. A real team adds batches that match its own risks.

</details>

<details>
<summary><b>Does this check all 50 quality rules?</b></summary>

No. It checks the totals that matter to the business: trusted lines, revenue, and rejects. A rule change that alters those totals shows up. A rule change that does not alter them is invisible here.

</details>

<details>
<summary><b>Is a commit status a security control?</b></summary>

No. Anyone who can push to your repository can set a status. It records what a trusted workflow found. To make a status binding, a team makes it a required check in branch protection and limits who can write to the repository (Session 27).

</details>

<details>
<summary><b>Why a commit status and not a tag?</b></summary>

A status holds a state (`success`, `failure`, `pending`), a description, and a link to the run. A tag can only say "yes". The gate also needs to tell "failed" from "never validated".

</details>

<details>
<summary><b>What if two validations start at once?</b></summary>

The `concurrency` group makes the second wait for the first, because both use the same Test. The second run starts when the first ends.

</details>

<details>
<summary><b>Why read the tables with the SQL API and not with a notebook?</b></summary>

A notebook is more code that is deployed from `code/`. The SQL API reads Test from outside the code under test, so the check stays independent.

</details>

<details>
<summary><b>Does this replace the unit tests?</b></summary>

No. The tests are fast and run on every pull request. The validation is slow and uses real compute. Run the fast check first and the slow one on a commit that passed it.

</details>

---

## Start again

Use this if a step left your folder or repository in a bad state.

1. In Git Bash, run `cd /d/TG117/Work/s25-validation` and `git status -sb`. Commit or stash anything you have not looked at.  
   *Never discard work you have not looked at.*
2. Create a fresh working folder and repository with a new name. Use `/d/TG117/Work/s25-validation-2` in Step 1, and `tg117-s25-validation-2` in Step 2.
3. If Test holds a half-finished run, start the validation again as in Step 13. The workflow resets Test first. If the job still refuses, run `databricks bundle destroy -t s25_test -p FREE` from the `code` folder, and then start the validation again.

## References

- [Databricks Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Databricks bundle CLI commands, including `bundle run`](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Databricks Statement Execution API](https://docs.databricks.com/api/workspace/statementexecution/executestatement)
- [Databricks SQL warehouses API](https://docs.databricks.com/api/workspace/warehouses/list)
- [Databricks GitHub Actions CI/CD](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github)
- [Databricks bundle deployment modes](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes)
- [GitHub REST API: commit statuses](https://docs.github.com/en/rest/commits/statuses)
- [GitHub workflow syntax, permissions, and concurrency](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [GitHub manually running workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [GitHub CLI manual](https://cli.github.com/manual/)
