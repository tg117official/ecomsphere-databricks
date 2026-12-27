# Session 28 — Release management and rollback

**60 minutes · GitHub Actions, GitHub CLI and web UI, Git tags, Databricks bundle, CLI and web UI, Delta table history**

## Today at a glance

**The problem**

A new version of EcomSphere passes its tests and finishes green, but daily sales now show the wrong average order value. You need to answer:

- Which version of the code is running?
- Which version last gave the correct number?
- How do you go back to it, and correct the data?
- How do you stop the fault from returning in the next release?

**What you build**

- **Releases**: commits with a name, `v1`, `v2`, `v3`.
- A workflow, `S28 Release`, that deploys the release you name.
- A **rollback** to the last good release, and a repair of the wrong table.

**What you will see**

The data is one day of simulated sales: two orders of 110 each, so revenue is 220 and the correct average order value is 110.

| Moment | Code on `main` | Live release | Average in Gold |
|---|---|---|---:|
| First release, job run | `v1` | `v1` | 110.00 |
| Bad release, job run | `v2` | `v2` | 220.00 (wrong) |
| Rolled back, job not run yet | `v2` | `v1` | 220.00 (still wrong) |
| Rolled back, job run | `v2` | `v1` | 110.00 |
| `main` fixed and released | `v3` | `v3` | 110.00 |

**Three things to keep apart**

| What | Where it lives | What changes it |
|---|---|---|
| **Code on `main`** | GitHub | A commit or a revert |
| **Live release** | The deployed Databricks job | A release deploy |
| **Published data** | The Gold table | A job run, or a data fix |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. Deploy whatever is in your folder.** | What a laptop deploy does. | Nobody can say what is running or what to go back to. |
| **2. Release named commits through a workflow.** Steps 6–10. | A tag names the commit, and the job carries its ID. | A green job can still publish wrong numbers. |
| **3. Roll back the code.** Step 11. | Release the last good tag again. | The wrong table stays wrong. |
| **4. Roll back, repair, and fix `main`.** Steps 12–13. | Rebuild the table, then undo the bad commit. | Some data cannot be rebuilt by a rerun. See the FAQ. |

