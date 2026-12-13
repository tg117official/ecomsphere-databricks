# Session 23 — EcomSphere: Continuous Deployment using GitHub Actions

**Goal:** After reviewed code reaches `main`, GitHub automatically tests it, validates the Databricks bundle and deploys that exact version. If the checks fail, deployment must not start.

## 1. What we will learn

| Concept | Simple meaning | Where to demonstrate |
|---|---|---|
| Continuous Integration (CI) | Automatically check code changes. | `.github/workflows/ci.yml` → `verify` |
| Continuous Delivery | Keep a tested change ready for release; deployment may require approval. | PR checks and release controls |
| Continuous Deployment (CD) | Automatically deploy eligible changes after checks pass. | `.github/workflows/cd.yml` |
| Runner | The machine executing the workflow. | `runs-on: ubuntu-latest` |
| Workflow trigger | The event that starts the workflow. | `on: push`, `workflow_dispatch` |
| Secret | A sensitive credential, such as a token. | GitHub → Settings → Secrets and variables → Actions |
| Variable | Ordinary configuration, such as the target catalog. | Same page → Variables |
| Deployment gate | A check that must pass before deployment. | `needs: verify` and `if` |
| Deployment concurrency | Prevent two CD workflows from deploying to the same target at once. | `concurrency` |

### One-hour lesson flow

| Time | Activity | Evidence |
|---:|---|---|
| 5 min | CI vs CD, runner and deployment identity | Explain the before/after flow |
| 10 min | Connect GitHub to the learning workspace | Correct host, credential and target inputs |
| 15 min | Add target and workflow, validate locally | Two changed files; 14 tests pass |
| 15 min | PR, merge and automatic deployment | Successful CD run and actual deployed release SHA |
| 10 min | Demonstrate blocked deployment and retry | Verification failure; deployment skipped |
| 5 min | Disable demo automation, archive and recap | Paused schedule, clean Git state |
| **60 min** | | |

Complete the baseline and authentication readiness checks before the timed class. Runner availability, approval and workspace API response times vary. Use waiting time to discuss the FAQ. No Spark job execution is needed today.

---

## 2. Understand the problem before writing YAML

### Before — CI is automated; deployment is manual

```mermaid
flowchart LR
 A[Developer] --> B[Pull request]
 B --> C[CI tests]
 C --> D[Review and merge]
 D --> E[Manual CLI deploy]
 E --> F[Databricks]
```

### After — approved changes are deployed automatically

```mermaid
flowchart LR
 A[Merge to main] --> B[GitHub runner: tests]
 B --> C{Passed?}
 C -- No --> D[Deployment skipped]
 C -- Yes --> E[Authenticate and validate]
 E --> F[Deploy cd_lab]
 F --> G[Inspect deployed configuration]
```

A GitHub workflow is not a Databricks job. GitHub Actions executes deployment commands. Databricks executes the data-processing tasks when its job is triggered.

| Action | Result |
|---|---|
| Git push | Changes are stored in GitHub. |
| CI succeeds | Syntax and automated tests passed for that revision. |
| Bundle validate | Bundle configuration is checked; no job is executed. |
| Bundle deploy | Code and resource definitions are uploaded/updated. |
| Bundle run / Run now | A Databricks job executes its tasks. |

Today we stop at deployment. The EcomSphere schedule stays **PAUSED**. We do not change the fixture batch parameter, CDC watermarks, Auto Loader checkpoints, transformations or DQ rules.

---

## 3. Start here — verify the baseline

### Step 1A — Workspace and tools

- Use an eligible, isolated learning workspace. Free Edition is limited to non-commercial use; for commercial training/business use, use an appropriately licensed trial or paid workspace. Account-level federation administration is not available in Free Edition.
- Git Bash, Python, GitHub CLI (`gh`), Databricks CLI, and the existing `FREE` profile pointing to the correct learning workspace. If using a trial instead, configure the chosen local profile for that workspace and consistently substitute its name for `FREE`.
- Use **your own private EcomSphere repository (or private copy)** with permission to manage Actions settings and merge PRs. Do not put individual learners' credentials into a shared instructor repository. Only trusted maintainers should have workflow-edit access.
- Verify GitHub Actions is enabled and has runner quota. A workspace credential must be authorized to deploy jobs and workspace files. Do not use real business data or production credentials.

### Step 1B — Confirm completed Session 22

| Item | Expected starting state |
|---|---|
| Local repository | `/d/TG117/Projects/ecomsphere-databricks` |
| Baseline | Completed Session 22, on clean `main` |
| Tests | 14 passing |
| Session 21 tasks | `select_datasets`, `validate_datasets`, `has_rejects`, `quarantine_report` |
| Session 22 schedule | `0 0/30 * * * ?`, `Asia/Kolkata`, `PAUSED` |
| Baseline ZIP | `Session_22_EcomSphere_Baseline.zip` |
| Today's branch | `session23-continuous-deployment` |

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
git fetch origin --prune
git branch -avv
git stash list
gh pr list --state open
```

If there are local modifications, do not switch branches or discard them blindly. The preceding sessions must be committed and merged first. See **Appendix A** if the code is missing. A document upload is not an application update.

From a clean working tree:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
grep -nE 'task_key: (select_datasets|validate_datasets|has_rejects|quarantine_report)$' resources/jobs.yml
grep -A 3 '^      schedule:' resources/jobs.yml
```

