# Session 29 — Complete end-to-end EcomSphere production lifecycle

**60 minutes · GitHub Actions, GitHub CLI and web UI, Git tags, Databricks bundle, CLI and web UI, Databricks SQL**

## Today at a glance

**The problem**

- A change to EcomSphere passes its unit tests and can still publish a wrong number.
- After a release, someone asks: what was tested, what is live, what did the last run do, and how do we go back?

**What you build**

- One small change: a new column, `avg_items_per_order`, in the daily sales table.
- A path for it: pull request, check on Test, release, run, and rollback.

**What you will see**

The data is one day of simulated sales: two orders, one item each.

| Moment | Live release | What you see |
|---|---|---|
| Before class | `v1` | The daily sales table has no `avg_items_per_order`. One run fails on purpose |
| Good change checked on Test | `v1` | Status `success` on `v2` |
| Bad change checked on Test | `v2` | Unit tests green, value 2.00 instead of 1.00, status `failure` |
| Release the bad change | `v2` | Refused |
| Run the good change | `v2` | `avg_items_per_order` = 1.00 |
| Roll back | `v1` | The column is gone after the next run |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. Edit and deploy from your laptop.** | How the course started. | Nothing records what was tested or what is live. |
| **2. Pull request with unit tests.** Step 12. | Tests run before the merge. | The tests never read the published numbers. |
| **3. Check one commit on Test.** Steps 13–14. | A workflow runs the pipeline and compares numbers. | Someone could still release a commit that failed. |
| **4. Release only a commit that passed.** Steps 17–18. | The release workflow reads the result first. | A good release can still fail when it runs. |
| **5. Watch the run and recover.** Steps 15 and 20. | Read the failure, run again, roll back. | Rolling back code does not undo data by itself. |