| Time | What you do | Section |
|---|---|---|
| Before class | Copy the baseline, create your repository, a token, and a catalog | [Steps 1–5](#before-class) |
| 0–15 min | Add the release target and the release workflow | [Part A](#part-a--build-the-release-path) |
| 15–25 min | Release `v1` and read the good numbers | [Part B](#part-b--release-a-good-version) |
| 25–40 min | Release a bad `v2` and find the wrong number | [Part C](#part-c--release-a-bad-version) |
| 40–55 min | Roll back and repair the table | [Part D](#part-d--roll-back-and-repair) |
| 55–60 min | Fix `main` with `v3` | [Part E](#part-e--fix-main) |
| After class | Clean up | [Step 14](#step-14--clean-up) |

## Commands or UI

Where a step has a UI block, use **one** of the two. Do not start the same release or job run both ways: an extra job run adds a table version.

| Action | Commands or SQL | Web UI |
|---|:---:|:---:|
| Copy and edit code, commit, tag, push, revert | ✓ | — |
| Add the two variables | ✓ | ✓ GitHub |
| Create the token and store it | ✓ | — |
| Create the catalog | ✓ | ✓ Databricks |
| Release a tag | ✓ | ✓ GitHub |
| Check the live release, run the job | ✓ | ✓ Databricks |
| See table history | ✓ | ✓ Databricks |
| Read the numbers and old versions | ✓ | — |
| Clean up | ✓ | — |

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s26-pipeline-monitoring/code/      existing: the source of your copy

Your working folder and private repository: /d/TG117/Work/s28-release
├── .github/workflows/
│   └── s28-release.yml                NEW (Step 7): deploys the tag you name
├── scripts/
│   └── s28.sh                         NEW (Step 7): release, live, run
└── code/                              NEW: a copy of s26-pipeline-monitoring/code
    ├── databricks.yml                 MODIFIED (Step 6): target s28_release
    ├── notebooks/ecomsphere/gold.py   changed in v2, changed back in v3
    └── tests/                         existing (14 tests)
```

| Object | What it is | Why it exists |
|---|---|---|
| `tg117-s28-release` | A private GitHub repository | Holds the tags, the releases, the workflow, and the secret |
| `s28_release` | A bundle target | Today's own copy of the jobs, with catalog `cl_ex_28` |
| `s28-release.yml` | A workflow, `S28 Release` | Deploys one tag |
| `s28.sh` | A shell script | Three short commands you use all session |

| Term | What it means |
|---|---|
| **Commit ID (SHA)** | Git's 40-character name for one saved version of the code. |
| **Tag** | A short name, such as `v1`, fixed to one commit. |
| **Release** | A tagged commit that you deploy. GitHub also keeps a page for it. |
| **Live release** | The release on the deployed job now. The job tag `release_sha` holds its commit ID. |
| **Rollback** | Deploying the last good release again. |
| **Revert** | A new commit that undoes an earlier commit. History stays. |
| **Delta table history** | The list of versions a table has had. |

```mermaid
flowchart LR
 A["Tag a commit"] --> B["Deploy the tag"]
 B --> C["Run the job"]
 C --> D{"Number correct?"}
 D -->|Yes| E["Keep the release"]
 D -->|No| F["Deploy the last good tag"]
 F --> G["Run again to repair Gold"]
 G --> H["Revert the bad commit"]
```

A deploy changes the **job**. Only a run changes the **table**. The schedule stays **PAUSED** all session.

<details>
<summary><b>If you took Session 27: what changes</b></summary>

- You start from `s26-pipeline-monitoring/code`, in a new working folder with a new private repository. Today needs nothing from Session 27.
- The job runs as you. No service principal is used today.
- There is one new target, `s28_release`, with its own catalog.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | Your own learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Accounts | A GitHub account, with `gh auth login` already done | github.com |
| Tools | Git Bash, Python 3.10 or newer, Git, GitHub CLI (`gh`), Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, change it in the commands and in `scripts/s28.sh`. | Your laptop |
| Credential | A two-day Databricks token | Step 4 |
| Catalog | `cl_ex_28` | Step 5 |
| Data | Simulated data only | — |

---

## Before class

### Step 1 — Copy the baseline into a new working folder

**Who:** you.  
**Starting state:** you have a clone of the course repository at `/d/TG117/Projects/ecomsphere-databricks`, or no clone yet. `/d/TG117/Work/s28-release` does not exist.  
**Why:** a separate folder means nothing you do today changes the course repository.

1. First time only: in Git Bash, clone the course repository.  
   *Skip this if the folder already exists.*

```bash
cd /d/TG117/Projects
git clone https://github.com/tg117official/ecomsphere-databricks.git
```

2. In Git Bash, update the clone and check the source folder:  
   *`--ff-only` stops instead of creating a merge of your own.*

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git switch main
git fetch origin
git merge --ff-only origin/main
ls -d s26-pipeline-monitoring/code
```

**Expected:** `Already up to date.` or a fast-forward, then `s26-pipeline-monitoring/code`. If you read `Not possible to fast-forward` or `No such file or directory`, stop and ask the trainer.

3. Copy the code into a new folder and make it a Git repository:  
   *The copy is skipped if `code` exists, so a repeat never overwrites your work.*

```bash
mkdir -p /d/TG117/Work/s28-release
cd /d/TG117/Work/s28-release
git init -b main
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s26-pipeline-monitoring/code code
printf '__pycache__/\n*.pyc\n.databricks/\n' > .gitignore
ls code
```

**Expected:** `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

4. Run the tests and check the starting state:  
   *The last line counts any `s28` target already in the file.*

```bash
cd /d/TG117/Work/s28-release/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
grep -c '^  s28_release:' databricks.yml
```

**Expected:** `Ran 14 tests`, `OK`, and `0`. If anything differs, do not edit. Use **Start again**.

### Step 2 — Create your private repository

**Who:** you.  
**Starting state:** the folder holds `code` and `.gitignore`, with no commit.  
**Why:** tags, releases, the workflow, and the secret live in a repository you own.

1. In Git Bash, commit the copy:  
   *If Git asks for your name and email, set them and run the block again.*

```bash
cd /d/TG117/Work/s28-release
git add .gitignore code
git commit -m "Start Session 28 from s26-pipeline-monitoring/code"
git log -1 --oneline
```

**Expected:** a line ending `Start Session 28 from s26-pipeline-monitoring/code`.

2. Check that your GitHub sign-in may push workflow files:  
   *Without the `workflow` scope, GitHub refuses a push that adds a workflow.*

```bash
gh auth status
```

**Expected:** the token scopes include `workflow`. If not, run `gh auth refresh -s workflow`.

3. Create the private repository and push:

```bash
cd /d/TG117/Work/s28-release
gh repo create tg117-s28-release --private --source=. --remote=origin --push
gh repo view --json nameWithOwner,visibility --jq '.nameWithOwner + " " + .visibility'
```

**Expected:** `<your-user>/tg117-s28-release PRIVATE`. If the name already exists, use `tg117-s28-release-2`.

### Step 3 — Add the variables

**Who:** you.  
**Starting state:** the repository exists with no variables or secrets.  
**Why:** the runner cannot see your laptop, so GitHub has to hand it the settings.

1. In Git Bash, check your laptop sign-in:

```bash
databricks --version
databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])'
```

**Expected:** version 0.298.0 or newer, and your user name. If the sign-in has expired, run `databricks auth login -p FREE`.

2. Store your Databricks user name:  
   *The workflow checks the token belongs to this user before it deploys.*

```bash
cd /d/TG117/Work/s28-release
EXPECTED_USER="$(databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])' | tr -d '\r')"
gh variable set RELEASE_EXPECTED_USER --body "$EXPECTED_USER"
```

3. Copy your workspace address from the browser, up to `.com`, replace the placeholder, and run:

```bash
cd /d/TG117/Work/s28-release
gh variable set DATABRICKS_HOST --body "<your-workspace-address>"
gh variable list
```

**Expected:** `DATABRICKS_HOST` and `RELEASE_EXPECTED_USER`.

   <details>
   <summary><b>Add the variables in the GitHub UI instead</b></summary>

   Use this in place of items 2 and 3. Item 1 shows your user name.

   1. In your repository on GitHub, select **Settings**.
   2. Select **Secrets and variables**, then **Actions**.
   3. Open the **Variables** tab and select **New repository variable**.
   4. Enter `RELEASE_EXPECTED_USER` and your Databricks user name, then select **Add variable**.
   5. Select **New repository variable** again.
   6. Enter `DATABRICKS_HOST` and your workspace address up to `.com`, then select **Add variable**.

   </details>

### Step 4 — Create a token and store it as a secret

**Who:** you.  
**Starting state:** the variables are set. A GitHub runner has no Databricks login.  
**Why:** the workflow needs its own sign-in to deploy.

This step uses the command only. In the token screen you would pick API scopes by hand and copy the token yourself. The command does neither and never shows the token.

> [!CAUTION]
> A token is a password. Never print it, paste it into a file or chat, or put it in **Variables**.

1. In Git Bash, run this block, which creates a two-day token and sends it straight to the GitHub secret:  
   *The token never appears on your screen or in a file.*

```bash
cd /d/TG117/Work/s28-release
(set -o pipefail
databricks tokens create --comment session28-release-lab --lifetime-seconds 172800 -p FREE -o json \
  | python -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["token_value"])' \
  | gh secret set DATABRICKS_TOKEN) && echo "secret stored"
```

**Expected:** `secret stored`. If your workspace refuses to create a token, stop and ask the trainer. Do not work around the restriction.

2. Check the secret name:

```bash
cd /d/TG117/Work/s28-release
gh secret list
```

**Expected:** `DATABRICKS_TOKEN`. GitHub never shows its value.

### Step 5 — Create today's catalog

**Who:** you.  
**Starting state:** no catalog named `cl_ex_28` exists.  
**Why:** the released job writes its tables here.

> [!IMPORTANT]
> Use a `cl_ex_28` that nothing else writes to. The table history in Step 12 counts on a clean start.

1. In your Databricks workspace, select **SQL Editor** in the left sidebar and open a new query.
2. Run this statement with your SQL warehouse:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_28;
```

3. Run this statement:

```sql
SHOW CATALOGS LIKE 'cl_ex_28';
```

**Expected:** one row, `cl_ex_28`.

   <details>
   <summary><b>Create the catalog in Catalog Explorer instead</b></summary>

   Use this in place of items 1 and 2.

   1. In Databricks, select **Catalog**, then **Create catalog**.
   2. Enter `cl_ex_28`, keep the type **Standard**, and keep the storage setting offered.
   3. Select **Create**.
   4. On **Catalog created!**, select **Configure catalog**, add no grants, and save.

   Then run item 3 to check.

   </details>

---

## Part A — Build the release path

### Step 6 — Add the release target

**Who:** you.  
**Starting state:** `code/databricks.yml` has no `s28_release` target.  
**Why:** the released jobs get their own catalog, names, and release tag.

| Setting in `s28_release` | What it does |
|---|---|
| `catalog`, `prefix` | Keep today's data separate |
| `name_prefix` | Marks today's jobs with `[s28 <user>]` |
| `release_sha` | Writes the deployed commit ID on each job, as a job tag |
| `lock` | Stops two deploys from writing at the same time |

1. In Git Bash, run this block, which adds the target to the end of `databricks.yml`:  
   *It stops with a message if the target is already there.*

```bash
cd /d/TG117/Work/s28-release/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
text = p.read_text(encoding='utf-8')
if '\n  s28_release:' in text:
    raise SystemExit('s28_release already exists: no change')
if text.count('\ntargets:\n') != 1:
    raise SystemExit('unexpected databricks.yml: stop and ask the trainer')
target = '''  s28_release:
    mode: development
    variables:
      catalog: cl_ex_28
      prefix: ecomsphere17_s28
    presets:
      name_prefix: "[s28 ${workspace.current_user.short_name}] "
      tags:
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
'''
p.write_text(text.rstrip('\n') + '\n' + target, encoding='utf-8', newline='\n')
print('databricks.yml updated')
PY
```

**Expected:** `databricks.yml updated`.

2. Check the target without deploying anything:

```bash
cd /d/TG117/Work/s28-release/code
databricks bundle validate -t s28_release -p FREE
```

**Expected:** `Target: s28_release` and `Validation OK!`.

> [!WARNING]
> Do not deploy this target from your laptop. Today only the workflow deploys, so every live release has a tag.

### Step 7 — Create the workflow and the helper script

**Who:** you.  
**Starting state:** you have no workflow and no `scripts` folder.  
**Why:** the workflow is the one way a release reaches the workspace.

```mermaid
flowchart LR
 A["You enter a tag"] --> B["Check out the tag"]
 B --> C{"On main?"}
 C -->|No| X["Stop"]
 C -->|Yes| D["Run 14 tests"]
 D --> E["Check the sign-in"]
 E --> F["Deploy with release_sha"]
```

A failed check or test stops the run before the deploy.

1. In Git Bash, create the workflow in one block:  
   *It does nothing if the file already exists.*

```bash
cd /d/TG117/Work/s28-release
mkdir -p .github/workflows
if [ -e .github/workflows/s28-release.yml ]; then
  echo "s28-release.yml exists: inspect it, do not overwrite"
else
  cat > .github/workflows/s28-release.yml <<'YML'
name: S28 Release

# Started by hand. Deploys the commit that a tag names.
on:
  workflow_dispatch:
    inputs:
      tag:
        description: 'Release tag to deploy, such as v1'
        type: string
        required: true

permissions:
  contents: read

jobs:
  release:
    name: Release
    runs-on: ubuntu-latest
    timeout-minutes: 30
    # One release at a time.
    concurrency:
      group: s28-release
      cancel-in-progress: false
    env:
      DATABRICKS_AUTH_TYPE: pat
      DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
      EXPECTED_USER: ${{ vars.RELEASE_EXPECTED_USER }}
      TAG: ${{ inputs.tag }}
    steps:
      - name: Check the tag format
        run: |
          set -euo pipefail
          if ! [[ "$TAG" =~ ^v[0-9]+$ ]]; then
            echo "Enter a release tag such as v1, not a branch name or a commit ID."
            exit 1
          fi
      - name: Checkout the tag
        uses: actions/checkout@v6
        with:
          ref: refs/tags/${{ inputs.tag }}
          fetch-depth: 0
          persist-credentials: false
      - name: Check the release is on main
        run: |
          set -euo pipefail
          SHA="$(git rev-parse HEAD)"
          if ! git merge-base --is-ancestor "$SHA" origin/main; then
            echo "This tag is not on main. Only commits on main can be released."
            exit 1
          fi
          echo "SHA=$SHA" >> "$GITHUB_ENV"
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Run application tests
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Sign in and deploy the release
        working-directory: code
        shell: bash
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing DATABRICKS_HOST variable}"
          : "${DATABRICKS_TOKEN:?Missing DATABRICKS_TOKEN secret}"
          : "${EXPECTED_USER:?Missing RELEASE_EXPECTED_USER variable}"
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          databricks bundle validate -t s28_release --var="release_sha=$SHA"
          databricks bundle deploy -t s28_release --var="release_sha=$SHA"
      - name: Write the summary
        if: success()
        run: |
          {
            echo '### EcomSphere released'
            echo "- Release: \`$TAG\`"
            echo "- Commit ID (SHA): \`$SHA\`"
            echo '- Target: `s28_release`'
          } >> "$GITHUB_STEP_SUMMARY"
YML
fi
```

| Helper command | What it does | Runs the data job? |
|---|---|:---:|
| `release <tag>` | Creates the GitHub release, starts `S28 Release`, and waits | No |
| `live` | Shows which tag is on the deployed job | No |
| `run` | Runs the deployed job with batch 1 | Yes |

2. Create the helper script in one block:  
   *It gives you `release`, `live`, and `run`, so you never retype long commands.*

```bash
cd /d/TG117/Work/s28-release
mkdir -p scripts
if [ -e scripts/s28.sh ]; then
  echo "scripts/s28.sh exists: inspect it, do not overwrite"
else
  cat > scripts/s28.sh <<'SH'
#!/usr/bin/env bash
# Usage: bash scripts/s28.sh release <tag> | live | run
#   release: create the GitHub release, start "S28 Release" for the tag, and wait
#   live:    show which release is on the deployed pipeline job
#   run:     run the deployed pipeline job (batch 1) and wait
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILE=FREE

latest_run() {
  gh run list --workflow s28-release.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0' | tr -d '\r'
}

job_line() {
  databricks jobs list -p "$PROFILE" -o json | python -c '
import json, sys
found = [j for j in json.load(sys.stdin) if j["settings"]["name"].startswith("[s28 ") and j["settings"]["name"].endswith("-pipeline")]
if len(found) != 1:
    sys.exit(f"Expected one [s28 ...] pipeline job, found {len(found)}. Release a tag first.")
print(found[0]["job_id"], found[0]["settings"].get("tags", {}).get("release_sha", "none"))
' | tr -d '\r'
}

case "${1:-}" in
  release)
    TAG="${2:?Usage: bash scripts/s28.sh release <tag>}"
    git rev-parse -q --verify "refs/tags/$TAG" > /dev/null || { echo "No tag named $TAG"; exit 1; }
    gh release view "$TAG" > /dev/null 2>&1 || gh release create "$TAG" --verify-tag --title "$TAG" --notes "EcomSphere $TAG" > /dev/null
    OLD_ID="$(latest_run)"
    gh workflow run s28-release.yml --ref main -f tag="$TAG"
    RUN_ID="$OLD_ID"
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
      sleep 5
      RUN_ID="$(latest_run)"
      [ "$RUN_ID" != "$OLD_ID" ] && break
    done
    [ "$RUN_ID" != "$OLD_ID" ] || { echo 'GitHub has not listed the new run. Open the Actions tab.'; exit 1; }
    gh run watch "$RUN_ID" --exit-status
    ;;
  live)
    LINE="$(job_line)"
    read -r _ SHA <<< "$LINE"
    NAMES="$(git tag --points-at "$SHA" 2>/dev/null | tr '\n' ' ' || true)"
    echo "Live release: ${NAMES:-no tag }(commit ${SHA:0:7})"
    ;;
  run)
    LINE="$(job_line)"
    read -r JOB_ID _ <<< "$LINE"
    databricks jobs run-now "$JOB_ID" -p "$PROFILE" -o json | python -c 'import json,sys; print("Job run result:", json.load(sys.stdin)["state"]["result_state"])'
    ;;
  *)
    echo 'Usage: bash scripts/s28.sh release <tag> | live | run'
    exit 1
    ;;
esac
SH
fi
```

3. Check the script, then commit and push:  
   *`bash -n` reads the script without running it.*

```bash
cd /d/TG117/Work/s28-release
bash -n scripts/s28.sh && echo "script syntax ok"
git add .github scripts code/databricks.yml
git commit -m "Session 28: Add the release target, workflow, and helper"
git push origin main
```

**Expected:** `script syntax ok`, a commit, and a push.

<details>
<summary><b>How the workflow and the script work</b></summary>

- The workflow file is read from `main`. The code it deploys is read from the tag. So an old tag is released by today's workflow.
- The workflow passes the commit ID as `release_sha`, and the target writes it on each job as a tag.
- `live` reads that job tag from the workspace and finds the Git tag on the same commit.
- `run` starts the job with its default parameters, `batch=1` and `demo_fail=NO`.

</details>

---

## Part B — Release a good version

### Step 8 — Release v1

**Who:** you.  
**Starting state:** the workflow is on `main`. Nothing is deployed.  
**Why:** a rollback needs a release that you have seen work.

1. In Git Bash, tag the commit as `v1`:  
   *The tag fixes the name to this commit, even after `main` moves.*

```bash
cd /d/TG117/Work/s28-release
git tag -a v1 -m "EcomSphere v1"
git push origin v1
```

2. Release it, and wait for the green check:

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh release v1
```

**Expected:** the steps of **Release** with green checks.

   <details>
   <summary><b>Release v1 in the GitHub UI instead</b></summary>

   1. In your repository on GitHub, select **Releases**.
   2. Select **Draft a new release**.
   3. In **Choose a tag**, select `v1`.
   4. Enter `v1` as the title, then select **Publish release**.
   5. Open the **Actions** tab, then select **S28 Release**.
   6. Select **Run workflow**, keep branch `main`, and enter `v1`.
   7. Select **Run workflow**, then open the new run and wait for the green check.

   </details>

3. Ask what is live:

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh live
```

**Expected:** `Live release: v1` and a short commit ID.

   <details>
   <summary><b>Check the live release in the UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s28 …] ecomsphere-session17-pipeline`.
   2. In **Job details**, find the tag `release_sha`.
   3. In your repository on GitHub, open the list of tags.
   4. Check that the commit shown for `v1` matches the start of `release_sha`.

   </details>

4. Run the job. It takes about 5 to 10 minutes:

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh run
```

**Expected:** `Job run result: SUCCESS`.

   <details>
   <summary><b>Run the job in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s28 …] ecomsphere-session17-pipeline`.
   2. Select **Run now**.
      *The job's defaults are already `batch=1` and `demo_fail=NO`.*
   3. Open the **Runs** tab and wait until the new run shows **Succeeded**.

   </details>

5. In the **SQL Editor**, run this query, which reads the daily sales numbers:

```sql
SELECT total_orders, total_revenue, avg_order_value
FROM cl_ex_28.ecomsphere17_s28_gold.mart_daily_sales;
```

**Expected:** one row. Two orders of 110 each average 110.

| total_orders | total_revenue | avg_order_value |
|---:|---:|---:|
| 2 | 220.00 | 110.00 |

---

## Part C — Release a bad version

### Step 9 — Make a change that looks fine

**Who:** you.  
**Starting state:** `v1` is live and the average is 110.00.  
**Why:** you need a fault that tests and the job do not catch.

| For this one day | `v1` | `v2` |
|---|---:|---:|
| Total revenue | 220 | 220 |
| Divided by | 2 orders | 1 date |
| Average order value | 110 | 220 |

1. In Git Bash, change what the average is divided by, in `gold.py`:  
   *It now divides by the number of days, not the number of orders.*

```bash
cd /d/TG117/Work/s28-release/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('notebooks/ecomsphere/gold.py')
text = p.read_bytes().decode('utf-8')
old = 'try_divide(sum(net_line_amount),count(DISTINCT order_id))'
new = 'try_divide(sum(net_line_amount),count(DISTINCT cast(order_date AS DATE)))'
if new in text:
    raise SystemExit('already changed: no change')
assert text.count(old) == 1, 'unexpected gold.py: stop and ask the trainer'
p.write_bytes(text.replace(old, new).encode('utf-8'))
print('gold.py updated')
PY
```

2. Run the tests:

```bash
cd /d/TG117/Work/s28-release/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
```

**Expected:** `Ran 14 tests` and `OK`. No test reads this column.

3. Commit the change, tag it `v2`, and push both:

```bash
cd /d/TG117/Work/s28-release
git add code/notebooks/ecomsphere/gold.py
git commit -m "Change the average order value"
git tag -a v2 -m "EcomSphere v2"
git push origin main v2
```

**Expected:** a commit, and pushes of `main` and `v2`.

### Step 10 — Release v2 and find the wrong number

**Who:** you.  
**Starting state:** `v2` is tagged and not deployed.  
**Why:** a green release and a green run are not proof that the numbers are right.

1. In Git Bash, release `v2`:

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh release v2
```

**Expected:** the steps of **Release** with green checks.

   <details>
   <summary><b>Release v2 in the GitHub UI instead</b></summary>

   1. In your repository on GitHub, select **Releases**.
   2. Select **Draft a new release**.
   3. In **Choose a tag**, select `v2`.
   4. Enter `v2` as the title, then select **Publish release**.
   5. Open the **Actions** tab, then select **S28 Release**.
   6. Select **Run workflow**, keep branch `main`, and enter `v2`.
   7. Select **Run workflow**, then open the new run and wait for the green check.

   </details>

2. Run the job:

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh run
```

**Expected:** `Job run result: SUCCESS`.

   <details>
   <summary><b>Run the job in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s28 …] ecomsphere-session17-pipeline`.
   2. Select **Run now**.
      *The job's defaults are already `batch=1` and `demo_fail=NO`.*
   3. Open the **Runs** tab and wait until the new run shows **Succeeded**.

   </details>

3. In the **SQL Editor**, run this query:

```sql
SELECT total_orders, total_revenue, avg_order_value
FROM cl_ex_28.ecomsphere17_s28_gold.mart_daily_sales;
```

**Expected:** orders and revenue are right, and the average is wrong.

| total_orders | total_revenue | avg_order_value |
|---:|---:|---:|
| 2 | 220.00 | **220.00** |

<details>
<summary><b>Why the job did not catch it</b></summary>

The job's `reconciliation` task checks the line count and the revenue of this table. It does not check the average. A check only protects the columns it reads.

</details>

---

## Part D — Roll back and repair

```mermaid
flowchart LR
 A["Live v2, Gold 220"] -->|Step 11: deploy v1| B["Live v1, Gold 220"]
 B -->|Step 12: run the job| C["Live v1, Gold 110"]
```

### Step 11 — Roll back the code

**Who:** you.  
**Starting state:** `v2` is live and the average is 220.00.  
**Why:** the fastest safe move is to release what worked before, and fix the code later.

1. In Git Bash, list your releases and ask what is live:

```bash
cd /d/TG117/Work/s28-release
gh release list
bash scripts/s28.sh live
```

**Expected:** `v1` and `v2` in the list, and `Live release: v2`.

2. Release `v1` again:  
   *A rollback uses the same workflow as any release.*

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh release v1
bash scripts/s28.sh live
```

**Expected:** green checks, then `Live release: v1`.

   <details>
   <summary><b>Deploy v1 from the GitHub UI instead</b></summary>

   The `v1` release page already exists, so you only start the workflow.

   1. In your repository on GitHub, open the **Actions** tab.
   2. Select **S28 Release**, then **Run workflow**.
   3. Keep branch `main`, enter `v1`, and select **Run workflow**.
   4. Open the new run and wait for the green check.

   </details>

   <details>
   <summary><b>Check the live release in the UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s28 …] ecomsphere-session17-pipeline`.
   2. In **Job details**, find the tag `release_sha`.
   3. In your repository on GitHub, open the list of tags.
   4. Check that the commit shown for `v1` matches the start of `release_sha`.

   </details>

3. In the **SQL Editor**, run this query. Do not run the job first:

```sql
SELECT total_orders, total_revenue, avg_order_value
FROM cl_ex_28.ecomsphere17_s28_gold.mart_daily_sales;
```

**Expected:** average order value **220.00**. The code is rolled back, and the data is not.

### Step 12 — Repair the table

**Who:** you.  
**Starting state:** `v1` is live and the table still holds the number from `v2`.  
**Why:** this table is rebuilt on every run, so a run with good code replaces the wrong number.

1. In Git Bash, run the job:

```bash
cd /d/TG117/Work/s28-release
bash scripts/s28.sh run
```

**Expected:** `Job run result: SUCCESS`. Running batch 1 again adds no new data.

   <details>
   <summary><b>Run the job in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s28 …] ecomsphere-session17-pipeline`.
   2. Select **Run now**.
      *The job's defaults are already `batch=1` and `demo_fail=NO`.*
   3. Open the **Runs** tab and wait until the new run shows **Succeeded**.

   </details>

2. In the **SQL Editor**, run this query:

```sql
SELECT total_orders, total_revenue, avg_order_value
FROM cl_ex_28.ecomsphere17_s28_gold.mart_daily_sales;
```

**Expected:** 2 orders, revenue 220.00, average order value 110.00.

3. Run this statement, which lists the versions of the table:

```sql
DESCRIBE HISTORY cl_ex_28.ecomsphere17_s28_gold.mart_daily_sales;
```

   <details>
   <summary><b>See the history in Catalog Explorer instead</b></summary>

   1. In Databricks, select **Catalog**, then `cl_ex_28`, then `ecomsphere17_s28_gold`.
   2. Open the table `mart_daily_sales`.
   3. Open the **History** tab.

   </details>

**Expected:** three versions in a clean lab, one for each job run. The history shows versions and times, not release names or averages.

   | Table version | Written by | Average it holds |
   |---:|---|---:|
   | 0 | The `v1` run | 110.00 |
   | 1 | The `v2` run | 220.00 |
   | 2 | The run after the rollback | 110.00 |

4. Run this query, which reads the table as it was after the bad run:

```sql
SELECT avg_order_value
FROM cl_ex_28.ecomsphere17_s28_gold.mart_daily_sales VERSION AS OF 1;
```

**Expected:** 220.00, what readers saw while `v2` was live. The query only reads; the table still holds 110.00.

---

## Part E — Fix main

### Step 13 — Undo the bad commit and release v3

**Who:** you.  
**Starting state:** `v1` is live. `main` still holds the change from `v2`.  
**Why:** the next release is made from `main`, so it would bring the fault back.

```mermaid
flowchart LR
 A["v1: good"] --> B["v2: bad"] --> C["v3: revert of v2"]
```

1. In Git Bash, undo the commit that `v2` names:  
   *`revert` adds a new commit and keeps the history.*

```bash
cd /d/TG117/Work/s28-release
git revert --no-edit v2
git diff --stat v1 HEAD -- code
```

**Expected:** a commit that starts `Revert`, and no output from `git diff`. The code equals `v1`.

2. Tag it `v3`, push, and release it:

```bash
cd /d/TG117/Work/s28-release
git tag -a v3 -m "EcomSphere v3"
git push origin main v3
bash scripts/s28.sh release v3
bash scripts/s28.sh live
```

**Expected:** green checks, then `Live release: v3`.

   <details>
   <summary><b>Release v3 in the UI instead</b></summary>

   Use this in place of item 2.

   1. In Git Bash, tag the revert and push it:

   ```bash
   cd /d/TG117/Work/s28-release
   git tag -a v3 -m "EcomSphere v3"
   git push origin main v3
   ```

   2. In your repository on GitHub, select **Releases**, then **Draft a new release**.
   3. In **Choose a tag**, select `v3`.
   4. Enter `v3` as the title, then select **Publish release**.
   5. Open the **Actions** tab, select **S28 Release**, then **Run workflow**.
   6. Keep branch `main`, enter `v3`, select **Run workflow**, and wait for the green check.
   7. In Databricks, select **Jobs & Pipelines**, then open `[s28 …] ecomsphere-session17-pipeline`.
   8. In **Job details**, check that the tag `release_sha` matches the commit of `v3`.

   </details>

> [!NOTE]
> Never delete or move `v2`. It is the record of what was live.

No job run is needed here. Step 12 already repaired the table.

#### Where you ended

| Question | Answer |
|---|---|
| Which release is live? | `v3` |
| What is on `main`? | The revert commit, tagged `v3` |
| What is the average in Gold? | 110.00, from the run after the rollback |
| Can you still trace the bad release? | Yes: tag `v2`, its GitHub release, and the table history |

---

## After class

### Step 14 — Clean up

**Who:** you.  
**Starting state:** two jobs, one catalog, one token, and one secret.  
**Why:** a lab credential and unused jobs should not stay behind.

1. In Git Bash, remove today's jobs and deployed files:

```bash
cd /d/TG117/Work/s28-release/code
databricks bundle destroy -t s28_release -p FREE
```

2. Read the list of what will be deleted, then type `y`.

**Expected:** `Destroy complete!`

> [!CAUTION]
> The next statement deletes a whole catalog. Check that the name is `cl_ex_28` before you run it.

3. In the **SQL Editor**, delete today's catalog:

```sql
DROP CATALOG IF EXISTS cl_ex_28 CASCADE;
```

4. In Git Bash, delete the secret:

```bash
cd /d/TG117/Work/s28-release
gh secret delete DATABRICKS_TOKEN
gh secret list
```

**Expected:** no `DATABRICKS_TOKEN` in the list.

5. Revoke the token, so it stops working:  
   *The block revokes only tokens with today's comment.*

```bash
for ID in $(databricks tokens list -p FREE -o json | python -c 'import json,sys; print(*[t["token_id"] for t in json.load(sys.stdin) if t.get("comment")=="session28-release-lab"])' | tr -d '\r'); do
  databricks tokens delete "$ID" -p FREE && echo "token revoked"
done
```

**Expected:** `token revoked`.

### Start again

1. If the jobs exist, run items 1 and 2 of Step 14.
2. Run item 3 of Step 14.
3. If you created the secret and token, run items 4 and 5 of Step 14.
4. Use a new folder, `/d/TG117/Work/s28-release-2`, and a new repository, `tg117-s28-release-2`, from Step 1.

## Troubleshooting

| Symptom | What to check |
|---|---|
| `git push` is refused for a workflow file | Run `gh auth refresh -s workflow`, then push again. |
| `gh workflow run` cannot find the workflow | Step 7 item 3 pushed to `main`. Check it in the **Actions** tab. |
| The run fails at **Checkout the tag** | The tag was not pushed. Run `git push origin <tag>`. |
| `Unexpected Databricks identity`, 401, or 403 | Check the workspace address and the token. An expired token needs a new one: run Step 4 again. |
| `Failed to acquire deployment lock` | Wait for any other release run to finish. If it repeats, read the whole error and ask the trainer. Never use `--force-lock`. |
| `Expected one [s28 ...] pipeline job, found 0` | No release has deployed yet. Read the failed release run. |
| `Expected one [s28 ...] pipeline job, found 2` | Check that you are in your own workspace. Destroy the extra `[s28 …]` job's deployment before you run anything. |
| `DESCRIBE HISTORY` shows more than three versions | Something else wrote to the table. Find the `v2` run by its time before you use `VERSION AS OF`. |
| The job run fails at `setup` | Check that `cl_ex_28` exists. |
| `live` shows `no tag` | The job was deployed from a commit without a tag, such as from your laptop. Release a tag again. |
| The average stays 220.00 after the rollback run | Run `bash scripts/s28.sh live`. If it shows `v2`, release `v1` again, then run the job. |

## Check your understanding

1. You released `v1` again and the number is still wrong. Why?
2. Why fix `main` after a rollback that already works?
3. A job is green. What has that proved about the numbers?
4. Is table version 1 the same thing as tag `v1`?

<details>
<summary><b>Answers</b></summary>

1. A deploy changes the job. The table changes only when the job runs.
2. The next release is built from `main`, which still holds the fault.
3. Only what its checks read. Today they did not read the average.
4. No. A tag names a commit of the code. A table version is one state of the data.

</details>

## FAQ

<details>
<summary><b>Can every table be repaired by running the job again?</b></summary>

No. This table is rebuilt from trusted data on every run. A table that is appended to or merged into keeps the bad rows. Those need a targeted fix or a restore, planned with the data owner.

</details>

<details>
<summary><b>Why not use Delta RESTORE?</b></summary>

`RESTORE TABLE ... TO VERSION AS OF` puts one table back. It does not move watermarks, checkpoints, or other tables with it. Today a rerun repairs the table and keeps everything consistent.

</details>

<details>
<summary><b>Why a tag and not the branch name?</b></summary>

A branch moves with every commit. A tag stays on one commit, so `v1` means the same code next month.

</details>

<details>
<summary><b>What would a team add?</b></summary>

A pull request for every change, a check on each business number, approval before a production release, and a sign-in for the workflow that is not a person's token.

</details>

## References

- [Databricks bundle CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Databricks jobs CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/reference/jobs-commands)
- [Delta table history](https://docs.databricks.com/aws/en/delta/history)
- [GitHub: manually running a workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [GitHub CLI: `gh release create`](https://cli.github.com/manual/gh_release_create)