**Expected:** 14 tests, `OK`, all four named task definitions (some names also appear in dependencies), and:

```yaml
      schedule:
        quartz_cron_expression: "0 0/30 * * * ?"
        timezone_id: Asia/Kolkata
        pause_status: PAUSED
```

If only 10 tests pass or the schedule is absent, stop here and recover the prior changes. Never lower the expected test count to continue. The verified actual commit is today's baseline; no fixed post-Session 22 commit is assumed.

### Step 1C — Save the baseline and create today's branch

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git branch "backup/session23-baseline-$(date +%Y%m%d-%H%M%S)" HEAD
if [ ! -f "$ZIP_DIR/Session_22_EcomSphere_Baseline.zip" ]; then
  git archive --format=zip --output="$ZIP_DIR/Session_22_EcomSphere_Baseline.zip" HEAD
fi
git switch -c session23-continuous-deployment
```

If the branch already exists, inspect it first; resume it only if its state matches the steps already completed. Archive only tracked files from verified commits; never archive credentials. Keep the earlier correct ZIP if it already exists.

### Step 1D — Set the local environment variables

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_23
export PREFIX=ecomsphere17_s23
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
export CD_TARGET=cd_lab

echo "$BUNDLE_VARS"
databricks --version
databricks current-user me -p FREE -o json
```

**Expected:** `catalog=cl_ex_23,prefix=ecomsphere17_s23`, and the intended workspace identity. Note its `userName` value; do not share credentials. Confirm the workspace URL in the browser matches the configured profile. If necessary, sign in again using `databricks auth login --profile FREE --host <your-workspace-url>` (replace the placeholder before execution).

The target `cd_lab` will be added in Step 3. It separates this experiment from our existing `dev` deployment; both may use the same workspace. This is not yet the Dev-to-Test promotion architecture.

---

## 4. Connect GitHub to Databricks

### Concept — Why doesn't the local login work on GitHub?

| Local machine | GitHub-hosted runner |
|---|---|
| Has the `FREE` CLI profile. | Starts in a fresh environment. |
| Can open a browser for login. | Must authenticate without a person clicking Sign in. |
| Has the local repository. | Downloads the specific revision using checkout. |

The workflow must receive its own authorized identity and configuration. A GitHub token (used to access GitHub) is not a Databricks token.

### Authentication methods

| Method | What authenticates | Typical use |
|---|---|---|
| OAuth U2M | Human user, interactive login | Local CLI |
| PAT | User or service principal access token | Short-lived lab credential, only if allowed |
| OAuth M2M | Service principal client ID and secret | Unattended automation |
| Workload identity federation / OIDC | GitHub's signed identity exchanged for a short-lived Databricks token | Preferred enterprise CI/CD when configured |

A PAT is a legacy credential, not the recommended long-term architecture. The deployment identity's permissions still apply. A secret store does not make an overprivileged token safe.

### Step 2A — Choose a supported authentication path (readiness gate)

**Databricks:** user menu (top right) → Settings → Developer → Access tokens → Manage.

If the workspace exposes token generation and your policy allows it, choose **Generate new token**. Name it `session23-cd-lab`, select a short lifetime (one day if available) and the API permissions required for bundle deployment under the workspace policy. A dedicated sandbox identity is preferable. If scoped tokens are enforced, ask the administrator for appropriate workspace/jobs and related deployment scopes; do not broaden privileges just to make the demo work.

- Generate and store the token securely. Do not show the token creation screen during screen sharing or record the token. Do not paste it into YAML, a notebook, a command argument, chat or Git.
- Free Edition's published limitations do not guarantee PAT availability. If the UI is missing or the token is rejected, **do not try to bypass the restriction or export a cached U2M token**.
- For a complete live CD lab, use an authorized trial/paid workspace with supported unattended credentials (and an administrator-provisioned service principal for an enterprise setup). The main runnable path below uses a PAT for the **same lab identity** as the local CLI so verification is straightforward. The M2M/OIDC alternatives are explained in Appendix B.
- If no authorized credential is available today, leave `CD_ENABLED=false` and complete the GitHub gate demonstration. This is a real GitHub workflow run, **not** a successful Databricks deployment. Live deployment remains pending.

### Step 2B — Create the dedicated catalog (live deployment path only)