| Time | What you do | Section |
|---|---|---|
| Before class | Build the path, release and run `v1`, start a failing run | [Steps 1–10](#before-class) |
| 0–10 min | Walk through what is already built | [Part A](#part-a--catch-up) |
| 10–22 min | Send the good change to Test, then the bad one | [Part B](#part-b--test-two-changes) |
| 22–32 min | Read the failed run and place every control | [Part C](#part-c--while-test-works) |
| 32–45 min | Release the good change; the bad one is refused | [Part D](#part-d--release) |
| 45–60 min | Fix `main` and roll back | [Part E](#part-e--fix-main-and-roll-back) |
| After class | Read any run still going, then clean up | [Step 21](#step-21--clean-up) |

> [!NOTE]
> A job run takes anywhere from 5 to 20 minutes, so the times are a guide. Never wait and watch a run: go on to the next step.

## Commands or UI

Where a step has a UI block, use **one** of the two. Do not start the same check, release, or job run both ways.

| Action | Commands or SQL | Web UI |
|---|:---:|:---:|
| Copy and edit code, commit, tag, push, revert | ✓ | — |
| Create the catalogs | ✓ | ✓ Databricks |
| Add the two variables | ✓ | ✓ GitHub |
| Create the token and store it | ✓ | — |
| Start a check on Test, or a release | ✓ | ✓ GitHub |
| Run the job and read the run | ✓ | ✓ Databricks |
| Read the numbers and the audit table | ✓ | — |
| Clean up | ✓ | — |

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s28-release-management-rollback/code/   existing: the source of your copy

Your working folder and private repository: /d/TG117/Work/s29-lifecycle
├── .github/workflows/
│   ├── s29-ci.yml              NEW: unit tests on a pull request
│   ├── s29-validate.yml        NEW: checks one commit on Test
│   └── s29-release.yml         NEW: releases one tag, only if it passed
├── scripts/
│   ├── s29_check.py            NEW: compares Test with expected numbers
│   └── s29.sh                  NEW: short commands you use all session
└── code/                       NEW: a copy of the Session 28 code
    ├── databricks.yml          MODIFIED: targets s27_secure, s29_test, s29_prod
    └── notebooks/ecomsphere/gold.py   changed by today's releases
```

| Object | What it is | Why it exists |
|---|---|---|
| `s29_test` | A bundle target with catalog `cl_ex_29_test` | A place to run a commit before anyone uses it |
| `s29_prod` | A bundle target with catalog `cl_ex_29` | Plays the part of Production today |
| `release-validation` | A commit status on GitHub | Records whether a commit passed on Test |

> [!IMPORTANT]
> `s29_prod` is a lab target in your one workspace. It shows the release path. It is not a production setup.

| Term | What it means |
|---|---|
| **Commit ID (SHA)** | Git's 40-character name for one saved version of the code. |
| **Tag** | A short name, such as `v2`, fixed to one commit. |
| **CI** | Tests that run by themselves on a pull request. |
| **Validation** | Running the pipeline on Test for one commit and comparing the numbers. |
| **Gate** | A check that decides whether a commit may move on. |
| **Live release** | The commit on the deployed `s29_prod` job. The job tag `release_sha` holds its ID. |
| **Rollback** | Releasing the last good tag again. |
| **Audit table** | `pipeline_run_audit`: one row for each job run, with its status. |

```mermaid
flowchart LR
 A[Pull request + tests] --> B[Merge and tag]
 B --> C[Run on Test, check numbers]
 C -->|success| D[Release]
 C -->|failure| X[Refused]
 D --> E[Run and watch]
 E -->|problem| F[Run again or roll back]
```

<details>
<summary><b>If you took Sessions 25–28: what changes</b></summary>

- The check on Test runs batch 1 only, and Test is not reset first.
- The release workflow now refuses a tag whose commit did not pass on Test.
- Git tags are used without GitHub release pages.
- You start from the Session 28 code, in a new folder with a new private repository.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | Your own learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Accounts | A GitHub account, with `gh auth login` already done | github.com |
| Tools | Git Bash, Python 3.10 or newer, Git, GitHub CLI (`gh`), Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, change it in the commands and in `scripts/s29.sh`. | Your laptop |
| Credential | A two-day Databricks token | Step 7 |
| Data | Simulated data only | — |

---

## Before class

Allow about 45 minutes. Much of it is waiting for Databricks. These steps can also be shown in class to explain how the path was built.

### Step 1 — Copy the code into a new working folder

**Who:** you.  
**Starting state:** you have a clone of the course repository at `/d/TG117/Projects/ecomsphere-databricks`. `/d/TG117/Work/s29-lifecycle` does not exist.  
**Why:** a separate folder means nothing you do today changes the course repository.

1. In Git Bash, update the clone and check the source folder:  
   *`--ff-only` stops instead of creating a merge of your own.*

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git switch main
git fetch origin
git merge --ff-only origin/main
ls -d s28-release-management-rollback/code
```

**Expected:** `Already up to date.` or a fast-forward, then `s28-release-management-rollback/code`. If you have no clone, first run `git clone https://github.com/tg117official/ecomsphere-databricks.git` inside `/d/TG117/Projects`.

2. Copy the code into a new folder and make it a Git repository:  
   *The copy is skipped if `code` exists, so a repeat never overwrites your work.*

```bash
mkdir -p /d/TG117/Work/s29-lifecycle
cd /d/TG117/Work/s29-lifecycle
git init -b main
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s28-release-management-rollback/code code
printf '__pycache__/\n*.pyc\n.databricks/\n' > .gitignore
ls code
```

**Expected:** `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

3. Run the tests:  
   *You want a working start before you change anything.*

```bash
cd /d/TG117/Work/s29-lifecycle/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
```

**Expected:** `Ran 14 tests` and `OK`.

### Step 2 — Create the two catalogs

**Who:** you.  
**Starting state:** no catalog named `cl_ex_29` or `cl_ex_29_test` exists.  
**Why:** Test and the release target need separate data.

1. In your Databricks workspace, select **SQL Editor** in the left sidebar and open a new query.
2. Run these statements with your SQL warehouse:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_29_test;
CREATE CATALOG IF NOT EXISTS cl_ex_29;
```

3. Run this statement:

```sql
SHOW CATALOGS LIKE 'cl_ex_29*';
```

**Expected:** two rows, `cl_ex_29` and `cl_ex_29_test`.

   <details>
   <summary><b>Create the catalogs in Catalog Explorer instead</b></summary>

   Use this in place of items 1 and 2.

   1. In Databricks, select **Catalog**, then **Create catalog**.
   2. Enter `cl_ex_29_test`, keep the type **Standard**, and keep the storage setting offered.
   3. Select **Create**.
   4. Do the same for `cl_ex_29`.

   </details>

### Step 3 — Add the targets

**Who:** you.  
**Starting state:** `code/databricks.yml` has no `s27_secure`, `s29_test`, or `s29_prod` target.  
**Why:** the file becomes the complete list of the places EcomSphere can be deployed.

| Target | Catalog | What it is for |
|---|---|---|
| `s27_secure` | `cl_ex_27` | Session 27's service principal setup. Kept, not deployed today |
| `s29_test` | `cl_ex_29_test` | Checking a commit |
| `s29_prod` | `cl_ex_29` | The released job |

1. In Git Bash, run this block, which adds the three targets and the variable `runner_id`:  
   *It stops with a message if a target is already there.*

```bash
cd /d/TG117/Work/s29-lifecycle/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
text = p.read_text(encoding='utf-8')
if '\n  s29_test:' in text:
    raise SystemExit('s29_test already exists: no change')
if text.count('\nvariables:\n') != 1 or text.count('\ntargets:\n') != 1 or '\n  s27_secure:' in text:
    raise SystemExit('unexpected databricks.yml: stop and ask the trainer')
text = text.replace('\nvariables:\n', '''
variables:
  runner_id:
    description: Application ID of the service principal that runs the S27 jobs
    default: not-set
''')
targets = '''  s27_secure:
    mode: development
    run_as:
      service_principal_name: ${var.runner_id}
    permissions:
      - level: CAN_MANAGE
        user_name: ${workspace.current_user.userName}
      - level: CAN_VIEW
        service_principal_name: ${var.runner_id}
    variables:
      catalog: cl_ex_27
      prefix: ecomsphere17_s27
    presets:
      name_prefix: "[s27 ${workspace.current_user.short_name}] "
  s29_test:
    mode: development
    variables:
      catalog: cl_ex_29_test
      prefix: ecomsphere17_s29_test
    presets:
      name_prefix: "[s29-test ${workspace.current_user.short_name}] "
      tags:
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
  s29_prod:
    mode: development
    variables:
      catalog: cl_ex_29
      prefix: ecomsphere17_s29
    presets:
      name_prefix: "[s29-prod ${workspace.current_user.short_name}] "
      tags:
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
'''
p.write_text(text.rstrip('\n') + '\n' + targets, encoding='utf-8', newline='\n')
print('databricks.yml updated')
PY
```

**Expected:** `databricks.yml updated`.

2. Check the two targets you use today, without deploying:

```bash
cd /d/TG117/Work/s29-lifecycle/code
databricks bundle validate -t s29_test -p FREE
databricks bundle validate -t s29_prod -p FREE
```

**Expected:** `Validation OK!` twice.

> [!WARNING]
> Do not deploy these targets from your laptop. Today only the workflows deploy.

### Step 4 — Create the check script and the helper

**Who:** you.  
**Starting state:** you have no `scripts` folder.  
**Why:** the expected numbers live outside `code/`, so a code change cannot quietly change them.

1. In Git Bash, create the check script in one block:  
   *It reads the daily sales table on Test and compares each value.*

```bash
cd /d/TG117/Work/s29-lifecycle
mkdir -p scripts
if [ -e scripts/s29_check.py ]; then
  echo "scripts/s29_check.py exists: inspect it, do not overwrite"
else
  cat > scripts/s29_check.py <<'PY'
"""Compare the daily sales table on Test with the numbers a release must produce.

Reads DATABRICKS_HOST and DATABRICKS_TOKEN. Uses only the Python standard library.
This file lives outside code/, so the application cannot change what it checks.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal

TABLE = '`cl_ex_29_test`.`ecomsphere17_s29_test_gold`.`mart_daily_sales`'
# Batch 1: two orders of 110, one item each.
EXPECTED = {
    'total_orders': '2',
    'total_order_items': '2',
    'total_revenue': '220.00',
    'avg_order_value': '110.00',
}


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


def main():
    warehouses = call('GET', '/api/2.0/sql/warehouses').get('warehouses', [])
    if not warehouses:
        sys.exit('No SQL warehouse found: open SQL Warehouses and start one.')
    answer = call('POST', '/api/2.0/sql/statements', {
        'warehouse_id': warehouses[0]['id'], 'statement': 'SELECT * FROM ' + TABLE,
        'wait_timeout': '50s', 'on_wait_timeout': 'CONTINUE'})
    for _ in range(36):
        if answer['status']['state'] not in ('PENDING', 'RUNNING'):
            break
        time.sleep(5)
        answer = call('GET', '/api/2.0/sql/statements/' + answer['statement_id'])
    if answer['status']['state'] != 'SUCCEEDED':
        sys.exit('Query failed: ' + str(answer['status'].get('error', answer['status']['state']))[:300])
    rows = answer.get('result', {}).get('data_array', [])
    if len(rows) != 1:
        sys.exit(f'Expected one row, found {len(rows)}')
    actual = dict(zip((c['name'] for c in answer['manifest']['schema']['columns']), rows[0]))
    passed = True
    for name, want in EXPECTED.items():
        got = actual.get(name)
        ok = got is not None and Decimal(got) == Decimal(want)
        passed = passed and ok
        print(f'CHECK {name:<22} expected {want}, found {got}  {"OK" if ok else "WRONG"}')
    print('RESULT: ' + ('PASS' if passed else 'FAIL'))
    sys.exit(0 if passed else 1)


main()
PY
fi
```

**Expected:** a new file `scripts/s29_check.py`.

2. Create the helper script in one block:  
   *It gives you short commands, so you never retype long ones.*

```bash
cd /d/TG117/Work/s29-lifecycle
if [ -e scripts/s29.sh ]; then
  echo "scripts/s29.sh exists: inspect it, do not overwrite"
else
  cat > scripts/s29.sh <<'SH'
#!/usr/bin/env bash
# Usage: bash scripts/s29.sh validate <tag> | wait <tag> | status | release <tag> | live | run [YES] | result
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILE=FREE

latest_run() {
  gh run list --workflow "$1" --event workflow_dispatch --limit 1 --json databaseId --jq '.[0].databaseId // 0' | tr -d '\r'
}

# Start a workflow and remember the number of the new run.
start() {
  local workflow="$1" input="$2" note="$3" old id
  old="$(latest_run "$workflow")"
  gh workflow run "$workflow" --ref main -f "$input"
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 5
    id="$(latest_run "$workflow")"
    if [ "$id" != "$old" ]; then
      echo "$id" > ".git/$note"
      echo "Run page: $(gh run view "$id" --json url --jq .url)"
      return 0
    fi
  done
  echo 'GitHub has not listed the new run. Open the Actions tab.'
  return 1
}

commit_of() {
  git rev-parse -q --verify "refs/tags/$1^{commit}" || { echo "No tag named $1" >&2; exit 1; }
}

state_of() {
  gh api "repos/{owner}/{repo}/commits/$1/statuses" --jq '[.[] | select(.context=="release-validation")][0].state // "none"' | tr -d '\r'
}

job_line() {
  databricks jobs list -p "$PROFILE" -o json | python -c '
import json, sys
found = [j for j in json.load(sys.stdin) if j["settings"]["name"].startswith("[s29-prod ") and j["settings"]["name"].endswith("-pipeline")]
if len(found) != 1:
    sys.exit(f"Expected one [s29-prod ...] pipeline job, found {len(found)}. Release a tag first.")
print(found[0]["job_id"], found[0]["settings"].get("tags", {}).get("release_sha", "none"))
' | tr -d '\r'
}

case "${1:-}" in
  validate)
    TAG="${2:?Usage: bash scripts/s29.sh validate <tag>}"
    SHA="$(commit_of "$TAG")"
    start s29-validate.yml "commit_id=$SHA" "s29_validate_$TAG"
    echo "Started the check of $TAG (commit ${SHA:0:7}) on Test."
    ;;
  wait)
    TAG="${2:?Usage: bash scripts/s29.sh wait <tag>}"
    SHA="$(commit_of "$TAG")"
    ID="$(cat ".git/s29_validate_$TAG")"
    echo "Waiting for the check of $TAG..."
    gh run watch "$ID" > /dev/null || true
    gh run view "$ID" --log | grep -oE '(CHECK .*|RESULT: (PASS|FAIL))' || echo 'No check lines. Open the run page and read the first red step.'
    echo "$TAG release-validation = $(state_of "$SHA")"
    ;;
  status)
    for TAG in $(git tag --list 'v*' | tr -d '\r'); do
      SHA="$(commit_of "$TAG")"
      echo "$TAG ${SHA:0:7} release-validation = $(state_of "$SHA")"
    done
    ;;
  release)
    TAG="${2:?Usage: bash scripts/s29.sh release <tag>}"
    commit_of "$TAG" > /dev/null
    start s29-release.yml "tag=$TAG" s29_release
    gh run watch "$(cat .git/s29_release)" --exit-status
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
    databricks jobs run-now --no-wait -p "$PROFILE" -o json --json "{\"job_id\": $JOB_ID, \"job_parameters\": {\"demo_fail\": \"${2:-NO}\"}}" \
      | python -c 'import json,sys; print(json.load(sys.stdin)["run_id"])' | tr -d '\r' > .git/s29_job_run
    databricks jobs get-run "$(cat .git/s29_job_run)" -p "$PROFILE" -o json | python -c 'import json,sys; print("Run page:", json.load(sys.stdin)["run_page_url"])'
    ;;
  result)
    export PYTHONIOENCODING=utf-8
    python - "$(cat .git/s29_job_run)" "$PROFILE" <<'PY'
import json, subprocess, sys, time
run_id, profile = sys.argv[1], sys.argv[2]

def cli(*args):
    out = subprocess.run(['databricks', 'jobs', *args, '-p', profile, '-o', 'json'], capture_output=True, encoding='utf-8')
    if out.returncode:
        sys.exit(out.stderr.strip())
    return json.loads(out.stdout)

while True:
    run = cli('get-run', run_id)
    state = run['state']
    if state['life_cycle_state'] in ('TERMINATED', 'SKIPPED', 'INTERNAL_ERROR'):
        break
    time.sleep(20)
print('Job run result:', state.get('result_state', state['life_cycle_state']))
for task in run['tasks']:
    result = task['state'].get('result_state')
    if result == 'SUCCESS':
        continue
    print(f"  {task['task_key']}: {result}")
    if result == 'FAILED':
        error = cli('get-run-output', str(task['run_id'])).get('error', '')
        print('    ' + error.splitlines()[0][:200] if error else '    (open the run page)')
PY
    ;;
  *)
    echo 'Usage: bash scripts/s29.sh validate <tag> | wait <tag> | status | release <tag> | live | run [YES] | result'
    exit 1
    ;;
esac
SH
fi
```

**Expected:** a new file `scripts/s29.sh`.

3. Check both scripts:  
   *These checks read the files without running them.*

```bash
cd /d/TG117/Work/s29-lifecycle
bash -n scripts/s29.sh && echo "helper syntax ok"
python -X utf8 -c "import ast; ast.parse(open('scripts/s29_check.py', encoding='utf-8').read()); print('check syntax ok')"
```

**Expected:** `helper syntax ok` and `check syntax ok`.

<details>
<summary><b>What each helper command does</b></summary>

| Command | What it does |
|---|---|
| `validate <tag>` | Starts the check on Test for the tag's commit, and returns |
| `wait <tag>` | Waits for that check, prints the numbers and the status |
| `status` | Prints the status of every `v` tag |
| `release <tag>` | Starts the release workflow and waits |
| `live` | Shows which tag is on the released job |
| `run` or `run YES` | Starts the released job; `YES` switches on the teaching failure |
| `result` | Waits for that run and prints the tasks that did not succeed |

</details>

### Step 5 — Create the three workflows

**Who:** you.  
**Starting state:** you have no `.github` folder.  
**Why:** the same steps then run the same way every time.

| Workflow | Starts when | What it does |
|---|---|---|
| `S29 CI` | A pull request to `main` | Runs the 14 tests |
| `S29 Validate` | You give it a commit ID | Deploys to Test, runs the job, checks numbers, sets the status |
| `S29 Release` | You give it a tag | Refuses a commit without `success`, then deploys to `s29_prod` |

1. In Git Bash, create the CI workflow:

```bash
cd /d/TG117/Work/s29-lifecycle
mkdir -p .github/workflows
if [ -e .github/workflows/s29-ci.yml ]; then
  echo "s29-ci.yml exists: inspect it, do not overwrite"
else
  cat > .github/workflows/s29-ci.yml <<'YML'
name: S29 CI

on:
  pull_request:
    branches: [main]

permissions:
  contents: read

jobs:
  tests:
    name: Tests
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v6
        with:
          persist-credentials: false
      - uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Run application tests
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v
YML
fi
```

2. Create the validation workflow:  
   *This one signs in to Databricks and may set a commit status.*

```bash
cd /d/TG117/Work/s29-lifecycle
if [ -e .github/workflows/s29-validate.yml ]; then
  echo "s29-validate.yml exists: inspect it, do not overwrite"
else
  cat > .github/workflows/s29-validate.yml <<'YML'
name: S29 Validate

on:
  workflow_dispatch:
    inputs:
      commit_id:
        description: 'Full 40-character commit ID to check on Test'
        type: string
        required: true

permissions:
  contents: read

jobs:
  validate:
    name: Validate on Test
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    timeout-minutes: 45
    # Only one check may use Test at a time.
    concurrency:
      group: s29-test
      cancel-in-progress: false
    permissions:
      contents: read
      statuses: write
    env:
      DATABRICKS_AUTH_TYPE: pat
      DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
      EXPECTED_USER: ${{ vars.S29_EXPECTED_USER }}
      COMMIT_ID: ${{ inputs.commit_id }}
      GH_TOKEN: ${{ github.token }}
    steps:
      - name: Check the commit ID format
        run: |
          [[ "$COMMIT_ID" =~ ^[0-9a-f]{40}$ ]] || { echo "Enter the full 40-character commit ID."; exit 1; }
      - name: Checkout the commit
        id: checkout
        uses: actions/checkout@v6
        with:
          ref: ${{ inputs.commit_id }}
          fetch-depth: 0
          persist-credentials: false
      - name: Check the commit is on main
        run: |
          git merge-base --is-ancestor "$COMMIT_ID" origin/main || { echo "This commit is not on main."; exit 1; }
      - uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Run application tests
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Deploy to Test and run the job
        working-directory: code
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: |
          set -euo pipefail
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          databricks bundle deploy -t s29_test --var="release_sha=$COMMIT_ID"
          databricks bundle run -t s29_test ecomsphere_pipeline --var="release_sha=$COMMIT_ID"
      - name: Check the numbers
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: python3 scripts/s29_check.py
      - name: Mark the commit passed
        if: success()
        run: |
          gh api "repos/$GITHUB_REPOSITORY/statuses/$COMMIT_ID" -f state=success -f context=release-validation -f description='Numbers matched on Test'
      - name: Mark the commit failed
        if: (failure() || cancelled()) && steps.checkout.conclusion == 'success'
        run: |
          gh api "repos/$GITHUB_REPOSITORY/statuses/$COMMIT_ID" -f state=failure -f context=release-validation -f description='Validation failed on Test'
YML
fi
```

3. Create the release workflow:  
   *The gate is the step that reads the commit status.*

```bash
cd /d/TG117/Work/s29-lifecycle
if [ -e .github/workflows/s29-release.yml ]; then
  echo "s29-release.yml exists: inspect it, do not overwrite"
else
  cat > .github/workflows/s29-release.yml <<'YML'
name: S29 Release

on:
  workflow_dispatch:
    inputs:
      tag:
        description: 'Release tag, such as v1'
        type: string
        required: true

permissions:
  contents: read
  statuses: read

jobs:
  release:
    name: Release
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    timeout-minutes: 30
    concurrency:
      group: s29-prod
      cancel-in-progress: false
    env:
      DATABRICKS_AUTH_TYPE: pat
      DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
      EXPECTED_USER: ${{ vars.S29_EXPECTED_USER }}
      TAG: ${{ inputs.tag }}
      GH_TOKEN: ${{ github.token }}
    steps:
      - name: Check the tag format
        run: |
          [[ "$TAG" =~ ^v[0-9]+$ ]] || { echo "Enter a tag such as v1."; exit 1; }
      - name: Checkout the tag
        uses: actions/checkout@v6
        with:
          ref: refs/tags/${{ inputs.tag }}
          fetch-depth: 0
          persist-credentials: false
      - name: Check the commit is on main and passed on Test
        run: |
          set -euo pipefail
          SHA="$(git rev-parse HEAD)"
          git merge-base --is-ancestor "$SHA" origin/main || { echo "This tag is not on main."; exit 1; }
          STATE="$(gh api "repos/$GITHUB_REPOSITORY/commits/$SHA/statuses" --jq '[.[] | select(.context=="release-validation")][0].state // "none"')"
          if [ "$STATE" != 'success' ]; then
            echo "REFUSED: release-validation of $TAG is $STATE."
            exit 1
          fi
          echo "ACCEPTED: $TAG passed on Test."
          echo "SHA=$SHA" >> "$GITHUB_ENV"
      - uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Run application tests
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Deploy the release
        working-directory: code
        env:
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
        run: |
          set -euo pipefail
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          databricks bundle deploy -t s29_prod --var="release_sha=$SHA"
YML
fi
```

**Expected:** three files in `.github/workflows`.

<details>
<summary><b>Why Test and Release are two workflows</b></summary>

The check can take ten minutes and may fail. The release is short and only reads the result. The result is stored on the commit, so a release next week can still read it.

</details>

### Step 6 — Create your private repository

**Who:** you.  
**Starting state:** the folder holds `code`, `scripts`, `.github`, and `.gitignore`, with no commit.  
**Why:** workflows, commit statuses, and the secret live in a repository you own.

1. In Git Bash, commit everything:  
   *If Git asks for your name and email, set them and run the block again.*

```bash
cd /d/TG117/Work/s29-lifecycle
git add .gitignore .github scripts code
git commit -m "Start Session 29 from the Session 28 code"
git log -1 --oneline
```

**Expected:** a line ending `Start Session 29 from the Session 28 code`.

2. Check that your GitHub sign-in may push workflow files:

```bash
gh auth status
```

**Expected:** the token scopes include `workflow`. If not, run `gh auth refresh -s workflow`.

3. Create the private repository and push:

```bash
cd /d/TG117/Work/s29-lifecycle
gh repo create tg117-s29-lifecycle --private --source=. --remote=origin --push
gh repo view --json nameWithOwner,visibility --jq '.nameWithOwner + " " + .visibility'
```

**Expected:** `<your-user>/tg117-s29-lifecycle PRIVATE`. If the name already exists, use `tg117-s29-lifecycle-2`.

### Step 7 — Add the variables and the token

**Who:** you.  
**Starting state:** the repository has no variables or secrets.  
**Why:** a GitHub runner has no Databricks login, so GitHub has to give it one.

1. In Git Bash, check your laptop sign-in:

```bash
databricks --version
databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])'
```

**Expected:** version 0.298.0 or newer, and your user name. If the sign-in has expired, run `databricks auth login -p FREE`.

2. Store your Databricks user name:  
   *The workflows check the token belongs to this user.*

```bash
cd /d/TG117/Work/s29-lifecycle
EXPECTED_USER="$(databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])' | tr -d '\r')"
gh variable set S29_EXPECTED_USER --body "$EXPECTED_USER"
```

3. Copy your workspace address from the browser, up to `.com`, replace the placeholder, and run:

```bash
cd /d/TG117/Work/s29-lifecycle
gh variable set DATABRICKS_HOST --body "<your-workspace-address>"
gh variable list
```

**Expected:** `DATABRICKS_HOST` and `S29_EXPECTED_USER`.

   <details>
   <summary><b>Add the variables in the GitHub UI instead</b></summary>

   Use this in place of items 2 and 3. Item 1 shows your user name.

   1. In your repository on GitHub, select **Settings**.
   2. Select **Secrets and variables**, then **Actions**.
   3. Open the **Variables** tab and select **New repository variable**.
   4. Add `S29_EXPECTED_USER` with your Databricks user name.
   5. Add `DATABRICKS_HOST` with your workspace address up to `.com`.

   </details>

> [!CAUTION]
> A token is a password. Never print it, paste it into a file or chat, or put it in **Variables**.

4. Create a two-day token and send it straight to a GitHub secret:  
   *The token never appears on your screen or in a file.*

```bash
cd /d/TG117/Work/s29-lifecycle
(set -o pipefail
databricks tokens create --comment session29-lifecycle-lab --lifetime-seconds 172800 -p FREE -o json \
  | python -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["token_value"])' \
  | gh secret set DATABRICKS_TOKEN) && echo "secret stored"
```

**Expected:** `secret stored`. If your workspace refuses to create a token, stop and ask the trainer.

### Step 8 — Check v1 on Test and release it

**Who:** you.  
**Starting state:** `main` is pushed. Nothing is deployed.  
**Why:** a rollback needs a release that passed and worked.

1. In Git Bash, tag the commit as `v1`:

```bash
cd /d/TG117/Work/s29-lifecycle
git tag -a v1 -m "EcomSphere v1"
git push origin v1
```

2. Start the check on Test:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh validate v1
```

**Expected:** a run page link and `Started the check of v1`.

3. Wait for it. It takes about 10 minutes:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh wait v1
```

**Expected:** four `CHECK` lines ending `OK`, `RESULT: PASS`, and `v1 release-validation = success`.

   <details>
   <summary><b>Start the check in the GitHub UI instead</b></summary>

   Use this in place of items 2 and 3.

   1. In Git Bash, run `git -C /d/TG117/Work/s29-lifecycle rev-parse "v1^{commit}"` and copy the 40 characters.
   2. In your repository on GitHub, open the **Actions** tab, then **S29 Validate**.
   3. Select **Run workflow**, keep branch `main`, paste the commit ID, and select **Run workflow**.
   4. Open the run and wait for the green check. The step **Check the numbers** shows `RESULT: PASS`.

   </details>

4. Release `v1`:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh release v1
```

**Expected:** green checks for **Release**.

   <details>
   <summary><b>Release v1 in the GitHub UI instead</b></summary>

   1. In your repository on GitHub, open the **Actions** tab, then **S29 Release**.
   2. Select **Run workflow**, keep branch `main`, enter `v1`, and select **Run workflow**.
   3. Open the run and wait for the green check.

   </details>

### Step 9 — Run v1 and read the table

**Who:** you.  
**Starting state:** `v1` is deployed to `s29_prod` and has never run.  
**Why:** this is the state you return to if something goes wrong.

1. In Git Bash, start the released job and wait for it:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh run
bash scripts/s29.sh result
```

**Expected:** `Job run result: SUCCESS`, and tasks that are `EXCLUDED`, which did not need to run.

   <details>
   <summary><b>Run the job in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s29-prod …] ecomsphere-session17-pipeline`.
   2. Select **Run now**.
   3. Open the **Runs** tab and wait until the run shows **Succeeded**.

   </details>

2. In the **SQL Editor**, run this query:

```sql
SELECT * FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

**Expected:** one row with `total_orders` 2, `total_revenue` 220.00, `avg_order_value` 110.00, and no column `avg_items_per_order`.

### Step 10 — Start a failing run to study in class

**Who:** you.  
**Starting state:** `v1` is live and its run succeeded.  
**Why:** a failed run can take 20 minutes. Starting it now means class can read it without waiting.

1. In Git Bash, start the released job with the teaching failure on:  
   *`demo_fail=YES` makes the `reconciliation` task fail on purpose.*

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh run YES
```

**Expected:** a run page link. Do not wait. The run fails on its own, and you get an email.

   <details>
   <summary><b>Start the failing run in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s29-prod …] ecomsphere-session17-pipeline`.
   2. Select the arrow next to **Run now**, then **Run now with different settings**.
   3. Set the job parameter `demo_fail` to `YES` and start the run.

   </details>

> [!NOTE]
> Run `bash scripts/s29.sh result` at the start of class. If the run is still going, carry on and read it in Step 15.

Class starts here.

---

## Part A — Catch up

### Step 11 — Walk through what is already built

**Who:** you. Watch and follow. You change nothing.  
**Starting state:** `v1` is live. Steps 1–10 are done.  
**Why:** you need to know the pieces before a change travels through them.

| Built in | Piece | What it does |
|---|---|---|
| Steps 1 and 3 | `code/` and `databricks.yml` | The application, and the places it can be deployed |
| Step 2 | Catalogs `cl_ex_29_test` and `cl_ex_29` | Separate data for Test and the release |
| Step 4 | `s29_check.py` and `s29.sh` | The expected numbers, and short commands |
| Step 5 | Three workflows | Test on a pull request, check on Test, release |
| Steps 6 and 7 | Repository, variables, token | Where the workflows run and how they sign in |
| Steps 8 and 9 | Tag `v1` | Checked, released, and run |
| Step 10 | A failing run | Something to investigate |

1. In VS Code or File Explorer, open `code/databricks.yml` and find the targets `s29_test` and `s29_prod`.
2. Open `scripts/s29_check.py` and find `EXPECTED`.

**Expected:** four names with their numbers. A commit must produce these on Test.

3. Open `.github/workflows/s29-release.yml` and find the step `Check the commit is on main and passed on Test`.
4. In Git Bash, show the status of `v1` and the live release:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh status
bash scripts/s29.sh live
```

**Expected:** `v1 ... release-validation = success` and `Live release: v1`.

5. In your repository on GitHub, open **Actions** and show the runs of **S29 Validate** and **S29 Release**.
6. In Databricks, select **Jobs & Pipelines**, then open `[s29-prod …] ecomsphere-session17-pipeline` and show the tag `release_sha`.
7. In the **SQL Editor**, run this query:

```sql
SELECT * FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

**Expected:** 2 orders, revenue 220.00, average 110.00, and no column `avg_items_per_order`.

---

## Part B — Test two changes

### Step 12 — Send the good change as a pull request

**Who:** you.  
**Starting state:** `v1` is live. You are on `main` with nothing uncommitted.  
**Why:** a change and its expected number are reviewed together.

1. In Git Bash, create a branch:

```bash
cd /d/TG117/Work/s29-lifecycle
git switch -c add-items-per-order
git branch --show-current
```

**Expected:** `add-items-per-order`.

2. Add the column to `gold.py` and its expected value to the check script:  
   *Two items over two orders is 1.00.*

```bash
cd /d/TG117/Work/s29-lifecycle
python -X utf8 - <<'PY'
from pathlib import Path
def add(path, after, new):
    p = Path(path)
    text = p.read_bytes().decode('utf-8')
    if 'avg_items_per_order' in text:
        raise SystemExit(f'{path} already changed: no change')
    assert text.count(after) == 1, f'unexpected {path}: stop and ask the trainer'
    p.write_bytes(text.replace(after, after + new).encode('utf-8'))
    print(f'{path} updated')
add('code/notebooks/ecomsphere/gold.py', 'AS DECIMAL(18,2)) avg_order_value,',
    'CAST(try_divide(count(*),count(DISTINCT order_id)) AS DECIMAL(18,2)) avg_items_per_order,')
add('scripts/s29_check.py', "    'avg_order_value': '110.00',",
    "\n    'avg_items_per_order': '1.00',")
PY
git diff --stat
```

**Expected:** both files updated, and `2 files changed`.

3. Run the tests:

```bash
cd /d/TG117/Work/s29-lifecycle/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
```

**Expected:** `Ran 14 tests` and `OK`.

4. Commit, push, and open the pull request:

```bash
cd /d/TG117/Work/s29-lifecycle
git branch --show-current
git add code/notebooks/ecomsphere/gold.py scripts/s29_check.py
git commit -m "Add average items per order"
git push -u origin add-items-per-order
gh pr create --fill
```

**Expected:** branch `add-items-per-order`, then a pull request link.

5. Wait for CI:  
   *GitHub needs a few seconds to list the check.*

```bash
cd /d/TG117/Work/s29-lifecycle
sleep 10
gh pr checks --watch
```

**Expected:** **Tests** `pass`. If you read `no checks reported`, wait ten seconds and run it again.

### Step 13 — Merge it and start the check on Test

**Who:** you.  
**Starting state:** the pull request is green.  
**Why:** a green pull request proves the tests, not the numbers.

1. In Git Bash, merge the pull request and tag the merge commit `v2`:  
   *A tag here names a candidate. It is not released yet.*

```bash
cd /d/TG117/Work/s29-lifecycle
gh pr merge --merge --delete-branch
git switch main
git pull --ff-only
git tag -a v2 -m "Add average items per order"
git push origin v2
```

**Expected:** a merged pull request and a pushed tag `v2`.

2. Start the check on Test:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh validate v2
```

**Expected:** a run page link and `Started the check of v2`. Do not wait. Go to Step 14.

   <details>
   <summary><b>Start the check in the GitHub UI instead</b></summary>

   1. In Git Bash, run `git -C /d/TG117/Work/s29-lifecycle rev-parse "v2^{commit}"` and copy the 40 characters.
   2. In your repository on GitHub, open **Actions**, then **S29 Validate**.
   3. Select **Run workflow**, keep branch `main`, paste the commit ID, and select **Run workflow**.

   </details>

### Step 14 — Send a bad change while Test is busy

**Who:** you.  
**Starting state:** `v2` is being checked on Test. You are on `main`.  
**Why:** you need to see a change that CI accepts and Test rejects.

A colleague "simplifies" the new column to count per day instead of per order.

1. In Git Bash, make the bad change on a new branch:

```bash
cd /d/TG117/Work/s29-lifecycle
git switch -c simplify-items
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('code/notebooks/ecomsphere/gold.py')
text = p.read_bytes().decode('utf-8')
old = 'try_divide(count(*),count(DISTINCT order_id))'
new = 'try_divide(count(*),count(DISTINCT cast(order_date AS DATE)))'
if new in text:
    raise SystemExit('already changed: no change')
assert text.count(old) == 1, 'unexpected gold.py: stop and ask the trainer'
p.write_bytes(text.replace(old, new).encode('utf-8'))
print('gold.py updated')
PY
git diff --stat
```

**Expected:** `gold.py updated` and `1 file changed`.

2. Commit, push, open the pull request, and wait for CI:

```bash
cd /d/TG117/Work/s29-lifecycle
git branch --show-current
git add code/notebooks/ecomsphere/gold.py
git commit -m "Simplify items per order"
git push -u origin simplify-items
gh pr create --fill
sleep 10
gh pr checks --watch
```

**Expected:** branch `simplify-items`, and **Tests** `pass`. No unit test reads this column.

3. Merge it, tag it `v3`, and start its check:  
   *The check waits until the `v2` check leaves Test.*

```bash
cd /d/TG117/Work/s29-lifecycle
gh pr merge --merge --delete-branch
git switch main
git pull --ff-only
git tag -a v3 -m "Simplify items per order"
git push origin v3
bash scripts/s29.sh validate v3
```

**Expected:** a run page link and `Started the check of v3`.

> [!WARNING]
> Do not start a third check now. GitHub would cancel the one that is waiting.

---

## Part C — While Test works

### Step 15 — Read the failed run

**Who:** you.  
**Starting state:** the run from Step 10 has finished. Two checks are running or waiting on Test.  
**Why:** while Test works, learn to find which task failed and whether anything was committed.

1. In Git Bash, read the result:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh result
```

**Expected:** `Job run result: FAILED`, `reconciliation: FAILED` with `SESSION20_DEMO_FAILURE`, and `finalize` not run. `reconciliation` can show twice: it has one retry.

   <details>
   <summary><b>Read the run in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open the `s29-prod` pipeline job.
   2. Open the **Runs** tab and select the failed run.
   3. Select the red task `reconciliation` and read its error.

   </details>

2. In the **SQL Editor**, run this query, which reads one row for each run:

```sql
SELECT pipeline_run_id, status, trusted_lines, revenue, error_message
FROM cl_ex_29.ecomsphere17_s29_governance.pipeline_run_audit
ORDER BY start_time;
```

**Expected:** an earlier `SUCCESS` row with 2 lines and 220.00, then a `FAILED` row with no totals.

3. Open the mail of your Databricks sign-in address.

**Expected:** a failure email for the job. If none arrives, the run page and the audit table still tell you everything.

The cause was the teaching switch, not the code. So the fix is to run again, not to change the release. The `v2` run in Step 17 is that next run.

### Step 16 — Place what you built

**Who:** you.  
**Starting state:** the checks of `v2` and `v3` are running, waiting, or finished. `v1` is still live.  
**Why:** you should be able to say what each control protects, and what is missing.

1. Read this table while Test works.

   | Stage | Today | What a team adds |
   |---|---|---|
   | Change | Branch and pull request | A required reviewer and branch protection |
   | Test code | 14 unit tests in `S29 CI` | Tests for each business rule |
   | Test data | Fixed numbers on `s29_test` | A separate Test workspace and more checks |
   | Release | A tag with status `success` | A person's approval before Production |
   | Identity | Your two-day token | A service principal for CI and for the job |
   | Access | You own everything | Grants: readers get Gold only |
   | Watch | Run page, audit table, failure email | A freshness alert |
   | Recover | Run again, or release the last good tag | A written rollback plan for data |

2. In Databricks, select **Jobs & Pipelines**, then open `[s29-prod …] ecomsphere-session17-pipeline`.
3. Find **Run as** in the job details.

**Expected:** your own name. In `databricks.yml`, the target `s27_secure` shows the other choice: `run_as` with a service principal that holds only the grants it needs.

<details>
<summary><b>Why the service principal is not used today</b></summary>

It needs its own creation, role, and grants. That was the subject of Session 27. Today's path is the same with either identity.

</details>

---

## Part D — Release

### Step 17 — Release v2 and run it

**Who:** you.  
**Starting state:** the `v2` check has finished or is about to. `v1` is live.  
**Why:** only a commit that passed on Test may reach `s29_prod`.

1. In Git Bash, read the result of `v2`:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh wait v2
```

**Expected:** five `CHECK` lines ending `OK`, including `avg_items_per_order ... found 1.00`, then `v2 release-validation = success`.

2. Release `v2` and ask what is live:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh release v2
bash scripts/s29.sh live
```

**Expected:** green checks, then `Live release: v2`.

   <details>
   <summary><b>Release v2 in the GitHub UI instead</b></summary>

   1. In your repository on GitHub, open **Actions**, then **S29 Release**.
   2. Select **Run workflow**, keep branch `main`, enter `v2`, and select **Run workflow**.
   3. Open the run. The step **Check the commit is on main and passed on Test** prints `ACCEPTED`.

   </details>

3. Start the released job:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh run
```

**Expected:** a run page link. Do not wait. Go to Step 18.

   <details>
   <summary><b>Run the job in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open `[s29-prod …] ecomsphere-session17-pipeline`.
   2. Select **Run now**.

   </details>

> [!WARNING]
> Do not release anything until this run has finished. A release replaces the code that the run is using.

### Step 18 — Try to release the bad change

**Who:** you.  
**Starting state:** `v2` is live and its run is going. The `v3` check is running or finished.  
**Why:** a gate is only useful if it refuses.

1. In Git Bash, read the result of `v3`:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh wait v3
```

**Expected:** `avg_items_per_order expected 1.00, found 2.00 WRONG`, `RESULT: FAIL`, and `v3 release-validation = failure`.

2. Ask for a release of `v3` anyway:  
   *The gate stops it before any deploy, so the running job is safe.*

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh release v3
```

**Expected:** a red run. The step **Check the commit is on main and passed on Test** fails. This is the gate working.

3. Read why, and check that nothing changed:

```bash
cd /d/TG117/Work/s29-lifecycle
gh run view "$(cat .git/s29_release)" --log-failed | grep -o 'REFUSED: release-validation of v[0-9]* is [a-z]*\.'
bash scripts/s29.sh live
bash scripts/s29.sh status
```

**Expected:** `REFUSED: release-validation of v3 is failure.`, `Live release: v2`, and `success`, `success`, `failure` for `v1`, `v2`, `v3`.

---

## Part E — Fix main and roll back

### Step 19 — Undo the bad commit

**Who:** you.  
**Starting state:** `main` holds the bad change from `v3`.  
**Why:** the next release is made from `main`, so the fault must leave it.

1. In Git Bash, revert the merge that `v3` names and push:  
   *`-m 1` keeps the side of `main` before the merge.*

```bash
cd /d/TG117/Work/s29-lifecycle
git branch --show-current
git revert --no-edit -m 1 v3
git push origin main
git diff --stat v2 HEAD -- code
```

**Expected:** branch `main`, a `Revert` commit, and no output from `git diff`. The code on `main` equals `v2` again.

This pushes straight to `main` to save time. A team sends the revert through a pull request and checks it on Test before the next release.

### Step 20 — Roll back to v1

**Who:** you.  
**Starting state:** `v2` is live and its run from Step 17 has finished. A report that reads this table cannot accept the new column yet.  
**Why:** releasing the last good tag is the fastest safe way back.

1. In Git Bash, wait for the `v2` run:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh result
```

**Expected:** `Job run result: SUCCESS`.

2. In the **SQL Editor**, run this query:

```sql
SELECT * FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

**Expected:** one row, now with `avg_items_per_order` 1.00. The change is in the released data.

3. In Git Bash, release `v1` again:  
   *A rollback is an ordinary release, and passes the same gate.*

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh release v1
bash scripts/s29.sh live
```

**Expected:** green checks, then `Live release: v1`.

   <details>
   <summary><b>Release v1 in the GitHub UI instead</b></summary>

   1. In your repository on GitHub, open **Actions**, then **S29 Release**.
   2. Select **Run workflow**, keep branch `main`, enter `v1`, and select **Run workflow**.
   3. Open the run and wait for the green check.

   </details>

4. In the **SQL Editor**, run this query before you run the job:

```sql
SELECT * FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

**Expected:** `avg_items_per_order` is still there. The deploy changed the job, not the table.

5. Start the job:

```bash
cd /d/TG117/Work/s29-lifecycle
bash scripts/s29.sh run
```

**Expected:** a run page link. The run can take 5 to 20 minutes. If class ends first, do item 6 afterwards.

   <details>
   <summary><b>Run the job in the Databricks UI instead</b></summary>

   1. In Databricks, select **Jobs & Pipelines**, then open the `s29-prod` pipeline job.
   2. Select **Run now**.

   </details>

6. When the run has succeeded (`bash scripts/s29.sh result` waits for it), run this query in the **SQL Editor**:

```sql
SELECT * FROM cl_ex_29.ecomsphere17_s29_gold.mart_daily_sales;
```

**Expected:** no column `avg_items_per_order`, and `avg_order_value` 110.00. This table is rebuilt on each run, so the old code rebuilds the old shape.

#### Where you ended

| Question | Answer |
|---|---|
| What was tested? | `v1` and `v2` passed on Test. `v3` failed |
| What is live? | `v1` |
| What did the runs do? | The audit table shows each run, including the failed one |
| How did you recover? | The next run for the failed run, a rollback for the column |

---

## After class

### Step 21 — Clean up

**Who:** you.  
**Starting state:** jobs for two targets, two catalogs, one token, and one secret.  
**Why:** a lab credential and unused jobs should not stay behind.

1. In Git Bash, remove the jobs and deployed files. Read each list, then type `y`:

```bash
cd /d/TG117/Work/s29-lifecycle/code
databricks bundle destroy -t s29_prod -p FREE
databricks bundle destroy -t s29_test -p FREE
```

**Expected:** `Destroy complete!` twice.

> [!CAUTION]
> The next statements delete two whole catalogs. Check both names before you run them.

2. In the **SQL Editor**, run these statements:

```sql
DROP CATALOG IF EXISTS cl_ex_29 CASCADE;
DROP CATALOG IF EXISTS cl_ex_29_test CASCADE;
```

3. In Git Bash, delete the secret:

```bash
cd /d/TG117/Work/s29-lifecycle
gh secret delete DATABRICKS_TOKEN
gh secret list
```

**Expected:** no `DATABRICKS_TOKEN` in the list.

4. Revoke the token, so it stops working:  
   *The block revokes only tokens with today's comment.*

```bash
for ID in $(databricks tokens list -p FREE -o json | python -c 'import json,sys; print(*[t["token_id"] for t in json.load(sys.stdin) if t.get("comment")=="session29-lifecycle-lab"])' | tr -d '\r'); do
  databricks tokens delete "$ID" -p FREE && echo "token revoked"
done
```

**Expected:** `token revoked`.

### Start again

1. Run items 1 and 2 of Step 21.
2. If you created the secret and token, run items 3 and 4 of Step 21.
3. Use a new folder, `/d/TG117/Work/s29-lifecycle-2`, and a new repository, `tg117-s29-lifecycle-2`, from Step 1.

## Troubleshooting

| Symptom | What to check |
|---|---|
| `git push` is refused for a workflow file | Run `gh auth refresh -s workflow`, then push again. |
| `Unexpected Databricks identity`, 401, or 403 | Check the workspace address and the token. An expired token needs a new one: run item 4 of Step 7 again. |
| A check shows **cancelled** | Three checks were started. Start the cancelled one again when Test is free. |
| `REFUSED: ... is none` or `pending` | The commit was not checked yet. Run `validate`, then `wait`. |
| `No check lines` | The run failed before the check. Open the run page and read the first red step. |
| `No SQL warehouse found` | Open **SQL Warehouses** in Databricks and start one. |
| `Failed to acquire deployment lock` | Wait for other runs to finish. If it repeats, read the whole error and ask the trainer. Never use `--force-lock`. |
| `Expected one [s29-prod ...] pipeline job, found 0` | No release has deployed yet. Read the failed release run. |
| The job run fails at `setup` | Check that the catalog exists. |

## Check your understanding

1. CI was green for `v3`. Why was it refused?
2. You released `v1` again. Why did the table not change at once?
3. When do you run again, and when do you roll back?

<details>
<summary><b>Answers</b></summary>

1. CI runs unit tests. The gate reads the result of the run on Test, where the number was wrong.
2. A release changes the job. Only a run changes the table.
3. Run again when the code is right and the run failed. Roll back when the released code is the problem.

</details>

## FAQ

<details>
<summary><b>Can a rollback undo any data change?</b></summary>

No. This table is rebuilt on every run. A table that is appended to or merged into keeps what was written. Plan its repair with the data owner.

</details>

<details>
<summary><b>Why tag a commit before it passes?</b></summary>

The tag only names the candidate. The commit status says whether it may be released.

</details>

<details>
<summary><b>Can someone fake the status?</b></summary>

Anyone who can push to the repository can set a status. A team limits that access and makes the check required.

</details>

## References

- [Databricks bundle CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Run a job with different settings](https://docs.databricks.com/aws/en/jobs/run-now)
- [GitHub: commit statuses](https://docs.github.com/en/rest/commits/statuses)
- [GitHub: manually running a workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [GitHub: deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