**Databricks:** Catalog → Create catalog (or use a SQL editor with a running authorized SQL warehouse). Create the lesson-owned catalog `cl_ex_23`. If using SQL, run:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_23;
```

If that catalog exists, inspect it first. Do not reset, delete or reuse data belonging to others. Deployment does not populate the catalog. No business table creation or source generation is required today.

**Git Bash:**

```bash
databricks catalogs get cl_ex_23 -p FREE -o json
```

**Expected:** catalog name `cl_ex_23`. If the call fails, resolve the workspace/permission issue before continuing on the live path.

### Step 2C — Configure repository variables and a secret

**GitHub:** your own repository → Settings → Security → Secrets and variables → Actions.

Open the **Variables** tab → New repository variable. Add these variables:

| Name | Value |
|---|---|
| `CD_ENABLED` | `false` initially |
| `DATABRICKS_HOST` | Exact workspace origin, starting with `https://` (no notebook path or query parameters) |
| `CD_EXPECTED_USER` | `userName` from Step 1D, for the PAT identity |
| `CD_CATALOG` | `cl_ex_23` |
| `CD_PREFIX` | `ecomsphere17_s23` |

Open **Secrets** tab → New repository secret.

| Name | Value |
|---|---|
| `DATABRICKS_TOKEN` | Paste the authorized short-lived Databricks PAT privately (live path only). |

The actual token must never be placed in repository variables. The host and catalog are configuration, not passwords; follow your organization's classification policy if they are sensitive.

**Optional listing — Git Bash:**

```bash
gh variable list
gh secret list
```

**Expected:** five variable names, and (for the live path) the `DATABRICKS_TOKEN` secret name. The secret's value is not returned.

**Concept:** `${{ vars.CD_CATALOG }}` reads a GitHub variable. `${{ secrets.DATABRICKS_TOKEN }}` reads a secret. Both are evaluated by GitHub, not by Databricks.

---

## 5. Add an isolated deployment target

### Concept — What is a target?

A target is a named bundle configuration. A different target can use a different workspace path even within the same workspace.

**Open:** `databricks.yml` → `workspace.root_path`, `targets.dev`.

| Existing target | New lab target |
|---|---|
| `dev` | `cd_lab` |
| Existing developer jobs | Separate CD lab jobs |
| Root path ends with `/dev` | Root path ends with `/cd_lab` |
| Manual local deployment | GitHub runner deployment |

Our existing root path includes the current authenticated user, bundle name and target. A different deployment identity can also change this path; do not assume two identities manage the same deployment. We use the same user PAT for the lab and keep the new target separate.

We will add a `release_sha` bundle variable to record the deployed Git commit in the job tags. This gives us visible proof of which revision GitHub deployed.

### Step 3A — Update `databricks.yml` safely

The `dev` target remains unchanged. We add this variable under `variables` and a new target under `targets`:

```yaml
  release_sha:
    description: Git commit deployed by CI/CD
    default: local-check
```

```yaml
  cd_lab:
    mode: development
    presets:
      name_prefix: "[s23-cd ${workspace.current_user.short_name}] "
      tags:
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
```

**Git Bash — run once from the Session 23 branch:**

```bash
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
s = p.read_text(encoding='utf-8')
if '  cd_lab:' in s or '  release_sha:' in s:
    raise SystemExit('CD target or variable exists; inspect rather than repeat')
if s.count('variables:\n') != 1 or s.count('targets:\n') != 1:
    raise SystemExit('Unexpected bundle structure')
if not s.rstrip().endswith('    mode: development'):
    raise SystemExit('Unexpected baseline target; inspect databricks.yml')
s = s.replace('variables:\n', '''variables:
  release_sha:
    description: Git commit deployed by CI/CD
    default: local-check
''', 1)
s = s.rstrip() + '''
  cd_lab:
    mode: development
    presets:
      name_prefix: "[s23-cd ${workspace.current_user.short_name}] "
      tags:
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
'''
p.write_text(s, encoding='utf-8', newline='\n')
print('Added release_sha and isolated cd_lab target')
PY
```

**Expected:** `Added release_sha and isolated cd_lab target`.

```bash
git diff -- databricks.yml
grep -A 3 '^      schedule:' resources/jobs.yml
```

The `dev` target is still the default, the `cd_lab` target adds a distinctive job prefix and release tag, and the pipeline schedule remains paused. Development mode normally disables the deployment lock; we explicitly enable it for this automated target. The new target does not modify data or create a second physical workspace.

---

## 6. Create the Continuous Deployment workflow

### Concept — Workflow structure

A workflow contains jobs. Each job runs on a runner and contains steps.

```mermaid
flowchart LR
 A[push to main or manual dispatch] --> B[verify job]
 B --> C[deploy job: needs verify]
 C --> D[Databricks CLI]
```

The CI workflow from Session 19 remains unchanged and still tests PRs. The CD workflow intentionally repeats the tests on the exact revision it will deploy, rather than relying on the result from an earlier PR or a different commit. This costs another small runner execution on `main`, but makes the dependency easy to see. Later we can refactor these shared checks into a reusable workflow.

### Step 4A — Create `.github/workflows/cd.yml`

**Before:** `.github/workflows/ci.yml` runs compile and unittest checks. There is no deployment workflow.

**Git Bash — create the new file (do not overwrite an existing workflow):**

```bash
if [ -e .github/workflows/cd.yml ]; then
  echo "cd.yml exists; inspect it instead of overwriting"
else
mkdir -p .github/workflows
cat > .github/workflows/cd.yml <<'YAML'
name: EcomSphere CD

on:
  push:
    branches: [main]
  workflow_dispatch:
    inputs:
      demo_block_deploy:
        description: 'Demonstrate a failed release gate (no deployment)'
        type: boolean
        default: false

permissions:
  contents: read

concurrency:
  group: ecomsphere-cd-lab
  cancel-in-progress: false

jobs:
  verify:
    name: Verify release
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - name: Checkout release revision
        uses: actions/checkout@v6
        with:
          persist-credentials: false
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Check Python syntax
        run: python -X utf8 -m compileall -q notebooks tests
      - name: Run application tests
        run: python -X utf8 -m unittest discover -s tests -v
      - name: Demonstrate failed release gate
        if: github.event_name == 'workflow_dispatch' && inputs.demo_block_deploy
        run: |
          echo 'Teaching example: verification gate deliberately blocked'
          exit 1

  deploy:
    name: Deploy to Databricks CD lab
    needs: verify
    if: success() && github.ref == 'refs/heads/main' && vars.CD_ENABLED == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - name: Checkout same release revision
        uses: actions/checkout@v6
        with:
          persist-credentials: false
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
      - name: Authenticate, validate and deploy
        shell: bash
        env:
          DATABRICKS_AUTH_TYPE: pat
          DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
          EXPECTED_USER: ${{ vars.CD_EXPECTED_USER }}
          CATALOG: ${{ vars.CD_CATALOG }}
          PREFIX: ${{ vars.CD_PREFIX }}
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing workspace host}"
          : "${DATABRICKS_TOKEN:?Missing Databricks token}"
          : "${EXPECTED_USER:?Missing expected identity}"
          test "$CATALOG" = 'cl_ex_23'
          test "$PREFIX" = 'ecomsphere17_s23'
          test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
          databricks --version
          databricks current-user me -o json | python -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          databricks catalogs get "$CATALOG" -o json > /dev/null
          BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX,release_sha=$GITHUB_SHA"
          echo "Deploying revision: $GITHUB_SHA"
          databricks bundle validate -t cd_lab --var="$BUNDLE_VARS"
          databricks bundle deploy -t cd_lab --var="$BUNDLE_VARS"
          databricks bundle summary -t cd_lab --var="$BUNDLE_VARS"
YAML
fi
```

**Expected:** new `.github/workflows/cd.yml`. The only credential-consuming step is the deployment step; verification jobs have no Databricks credential in their environment. The runner intentionally does not use `-p FREE` because it authenticates through its own environment variables, not a local profile. Never enable shell tracing (`set -x`) in that step.

The action tag pins the CLI release used for this lesson. Production teams should review and pin trusted actions to full commit SHAs and manage dependency updates. GitHub masks known secrets in logs, but masking is not a guarantee against every form of accidental disclosure.

### Step 4B — Read the key lines before deploying

Open `.github/workflows/cd.yml` and locate these keys:

| Code | Meaning |
|---|---|
| `push: branches: [main]` | A merge or other push to main starts CD. |
| `workflow_dispatch` | A user can start the workflow manually once it is on the default branch. |
| `runs-on: ubuntu-latest` | A fresh GitHub-hosted Linux runner executes each job. |
| `actions/checkout@v6` | Downloads the source revision for this run. Both jobs get the same revision. |
| `permissions: contents: read` | GitHub workflow token can read the repository; no write permission is requested. This does not grant Databricks permissions. |
| `needs: verify` | Deploy waits for verification. |
| `if: success() ...` | Deploy only when checks succeed, the ref is main and CD is enabled. |
| `env` | Passes the authorized workspace identity and configuration to the CLI. |
| `$GITHUB_SHA` | The commit associated with this workflow run. |
| `bundle validate` → `bundle deploy` | Validation must succeed before deployment starts. |
| `concurrency` | Limits overlapping workflows using the same group; not the Databricks job's run limit. |

GitHub concurrency is not a guaranteed FIFO queue. With the default pending behavior, a newer pending run can replace an older pending run; `cancel-in-progress: false` avoids cancelling the currently executing workflow. Do not simultaneously deploy `cd_lab` from your local machine. GitHub concurrency does not coordinate with manual deployments or different repositories.

**Important:** `CD_ENABLED` is an operational switch, not a security boundary. A trusted writer who can change workflows can potentially access repository secrets. Protect `main`, require review and required checks where the repository plan supports them, and restrict trusted contributors. Do not expose deployment credentials to fork/PR code.

---

## 7. Validate the change and open a pull request

### Step 5A — Local verification

```bash
git status --short
git diff --check
git diff -- databricks.yml
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** two intended files changed/created, 14 tests pass. No change to `resources/jobs.yml`, existing CI, notebooks or tests. Open the new workflow and inspect it before staging.

On the live path, validate the new bundle against the local authenticated workspace, **but do not deploy locally**:

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_23
export PREFIX=ecomsphere17_s23
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
databricks bundle validate -t cd_lab -p FREE --var="$BUNDLE_VARS,release_sha=local-check"
```

**Expected:** `cd_lab` target, correct workspace, a path ending in `/cd_lab`, successful validation. Resolve errors/warnings that affect deployment before proceeding. Do not use `--force` or `--force-lock` to bypass a problem. If using the no-credential workflow-only path and no local workspace is available, record local bundle validation as pending.

### Step 5B — Push the feature branch and review the PR

```bash
git add databricks.yml .github/workflows/cd.yml
git diff --cached --check
git diff --cached --stat
git commit -m "Session 23: Automate isolated Databricks deployment"
git push -u origin session23-continuous-deployment
```

```bash
gh pr create --base main --head session23-continuous-deployment \
  --title "Session 23: Continuous deployment" \
  --body "Add a test-gated CD workflow and separate cd_lab target. Keep schedules paused."
gh pr view --web
```

If the PR already exists, open it rather than creating a duplicate. GitHub → PR → Files changed: review the two files. Checks: wait for the existing **EcomSphere CI** workflow to pass. The new CD workflow does not deploy from a pull request. Required-check enforcement depends on repository settings/plan; a green check alone is not a branch protection rule.

---

## 8. Observe automatic deployment and prove the revision

### Step 6A — Enable the live deployment only when ready

Before merging, confirm the catalog exists, the intended identity is authorized, the secret is set, the local bundle validated, and there are no active/queued runs of the CD lab jobs. If repeating the exercise, confirm all existing CD lab schedules remain paused. Do not activate any schedule today.

**GitHub:** Settings → Secrets and variables → Actions → Variables → edit `CD_ENABLED` to `true` **only on the live path**. On the workflow-only path leave it `false`.

Review and merge the PR through the permitted GitHub method. A push to `main` starts the new CD workflow automatically, without the developer issuing `bundle deploy`.

### Step 6B — Inspect GitHub Actions

**GitHub:** Actions → EcomSphere CD → select the run for the merge commit. Expand each job and step.

| Step | Live-path expected result |
|---|---|
| Verify release | Green; 14 tests pass |
| Demonstrate failed release gate | Skipped (normal push) |
| Install Databricks CLI | Version 1.31.0 |
| Authenticate | `Databricks identity verified` |
| Validate | Successful bundle validation |
| Deploy | Successful deployment |
| Summary | Links to the two deployed jobs |

Also expect the existing EcomSphere CI workflow on the main push; it is independent. CD does not depend on that separate workflow's status; its own verification job is the gate.

**Workflow-only path:** Verify release succeeds, Deploy to Databricks CD lab is skipped because `CD_ENABLED=false`. Record this as a workflow/gate proof only. An overall green workflow with a skipped deploy job is not evidence of a deployed application.

**Optional CLI inspection:**

```bash
gh run list --workflow cd.yml --branch main --limit 5
```

Do not paste logs containing credentials. Wait for the selected run to finish before starting the negative demonstration. If authentication or validation fails, do not claim deployment success; see Section 11.

### Step 6C — Mandatory deployed configuration verification (live path)

First synchronize the local branch with the exact merged source. Confirm the selected CD run refers to the same revision; if a newer push occurred, use the SHA from the successful run and don't mistake a newer commit for the deployed version.

```bash
git switch main && git pull --ff-only origin main
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_23
export PREFIX=ecomsphere17_s23
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
export RELEASE_SHA="$(git rev-parse HEAD)"
echo "$RELEASE_SHA"
databricks bundle summary -t cd_lab -p FREE --var="$BUNDLE_VARS,release_sha=$RELEASE_SHA"
```

**Expected:** both CD lab jobs, not the existing `dev` jobs. If a later unrelated commit was pushed, replace `RELEASE_SHA` with the actual full SHA from the completed CD run before comparing tags.

**Databricks:** Jobs & Pipelines → search for `[s23-cd` → open the pipeline job. Use the link in the bundle summary if multiple jobs have similar names. Record both pipeline and reset job IDs from their URLs/summary. The pipeline must show a paused 30-minute schedule. Open the job settings and inspect tags, or use the commands below.

```bash
read -r -p "CD lab pipeline job ID: " PIPELINE_JOB_ID
read -r -p "CD lab reset job ID: " RESET_JOB_ID
databricks jobs get "$PIPELINE_JOB_ID" -p FREE -o json
databricks jobs get "$RESET_JOB_ID" -p FREE -o json
```

Compare actual deployed fields:

| Field | Expected value |
|---|---|
| Pipeline job name | Starts with `[s23-cd ` |
| `tags.release_sha` | Exact full SHA from the successful CD run |
| `schedule.quartz_cron_expression` | `0 0/30 * * * ?` |
| `schedule.timezone_id` | `Asia/Kolkata` |
| `schedule.pause_status` | `PAUSED` |
| `max_concurrent_runs` | 1 |
| `queue.enabled` | true |
| Notebook task `base_parameters.catalog` | `cl_ex_23` |
| Notebook task `base_parameters.prefix` | `ecomsphere17_s23` |
| Task graph | Four dynamic tasks from Session 21 still present |
| Reset job | No automatic schedule; release SHA tag present |

**Why inspect actual deployed settings?** `bundle validate` only checks local configuration. `bundle summary` identifies deployed resources. `jobs get` proves what the workspace actually holds. The release SHA tag ties the deployed configuration to the GitHub release; it is a traceability marker, not a cryptographic attestation.

Do not click Run now. There is no need to process the fixture batches, and deployment success does not imply data-processing success. The existing 14 tests are local tests, not Spark integration tests.

---

## 9. Demonstrate that failure blocks deployment

### Concept — A failed dependency stops the downstream job

A real unit-test failure produces a nonzero exit status. GitHub marks verification as failed, and the deploy job with `needs: verify` and `success()` is skipped.

We can reproduce that orchestration behavior without merging defective application code. The optional `demo_block_deploy` input deliberately fails the final verification step **after** the normal 14 tests. This is a synthetic failed release gate, not a failing business test. We already demonstrated actual regression-test failure in the CI session.

### Step 7A — Run the negative scenario

**GitHub:** Actions → EcomSphere CD → Run workflow → select branch `main` → enable `demo_block_deploy` → Run workflow.

Or use Git Bash (the workflow must already exist on the default branch):

```bash
gh workflow run cd.yml --ref main -f demo_block_deploy=true
gh run list --workflow cd.yml --branch main --limit 5
```

**Expected:** normal tests pass, `Demonstrate failed release gate` exits with code 1, Verify release is red, Deploy to Databricks CD lab is skipped, and the whole run fails. No Databricks authentication/deployment step is executed in this run.

On the live path, verify the existing job ID and SHA tag from Step 6C are unchanged. No `bundle deploy` is needed to recover.

### Step 7B — Retry with a successful gate

After the negative run completes, start a **new** manual workflow with the input unchecked (or use the command below). Rerunning the failed workflow with the same input would intentionally fail again.

```bash
gh workflow run cd.yml --ref main -f demo_block_deploy=false
```

**Expected:** 14 tests pass and the demo failure step is skipped. If `CD_ENABLED=true`, deploy runs again; if false, deployment is skipped by design. Repeat Step 6C after a live deployment. The same target and identity should update the same two job resources, not create duplicates. If the SHA is unchanged, no new application revision is introduced.

If time is short, the first successful push run plus the failed manual gate provide the two key proofs; the manual retry is optional because it repeats the successful path. Do not run two demos concurrently.

---

## 10. Close the lab safely and save the checkpoint

### Step 8A — Stop future automatic deployments until the next exercise

**GitHub:** Settings → Secrets and variables → Actions → Variables → set `CD_ENABLED=false`. This disables future deployment decisions but does not cancel a deployment step already running. Wait for the current workflow to finish; cancel only an unwanted queued/running lab workflow if needed and inspect the resulting state.

**Databricks:** verify both CD lab jobs have no active automatic triggers (pipeline schedule PAUSED; reset has no schedule). Do not delete previous session jobs or catalogs. Deployment has not intentionally run any business tasks.

Revoke the short-lived lab PAT under Databricks Settings → Developer → Access tokens → Manage, and delete `DATABRICKS_TOKEN` from GitHub repository secrets after the live demonstration. If a token was exposed, revoke immediately, investigate and replace it. The next session will explicitly configure the authorized deployment identity again. Keep non-sensitive variables and workflow code.

### Step 8B — Save the completed baseline ZIP

From clean, synchronized `main`:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
```

If the working tree is clean, both files are merged and all 14 tests pass, archive the code baseline:

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git archive --format=zip --output="$ZIP_DIR/Session_23_EcomSphere_Baseline.zip" HEAD
ls -lh "$ZIP_DIR/Session_23_EcomSphere_Baseline.zip"
git log -1 --oneline
```

Record the commit ID with the ZIP. It includes tracked code and configuration only, not Git history, GitHub secrets/variables, workspace data or deployed job state. Confirm no credentials are tracked. If the live deployment could not be performed, label this as a verified code/workflow checkpoint with live deployment pending; do not claim a completed live release. If the PR isn't merged, do not archive the branch as the final baseline.

---

## 11. Common issues and questions

### Troubleshooting — restart from the failed step

| Symptom | What to check |
|---|---|
| Only 10 tests on main | Recover the Session 21 and 22 baseline using Appendix A. |
| Run workflow button absent | Workflow must exist on the default branch with `workflow_dispatch`; check Actions permissions. |
| Deploy skipped after green tests | Check `CD_ENABLED`, branch and `needs` status. |
| 401 / 403 | Confirm host, token validity and authorized identity/scopes; do not bypass workspace policy. |
| PAT creation unavailable | Use the workflow-only path or approved trial/paid workspace authentication. |
| CLI installation failure | Check the pinned action tag and repository Actions policies. |
| Identity check fails | The token is not for the expected user. Correct the intended identity/host rather than removing the check. |
| Bundle shows old catalog or tags | Check target and deploy identity; use the actual job ID and successful run SHA. |
| Deploy fails after partial updates | Inspect bundle/job state. A failed deploy is not automatically rolled back. Resolve the error and rerun the same approved revision if still current. |
| Wrong job / duplicate names | Confirm root path, target, workspace and deployment identity; do not destroy an unknown deployment. |
| Job runs unexpectedly | Pause the correct schedule, inspect active runs and cancel only unwanted lab runs. |

### FAQ — what students may ask

**1. Is this continuous delivery or deployment?**  
When enabled, reviewed main changes automatically deploy to the CD lab. That is continuous deployment to this target. A process that keeps releases ready and requires a separate deployment approval is continuous delivery. A PR approval is not the same as a deployment approval.

**2. Why do we still have CI if CD runs tests?**  
CI validates proposed changes before merge. CD verifies the integrated revision immediately before deployment. Repeating inexpensive checks is intentional in this lab; reusable workflows can reduce duplication later.

**3. Why not trigger deployment directly from a PR?**  
A PR may contain unreviewed code. We deploy from trusted, reviewed `main`. This keeps credentials away from the PR verification path. Repository write permissions and rules still matter.

**4. Does GitHub automatically use my Databricks login?**  
No. A hosted runner is a separate machine. It needs its own authorized unattended credentials. Local `FREE` is a profile name, not a portable identity.

**5. Why use PAT in this demonstration if OAuth is better?**  
Only as an authorized short-lived teaching option in a sandbox. For enterprise use, prefer a dedicated service principal with workload identity federation or M2M OAuth. Never use personal production credentials.

**6. Is a GitHub secret a Databricks permission?**  
No. GitHub stores a credential. Databricks still authenticates the caller and checks its workspace/object permissions. A secret name is not a role.

**7. What if tests pass but bundle validation fails?**  
The deployment step stops before `bundle deploy` because the shell fails on a nonzero exit. The verify job can still be green while the deploy job fails.

**8. Does a successful bundle deployment run the pipeline?**  
No. Deployment changes definitions and code. Execution happens via Run now, a run command or a trigger. Our schedule remains paused.

**9. Does the release SHA mean every table is from that release?**  
No. It records the deployed job configuration's code revision. Actual data outputs require a run and validation; they may come from earlier runs.

**10. Why have a new target if we already have `dev`?**  
To avoid replacing the prior lab jobs. The target name is part of the bundle state path. It is a separate deployment, not a separate security boundary or physical workspace.

**11. Does GitHub concurrency replace `max_concurrent_runs: 1`?**  
No. GitHub concurrency controls deployment workflows. Databricks job concurrency controls data-processing runs. A bundle deployment lock adds a separate safeguard against concurrent deployment operations.

**12. Will every commit necessarily deploy in order?**  
No. The default GitHub concurrency pending behavior can replace older queued runs. A deployment of the latest approved revision is our lab goal; a release process that requires every revision needs a different queue/promotion design.

**13. Can I change the deployed job directly in the workspace?**  
You can if authorized, but that causes drift from the source-controlled bundle and may be overwritten by a later deploy. Update the YAML through the reviewed workflow instead.

**14. What if the deployment is defective?**  
Disable automatic deployments, investigate the deployed state and use a known-good release through a controlled rollback process. Code rollback does not automatically revert Delta data or watermarks. Detailed rollback is a later exercise.

### Three active-recall questions

1. A PR passes CI. It is merged, but the CD verification job fails. Which revision was tested, and what happens to deployment?
2. The release SHA is correct, but Gold tables still contain yesterday's data. Is deployment broken? Explain.
3. Two changes reach `main` quickly while the first deployment is running. Which two controls in the workflow/bundle prevent overlapping deployment, and why is Databricks job concurrency different?

<details>
<summary>Check your answers after attempting</summary>

1. CD tests the merged revision associated with its run. The `needs` dependency plus success condition blocks deployment if it fails.
2. Not necessarily. Deployment changes code and job settings; it does not run the paused pipeline or refresh business data.
3. GitHub's `concurrency` group and the bundle deployment lock protect deployment operations. `max_concurrent_runs` limits the executions of a Databricks job, not release workflows.

</details>

---

## Appendix A — Recover the previous baseline only if it is missing

**Skip this entire appendix if Step 1B already reports 14 tests and the paused schedule.** This is a pre-class recovery procedure, not part of the one-hour CD lesson.

First prefer your own completed Session 21/22 branch or committed baseline. Check `git branch -avv`, `git stash list`, `gh pr list --state open` and the saved baseline ZIP. If the delivered work is on a local branch, review it, run the tests and complete its PR. If it is in a stash, inspect `git stash show -u --stat <stash-ref>` (replace the placeholder) before applying to an appropriate recovery branch; use `git stash apply`, not `pop`, to retain the backup. Do not apply a stash onto a partially updated application without inspecting conflicts.

If your actual changes are missing and you are back at the exact Session 20 application (10 passing tests), the following blocks restore the previously published Session 21 implementation and Session 22 schedule. They are the original application-update blocks, not a new redesign. If Session 21 is already correct, use only Recovery B on a clean recovery branch.

### Recovery A — Restore Session 21 from the clean Session 20 application

Confirm the working tree is clean and application code matches the known Session 20 merge (`6280212` in the reference repository). Documentation-only commits are fine:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git diff --stat 6280212 HEAD -- notebooks resources tests config databricks.yml .github/workflows
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** no application diff, exactly 10 tests, `OK`. If you have a different commit history, verify the actual application files and baseline; do not reset the repository to the reference hash. If a partial implementation or unexpected diff exists, stop and resolve it first. Then create a new recovery branch:

```bash
git switch -c recover-sessions21-22
```

Run each block once, in order. Stop at the first failure. Existing files must not be overwritten blindly. If a block says a file exists, inspect the existing file before proceeding.

#### Recovery A1 — Create runtime functions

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

#### Recovery A2 — Create runtime notebook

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

#### Recovery A3 — Create four runtime tests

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

#### Recovery A4 — Update the dispatcher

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

#### Recovery A5 — Update the job graph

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

**Verification:**

```bash
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
git status --short
```

Expected: 14 tests, OK; the five Session 21 files are added/modified. If restoring both sessions, proceed to Recovery B. If Session 21 is already present and only Session 22 is missing, start Recovery B from clean synchronized main on a new `recover-sessions21-22` branch.

### Recovery B — Restore the paused Session 22 schedule

Confirm all 14 tests pass and the four dynamic tasks exist. If the schedule already exists and is correct, skip the update. The previously published Session 22 block preserves all task definitions.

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
python -X utf8 -m unittest discover -s tests -v
git diff --check
git status --short
grep -A 3 '^      schedule:' resources/jobs.yml
```

Review the actual changes. If both sessions were missing, stage the five intended files below. If only the schedule was missing, staging these already tracked, unchanged Session 21 files is harmless; only `resources/jobs.yml` should appear in the staged diff.

```bash
git add notebooks/task.py resources/jobs.yml notebooks/ecomsphere/runtime.py \
  notebooks/runtime_task.py tests/test_runtime.py
git diff --cached --stat
git commit -m "Restore completed Session 21 and 22 application baseline"
git push -u origin recover-sessions21-22
```

```bash
gh pr create --base main --head recover-sessions21-22 \
  --title "Restore completed Session 21/22 baseline" \
  --body "Restore dynamic task execution and paused schedule from delivered lessons."
gh pr view --web
```

Wait for CI, review and merge through the allowed method. Then return to Step 1B and verify the 14 tests and paused schedule. This restores source code, not historical workspace state, and is not a new live Databricks test. Do not claim an older Session 21 checkpoint from a combined Session 22 recovery commit. No force push or workspace deletion is needed.

---

## Appendix B — Enterprise authentication (conceptual extension)

The main lab uses an authorized short-lived PAT only where available. This appendix shows what changes in enterprise authentication. It requires separate administrator provisioning and is not a second hands-on task today.

| PAT path | OAuth M2M | Workload identity federation |
|---|---|---|
| `DATABRICKS_AUTH_TYPE: pat` | `DATABRICKS_AUTH_TYPE: oauth-m2m` | `DATABRICKS_AUTH_TYPE: github-oidc` |
| `DATABRICKS_HOST` | `DATABRICKS_HOST` | `DATABRICKS_HOST` |
| `DATABRICKS_TOKEN` secret | `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` | `DATABRICKS_CLIENT_ID` and authorized federation policy |
| Credential has a fixed expiration | CLI obtains OAuth access tokens using the client credential | CLI exchanges GitHub OIDC identity for Databricks OAuth credentials |

For federation, an administrator must provision the service principal, assign workspace access and required permissions, and configure a policy bound to the correct repository/ref or approved workflow identity. The calling workflow needs `id-token: write` for the OIDC exchange, in addition to repository read access. Free Edition lacks the account-level administration needed for this provisioning. Do not grant these permissions or copy secrets into a workflow unless the corresponding identity is actually configured.

When switching from a personal identity to a service principal, redesign the bundle root path and job permissions/run identity deliberately; a different authenticated user may produce a different deployment state path. Remove or replace the lab's `CD_EXPECTED_USER` check with an approved service-principal identity check, not an unchecked credential. Formal environment promotion and production governance are subsequent sessions.

---

## References — official documentation

- [Databricks Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Databricks GitHub Actions CI/CD](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github/)
- [Databricks bundle authentication](https://docs.databricks.com/aws/en/dev-tools/bundles/authentication)
- [Databricks PAT authentication and scopes](https://docs.databricks.com/aws/en/dev-tools/auth/pat)
- [Databricks unified authentication environment variables](https://docs.databricks.com/aws/en/dev-tools/auth/env-vars)
- [Databricks OAuth M2M](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m)
- [GitHub Actions identity federation](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github)
- [Databricks bundle deployment modes](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes)
- [Databricks bundle configuration reference](https://docs.databricks.com/aws/en/dev-tools/bundles/reference)
- [Databricks bundle CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Databricks CLI setup action](https://github.com/databricks/setup-cli)
- [GitHub workflow syntax and concurrency](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [GitHub secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [GitHub variables](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables)
- [GitHub manually running workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
