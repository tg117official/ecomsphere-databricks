# Session 23 — Continuous deployment with GitHub Actions

**60 minutes · GitHub Actions, GitHub CLI, Databricks CLI, Databricks bundle**

## Today at a glance

**The problem**

- GitHub already tests your pull requests, but a person still deploys by hand after the merge.
- Nothing records which revision is deployed, and untested code can reach the workspace.

**What you build**

- A GitHub workflow, `cd.yml`, that tests the merged code, validates the bundle, and deploys it.
- A separate `cd_lab` target that tags the deployed jobs with the release SHA.

**What you will see**

| Run | What happens | Result |
|---|---|---|
| Push to `main` | Tests pass, then the bundle deploys | 14 tests pass. Two jobs named `[s23-cd ...` exist. Their `release_sha` tag equals the run's commit |
| Manual run, `demo_block_deploy` on | The last verify step fails on purpose | Verify is red. Deploy is skipped |
| Manual run, `demo_block_deploy` off | Tests pass again | Deploy runs again, or is skipped on the gate-only path |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. Deploy by hand.** What you have done so far. | You run `databricks bundle deploy` from your laptop. | Nothing stops untested code. Nothing records the revision. |
| **2. Test first, then deploy by hand.** What you have done so far. | CI checks the pull request. You deploy yourself after the merge. | Deployment waits for a person. The deployed version is a guess. |
| **3. Deploy automatically after the tests pass.** Steps 5–17. | GitHub tests the merged revision, deploys it to `cd_lab`, and tags it with the SHA. | It uses a personal token and one target. Service-principal sign-in and Dev-to-Test promotion come later. |

| Time | What you do | Section |
|---|---|---|
| 0–5 min | Read the problem, the terms, and the plan | [What you will build](#what-you-will-build) |
| 5–15 min | Connect GitHub to the workspace | [Step 5](#step-5--create-the-lesson-catalog-live-path) |
| 15–30 min | Add the target and the workflow, then verify locally | [Step 7](#step-7--add-the-cd_lab-target) |
| 30–45 min | Open the pull request, merge, and check the deployment | [Step 11](#step-11--push-the-branch-and-open-the-pull-request) |
| 45–55 min | Block a deployment, then run the gate again | [Step 14](#step-14--block-a-deployment-on-purpose) |
| 55–60 min | Switch CD off and save the baseline | [Step 16](#step-16--switch-cd-off-and-clean-up) |

Do Steps 1–4 before the hour. They check your code and your sign-in options.

## What you will build

| Object | What it is | Why it exists |
|---|---|---|
| `.github/workflows/cd.yml` | A new GitHub workflow | Tests a merged revision and deploys exactly that revision |
| `cd_lab` in `databricks.yml` | A new bundle target | Keeps today's jobs apart from the `dev` jobs |
| `release_sha` in `databricks.yml` | A new bundle variable | Tags each deployed job with the Git commit |
| Repository variables and secret | Settings in GitHub | Give the runner the workspace host, expected user, catalog, prefix, and token |
| Catalog `cl_ex_23` | A Unity Catalog catalog | Gives the `cd_lab` target a catalog that belongs to this lesson |

| Term | What it means |
|---|---|
| **Continuous Integration (CI)** | Automatically check each code change. The `verify` job in `.github/workflows/ci.yml` does this. |
| **Continuous delivery** | Keep every tested change ready to release. A person may still approve the deployment. |
| **Continuous Deployment (CD)** | Automatically deploy a change after its checks pass. `.github/workflows/cd.yml` does this today. |
| **Runner** | The machine that runs a workflow job. Here it is `runs-on: ubuntu-latest`. |
| **Workflow trigger** | The event that starts a workflow: `on: push` and `workflow_dispatch`. |
| **Secret** | A sensitive value, such as a token. GitHub → **Settings** → **Secrets and variables** → **Actions**. |
| **Variable** | An ordinary setting, such as the catalog name. Same page, **Variables** tab. |
| **Deployment gate** | A check that must pass before deployment. In `cd.yml` it is `needs: verify` plus the `if` line. |
| **Deployment concurrency** | A rule that stops two CD runs from deploying to the same target at once. It is the `concurrency` key. |
| **Bundle validate** | Checks the bundle configuration. It runs no job. |
| **Bundle deploy** | Uploads code and updates the job definitions in the workspace. |
| **Bundle run** or **Run now** | Starts a Databricks job. Nothing in this lesson does that. |

A GitHub workflow is not a Databricks job. GitHub Actions runs the deployment commands. Databricks runs the data tasks only when a job is started.

```mermaid
flowchart LR
 A[Merge to main] --> B[GitHub runner: tests]
 B --> C{Passed?}
 C -- No --> D[Deployment skipped]
 C -- Yes --> E[Sign in and validate]
 E --> F[Deploy cd_lab]
 F --> G[Check the deployed jobs]
```

The EcomSphere schedule stays **PAUSED**. Today does not change the batch parameter, the watermarks, the Auto Loader checkpoints, the transformations, or the quality rules. No Spark job runs.

<details>
<summary><b>If you took Session 22: what changed</b></summary>

- Two files change: `databricks.yml` (edited) and `.github/workflows/cd.yml` (new).
- `resources/jobs.yml`, the notebooks, the tests, and `.github/workflows/ci.yml` stay as they are.
- You deploy with a GitHub workflow instead of your laptop.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | An isolated learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. Free Edition has no account-level federation setup. | Your Databricks account |
| Tools | Git Bash, Python, GitHub CLI (`gh`), Databricks CLI, and the CLI profile `FREE` for your workspace. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| Repository | Your own private EcomSphere repository, or a private copy. You can change Actions settings and merge pull requests. Only trusted maintainers can edit workflows. | GitHub |
| Actions | GitHub Actions is on and has runner quota. | Repository → **Actions** |
| Code | Completed Session 22 on a clean `main`: 14 tests, four dynamic tasks, a paused schedule | Step 1, or the Appendix |
| Credential | Live path: a short-lived Databricks token for your lab identity, allowed to deploy jobs and workspace files. Gate-only path: none. | Step 4 |
| Data | No real business data and no production credentials | — |

| Path | When you use it | What it proves |
|---|---|---|
| **Live path** | You have an authorized token | A real deployment to `cd_lab`, checked in Step 13 |
| **Gate-only path** | You have no authorized token | A real GitHub run in which verify passes and deploy is skipped. It proves the gate. It is not a deployment. |

---

## Before class

### Step 1 — Confirm the starting code

**Who:** you.  
**Starting state:** your checkout is at `/d/TG117/Projects/ecomsphere-databricks`. It should be on a clean `main` with completed Session 22: 14 tests, the four Session 21 tasks, and a paused schedule.  
**Why:** today's change builds on the Session 21 and 22 code, so deploying without it would deploy the wrong job graph.

> [!WARNING]
> If you have local changes or stashes, do not switch branches or discard them. Commit and merge the earlier sessions first. If the Session 21 and 22 code is missing, use the Appendix at the end.

1. Open Git Bash and run the commands below. They only read your repository state.  
   *You need to see unfinished work before you switch branches.*

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
git fetch origin --prune
git branch -avv
git stash list
gh pr list --state open
```

2. Read the output. Local changes, stashes, or open pull requests mean unfinished work. Stop and sort them out first.
3. From a clean working tree, update `main`, run the tests, and check the Session 21 tasks and the schedule:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
grep -nE 'task_key: (select_datasets|validate_datasets|has_rejects|quarantine_report)$' resources/jobs.yml
grep -A 3 '^      schedule:' resources/jobs.yml
```

**Expected:** 14 tests and `OK`. Each of the four task names appears (some also appear in a dependency list). The schedule block reads:

```yaml
      schedule:
        quartz_cron_expression: "0 0/30 * * * ?"
        timezone_id: Asia/Kolkata
        pause_status: PAUSED
```

4. If only 10 tests pass or the schedule is missing, stop and use the Appendix.  
   *Never lower the expected test count to keep going.*

Your verified commit is today's baseline. No fixed commit is assumed.

### Step 2 — Save the baseline and create today's branch

**Who:** you.  
**Starting state:** clean `main` with 14 passing tests.  
**Why:** a backup branch and a ZIP let you return to a known state if today's change goes wrong.

> [!NOTE]
> If the branch `session23-continuous-deployment` already exists, inspect it first. Resume it only if it matches the steps you have already done. If `Session_22_EcomSphere_Baseline.zip` already exists, keep it.

1. Run the commands below in Git Bash. They create a backup branch, save the Session 22 ZIP if it is missing, and create today's branch.  
   *`git archive` stores tracked files from a verified commit and never credentials.*

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git branch "backup/session23-baseline-$(date +%Y%m%d-%H%M%S)" HEAD
if [ ! -f "$ZIP_DIR/Session_22_EcomSphere_Baseline.zip" ]; then
  git archive --format=zip --output="$ZIP_DIR/Session_22_EcomSphere_Baseline.zip" HEAD
fi
git switch -c session23-continuous-deployment
```

**Expected:** you are on `session23-continuous-deployment`, and `Session_22_EcomSphere_Baseline.zip` exists in `/d/TG117/Projects/ecomsphere-baselines`.

### Step 3 — Set the local environment variables

**Who:** you.  
**Starting state:** you are on `session23-continuous-deployment`, and the CLI profile `FREE` points to your learning workspace.  
**Why:** the same names are used by every later command, so a wrong catalog or profile shows up here first.

1. Run the commands below in Git Bash. They set the profile, catalog, prefix, and target, print the bundle variables, and show who the CLI is signed in as.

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

**Expected:** `catalog=cl_ex_23,prefix=ecomsphere17_s23`, a CLI version, and your workspace identity.

2. Write down the `userName` value from the identity output. Do not share credentials.  
   *Step 6 stores it as `CD_EXPECTED_USER`.*
3. Check that the workspace URL in your browser matches the profile.
4. If your sign-in has expired, run `databricks auth login --profile FREE --host <your-workspace-url>`. Replace the placeholder before you run it.

<details>
<summary><b>Why a second target</b></summary>

You add the target `cd_lab` in Step 7. It keeps this experiment apart from your existing `dev` deployment, and both can use the same workspace. It is not yet the Dev-to-Test promotion design.

</details>

### Step 4 — Choose a sign-in path for the runner

**Who:** you, with a workspace administrator if your policy needs one.  
**Starting state:** you can sign in on your laptop. A GitHub runner has no Databricks login.  
**Why:** a runner starts fresh, cannot open a browser, and needs its own authorized identity to deploy.

> [!CAUTION]
> Never paste a token into YAML, a notebook, a command argument, chat, or Git. Do not show the token screen while sharing your screen.

> [!WARNING]
> If the token page is missing or the token is rejected, stop. Do not bypass the restriction. Do not export a cached browser-login token. Free Edition does not promise token support.

1. In Databricks, open the user menu (top right) → **Settings** → **Developer** → **Access tokens** → **Manage**.
2. Select **Generate new token** if the page shows it and your policy allows it.
3. Name the token `session23-cd-lab`.  
   *The name tells you which token to revoke in Step 16.*
4. Set a lifetime of one day, or the shortest your workspace allows.
5. Select only the permissions that bundle deployment needs. If scoped tokens are required, ask your administrator for the workspace and jobs scopes.  
   *Do not widen permissions to make the demo work. A dedicated sandbox identity is better than your own.*
6. Copy the token into a password manager. You paste it into GitHub in Step 6.
7. If you have no authorized token, leave `CD_ENABLED=false` in Step 6 and follow the gate-only path.  
   *The gate-only path is still a real GitHub run. It is not a Databricks deployment, and live deployment stays pending.*

<details>
<summary><b>How the runner signs in</b></summary>

| Your laptop | A GitHub-hosted runner |
|---|---|
| Has the `FREE` CLI profile | Starts in a fresh environment |
| Can open a browser to sign in | Must sign in with no person present |
| Has your local repository | Downloads the exact revision with checkout |

A GitHub token (used to reach GitHub) is not a Databricks token.

| Method | What signs in | Typical use |
|---|---|---|
| OAuth U2M | A person, in a browser | Your local CLI |
| Personal access token (PAT) | A user or service principal | A short-lived lab credential, only if allowed |
| OAuth M2M | A service principal's client ID and secret | Unattended automation |
| Workload identity federation (OIDC) | GitHub's signed identity, exchanged for a short-lived Databricks token | The preferred team setup once an administrator configures it |

A PAT is a legacy credential, not the long-term design. The permissions of the identity still apply, and a secret store does not make an overprivileged token safe. Today's runnable path uses a PAT for the same lab identity as your local CLI, so the check in Step 13 is simple. The other methods are in the closing note.

</details>

---

## Exercise

### Step 5 — Create the lesson catalog (live path)

**Who:** you.  
**Starting state:** the catalog `cl_ex_23` should not exist yet.  
**Why:** the `cd_lab` target needs a catalog that belongs to this lesson, so deployment never touches data owned by others.

> [!NOTE]
> Gate-only path: skip this step and go to Step 6.

> [!WARNING]
> If `cl_ex_23` already exists, inspect it first. Do not reset, delete, or reuse data that belongs to others.

1. In Databricks, open **SQL Editor**, and pick a running SQL warehouse you are allowed to use.  
   *You can also use **Catalog** → **Create catalog** and name it `cl_ex_23`. Then go to item 3.*
2. In the SQL editor, run:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_23;
```

3. In Git Bash, check that the catalog exists:

```bash
databricks catalogs get cl_ex_23 -p FREE -o json
```

**Expected:** the catalog name `cl_ex_23`. If the call fails, fix the workspace or permission problem before you continue. Deployment creates no tables and loads no data.

### Step 6 — Add the GitHub variables and secret

**Who:** you.  
**Starting state:** your repository has no CD settings.  
**Why:** the runner cannot see your laptop, so GitHub variables and one secret hand it the workspace host, the expected user, the catalog, the prefix, and the token.

> [!CAUTION]
> The token goes in **Secrets**, never in **Variables**. Host and catalog are settings, not passwords. Follow your organization's rules if they are sensitive.

1. In GitHub, open your repository → **Settings** → **Security** → **Secrets and variables** → **Actions**.
2. Open the **Variables** tab.
3. For each row below, select **New repository variable**, then enter the name and value:

   | Name | Value |
   |---|---|
   | `CD_ENABLED` | `false` |
   | `DATABRICKS_HOST` | The workspace origin, starting with `https://`. No notebook path and no query parameters. |
   | `CD_EXPECTED_USER` | The `userName` you wrote down in Step 3 |
   | `CD_CATALOG` | `cl_ex_23` |
   | `CD_PREFIX` | `ecomsphere17_s23` |

4. Live path only: open the **Secrets** tab and select **New repository secret**.
5. Name it `DATABRICKS_TOKEN` and paste the token privately.  
   *The runner reads it only in the deploy step.*
6. In Git Bash, list the names you added:

```bash
gh variable list
gh secret list
```

**Expected:** five variable names. On the live path you also see the secret name `DATABRICKS_TOKEN`. GitHub never shows the secret value.

<details>
<summary><b>How the workflow reads these settings</b></summary>

`${{ vars.CD_CATALOG }}` reads a GitHub variable. `${{ secrets.DATABRICKS_TOKEN }}` reads a secret. GitHub evaluates both before the command runs. Databricks never sees the names.

</details>

### Step 7 — Add the `cd_lab` target

**Who:** you.  
**Starting state:** you are on `session23-continuous-deployment`. `databricks.yml` has the `dev` target and no `cd_lab` target.  
**Why:** a second target gives the CD jobs their own workspace path and job prefix, so they never replace your `dev` jobs. The `release_sha` tag records which commit was deployed.

> [!WARNING]
> Run the script in item 4 once. It stops if `cd_lab` or `release_sha` already exists, so inspect the file instead of repeating it.

1. Open `databricks.yml` and find `workspace.root_path` and `targets.dev`.  
   *The root path holds your user name, the bundle name, and the target. A new target gives a new path.*
2. Read the new variable. It goes under `variables`:

```yaml
  release_sha:
    description: Git commit deployed by CI/CD
    default: local-check
```

3. Read the new target. It goes under `targets`:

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

4. In Git Bash, run the script. It adds both pieces to `databricks.yml` and stops if the file does not have the expected shape:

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

5. In Git Bash, review the change and check the schedule:

```bash
git diff -- databricks.yml
grep -A 3 '^      schedule:' resources/jobs.yml
```

**Expected:** the diff shows only the new variable and the new target. `dev` is unchanged and still the default. The pipeline `schedule` still reads `pause_status: PAUSED`.

<details>
<summary><b>How the two targets differ</b></summary>

| Existing target | New lab target |
|---|---|
| `dev` | `cd_lab` |
| Your developer jobs | Separate CD lab jobs |
| Root path ends with `/dev` | Root path ends with `/cd_lab` |
| Deployed from your laptop | Deployed from a GitHub runner |

The root path includes the signed-in user, the bundle name, and the target. A different deployment identity can change that path, so two identities do not necessarily manage the same deployment. Today you use the same user token and a separate target.

Development mode normally turns the deployment lock off. The `lock` setting turns it on for this automated target. The new target changes no data and creates no second workspace.

</details>

### Step 8 — Create the CD workflow

**Who:** you.  
**Starting state:** `.github/workflows/ci.yml` compiles the code and runs the unit tests. There is no deployment workflow.  
**Why:** the CD workflow tests the merged revision again, then deploys exactly that revision, so no untested code reaches the workspace.

> [!WARNING]
> The command below does not overwrite an existing `cd.yml`. If the file exists, it prints a message. Inspect that file instead.

1. In Git Bash, from the repository root, run the command. It creates `.github/workflows/cd.yml` with two jobs:
   - `verify` checks out the code, compiles it, runs the 14 tests, and can fail on purpose.
   - `deploy` waits for `verify`, installs the Databricks CLI, signs in, validates the bundle, deploys it, and prints a summary.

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

**Expected:** a new file `.github/workflows/cd.yml`.

2. Open the file in your editor and confirm both jobs are there.

<details>
<summary><b>Design choices in the workflow</b></summary>

- **Tests run again.** CI checks a proposed change before the merge. CD checks the merged revision right before it deploys. The extra runner minute makes the dependency easy to see. A reusable workflow can remove the duplication later.
- **One step holds the credential.** Only the deploy step reads the token. The verify job has no Databricks credential in its environment.
- **No `-p FREE` on the runner.** The runner signs in through environment variables, not a local profile. Never turn on shell tracing (`set -x`) in that step.
- **Pinned action tag.** `databricks/setup-cli@v1.31.0` fixes the CLI release for this lesson. Teams should pin trusted actions to full commit SHAs and manage updates.
- **Masking has limits.** GitHub hides known secrets in logs, but that does not stop every accidental leak.

</details>

### Step 9 — Read the key lines

**Who:** you.  
**Starting state:** `.github/workflows/cd.yml` exists and has not been run.  
**Why:** the deployment gate and the credential rules sit in a handful of lines, so you should know where they are before GitHub runs them.

> [!IMPORTANT]
> `CD_ENABLED` is an operational switch, not a security boundary. A trusted writer who can change workflows can reach repository secrets. Protect `main`, require review and required checks where your repository plan supports them, and limit who can write. Never give deployment credentials to code from forks or pull requests.

1. Open `.github/workflows/cd.yml`.
2. Find each key below and read the line:

   | Code | What it does |
   |---|---|
   | `push: branches: [main]` | A merge or other push to `main` starts CD. |
   | `workflow_dispatch` | You can start the workflow by hand once it is on the default branch. |
   | `runs-on: ubuntu-latest` | A fresh GitHub-hosted Linux runner runs each job. |
   | `actions/checkout@v6` | Downloads the source revision for this run. Both jobs get the same revision. |
   | `permissions: contents: read` | The workflow's GitHub token can read the repository and nothing more. It grants no Databricks permission. |
   | `needs: verify` | Deploy waits for verify. |
   | `if: success() ...` | Deploy runs only when checks pass, the ref is `main`, and CD is on. |
   | `env` | Passes the workspace host, identity, and settings to the CLI. |
   | `$GITHUB_SHA` | The commit this run belongs to. |
   | `bundle validate` then `bundle deploy` | Validation must succeed before deployment starts. |
   | `concurrency` | Limits overlapping workflows in the same group. It is not the Databricks job's run limit. |

<details>
<summary><b>What concurrency does and does not do</b></summary>

GitHub concurrency is not a guaranteed first-in, first-out queue. With the default behavior, a newer pending run can replace an older pending run. `cancel-in-progress: false` stops GitHub from cancelling the run that is already deploying. GitHub concurrency does not coordinate with a deployment from your laptop or from another repository, so do not deploy `cd_lab` from your laptop while CD is on.

</details>

### Step 10 — Verify locally

**Who:** you.  
**Starting state:** `databricks.yml` is edited and `.github/workflows/cd.yml` is new. Both are uncommitted.  
**Why:** you catch mistakes on your laptop before GitHub runs the workflow with a credential.

> [!WARNING]
> Validate only. Do not deploy from your laptop, and never use `--force` or `--force-lock` to get past a problem.

1. In Git Bash, run the local checks:

```bash
git status --short
git diff --check
git diff -- databricks.yml
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** two intended files changed or created, and 14 tests pass. `resources/jobs.yml`, the existing CI workflow, the notebooks, and the tests are unchanged.

2. Open `.github/workflows/cd.yml` and read it before you stage it.
3. Live path only: in Git Bash, validate the new bundle against your workspace:

```bash
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_23
export PREFIX=ecomsphere17_s23
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
databricks bundle validate -t cd_lab -p FREE --var="$BUNDLE_VARS,release_sha=local-check"
```

**Expected:** target `cd_lab`, your workspace, a path ending in `/cd_lab`, and a successful validation. Fix any error or warning that affects deployment before you go on.

4. Gate-only path with no workspace login: skip item 3. The GitHub run later proves the gate, not the bundle.

### Step 11 — Push the branch and open the pull request

**Who:** you.  
**Starting state:** two files are changed locally, and local checks pass.  
**Why:** the pull request lets CI and a reviewer check the change before it reaches `main`, where CD starts.

1. In Git Bash, stage the two files, check them, commit, and push the branch:

```bash
git add databricks.yml .github/workflows/cd.yml
git diff --cached --check
git diff --cached --stat
git commit -m "Session 23: Automate isolated Databricks deployment"
git push -u origin session23-continuous-deployment
```

2. In Git Bash, create the pull request and open it in the browser:  
   *If the pull request already exists, open it instead of creating a duplicate.*

```bash
gh pr create --base main --head session23-continuous-deployment \
  --title "Session 23: Continuous deployment" \
  --body "Add a test-gated CD workflow and separate cd_lab target. Keep schedules paused."
gh pr view --web
```

3. In GitHub, open the pull request → **Files changed**, and review the two files.
4. Open the **Checks** tab and wait for **EcomSphere CI** to pass.

**Expected:** **EcomSphere CI** is green. The new CD workflow does not deploy from a pull request.

<details>
<summary><b>What a green check does and does not mean</b></summary>

A green check is not a branch protection rule. Whether checks are required before a merge depends on your repository settings and plan.

</details>

### Step 12 — Merge and watch the workflow

**Who:** you.  
**Starting state:** the pull request is open and CI is green. `CD_ENABLED` is `false`.  
**Why:** the merge is the trigger. The workflow tests and deploys without you running `bundle deploy`.

> [!IMPORTANT]
> Live path: before you merge, check that the catalog exists, the token is authorized, the secret is set, and the local bundle validation passed. Check that no CD lab job has an active or queued run. If you repeat the lesson, check that every CD lab schedule is still paused. Do not turn on any schedule.

1. Live path only: in GitHub, open **Settings** → **Secrets and variables** → **Actions** → **Variables**, and edit `CD_ENABLED` to `true`.  
   *On the gate-only path, leave it `false`.*
2. Review the pull request and merge it by the method your repository allows.
3. In GitHub, open **Actions** → **EcomSphere CD**, and select the run for the merge commit.
4. Expand each job and step, and compare with the table:

   | Step | Live-path result |
   |---|---|
   | Verify release | Green. 14 tests pass |
   | Demonstrate failed release gate | Skipped on a normal push |
   | Install Databricks CLI | Version 1.31.0 |
   | Authenticate | `Databricks identity verified` |
   | Validate | Bundle validation succeeds |
   | Deploy | Deployment succeeds |
   | Summary | Links to the two deployed jobs |

5. Optional: in Git Bash, list recent runs:

```bash
gh run list --workflow cd.yml --branch main --limit 5
```

**Expected (gate-only path):** Verify release succeeds. Deploy to Databricks CD lab is skipped because `CD_ENABLED` is `false`. A green run with a skipped deploy is not a deployed application.

<details>
<summary><b>What else runs on the push</b></summary>

The existing **EcomSphere CI** workflow also runs on the push to `main`. It is independent. CD does not wait for it, because the `verify` job inside `cd.yml` is the gate. Do not paste logs that contain credentials. Wait for this run to finish before Step 14. If sign-in or validation fails, do not claim a deployment, and use the Troubleshooting table.

</details>

### Step 13 — Check what was deployed (live path)

**Who:** you.  
**Starting state:** the CD run for the merge commit finished green, and its deploy step succeeded.  
**Why:** `bundle validate` only checks local files. `bundle summary` names the deployed resources, and `jobs get` shows what the workspace actually holds.

> [!NOTE]
> If someone pushed a later commit, use the full SHA from the successful CD run. A newer commit is not the deployed version.

1. In Git Bash, update `main`, set the variables, print the commit SHA, and show the deployed bundle:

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

**Expected:** both CD lab jobs, not your `dev` jobs.

2. In Databricks, open **Jobs & Pipelines** and search for `[s23-cd`.  
   *Use the link in the bundle summary if several jobs have similar names.*
3. Open the pipeline job and write down its job ID and the reset job's ID. Both IDs are in the page URL or in the bundle summary.
4. In Git Bash, enter the two IDs when asked, and print both jobs:

```bash
read -r -p "CD lab pipeline job ID: " PIPELINE_JOB_ID
read -r -p "CD lab reset job ID: " RESET_JOB_ID
databricks jobs get "$PIPELINE_JOB_ID" -p FREE -o json
databricks jobs get "$RESET_JOB_ID" -p FREE -o json
```

5. Compare the output with the table:

   | Field | Expected value |
   |---|---|
   | Pipeline job name | Starts with `[s23-cd ` |
   | `tags.release_sha` | The full SHA from the successful CD run |
   | `schedule.quartz_cron_expression` | `0 0/30 * * * ?` |
   | `schedule.timezone_id` | `Asia/Kolkata` |
   | `schedule.pause_status` | `PAUSED` |
   | `max_concurrent_runs` | 1 |
   | `queue.enabled` | true |
   | Notebook task `base_parameters.catalog` | `cl_ex_23` |
   | Notebook task `base_parameters.prefix` | `ecomsphere17_s23` |
   | Task graph | The four Session 21 tasks are present |
   | Reset job | No schedule, and the release SHA tag is present |

6. Do not select **Run now**.  
   *Deployment does not process data, and the 14 tests are local tests, not Spark tests.*

<details>
<summary><b>What the release SHA proves</b></summary>

The SHA tag ties the deployed job settings to the GitHub release. It is a traceability marker, not a cryptographic proof. It does not say that every table came from that release. Tables change only when a job runs.

</details>

### Step 14 — Block a deployment on purpose

**Who:** you.  
**Starting state:** `cd.yml` is on `main` and the first CD run has finished.  
**Why:** you see a failed check stop the deploy job. A real test failure behaves the same way, and you do not have to merge broken code.

> [!NOTE]
> The `demo_block_deploy` input fails the last verify step after the normal 14 tests pass. It is a made-up failure, not a business test.

1. In GitHub, open **Actions** → **EcomSphere CD** → **Run workflow**.
2. Select branch `main` and turn on `demo_block_deploy`.
3. Select **Run workflow**.  
   *Or run this in Git Bash. The workflow must already be on the default branch.*

```bash
gh workflow run cd.yml --ref main -f demo_block_deploy=true
gh run list --workflow cd.yml --branch main --limit 5
```

**Expected:** the normal tests pass. `Demonstrate failed release gate` exits with code 1. **Verify release** is red. **Deploy to Databricks CD lab** is skipped. The whole run fails. No sign-in or deploy step runs.

4. Live path only: in Databricks, open the CD lab pipeline job and its tags.

**Expected:** `release_sha` still holds the SHA of the merge commit you deployed. You do not need `bundle deploy` to recover.

### Step 15 — Run the gate again with a pass

**Who:** you.  
**Starting state:** the blocked run from Step 14 has finished and is red.  
**Why:** you see the same workflow pass when the gate is open, and you see that it updates the same two jobs.

> [!NOTE]
> This step repeats the successful path. Skip it if time is short. Never run two demonstrations at the same time.

1. Start a new manual run with `demo_block_deploy` off. In GitHub, use **Run workflow** with the box cleared, or run this in Git Bash:  
   *Rerunning the failed run would fail again, because it has the same input.*

```bash
gh workflow run cd.yml --ref main -f demo_block_deploy=false
```

**Expected:** 14 tests pass and the demo step is skipped. If `CD_ENABLED` is `true`, deploy runs again. If it is `false`, deploy is skipped by design.

2. Live path only: in Databricks, open **Jobs & Pipelines** and search for `[s23-cd`.

**Expected:** one pipeline job and one reset job, not duplicates. The `release_sha` tag is unchanged when the commit has not changed.

### Step 16 — Switch CD off and clean up

**Who:** you.  
**Starting state:** the workflow demonstrations have finished.  
**Why:** the next exercise should start with no automatic deployment and no credential left behind.

> [!CAUTION]
> If a token was ever exposed, revoke it at once, find out how it leaked, and replace it.

1. In GitHub, open **Settings** → **Secrets and variables** → **Actions** → **Variables**, and set `CD_ENABLED` to `false`.  
   *This stops future deployments. It does not cancel a deploy step that is already running, so wait for the current run to finish.*
2. Cancel a queued or running lab workflow only if you do not want it. Then check the state it left.
3. In Databricks, open **Jobs & Pipelines**, search for `[s23-cd`, and check both jobs. The pipeline schedule must read **PAUSED**, and the reset job has no schedule.  
   *Do not delete jobs or catalogs from earlier sessions.*
4. Live path only: in Databricks, open **Settings** → **Developer** → **Access tokens** → **Manage**, and revoke `session23-cd-lab`.
5. Live path only: in GitHub, open the **Secrets** tab and delete `DATABRICKS_TOKEN`.  
   *The next session sets up the deployment identity again. Keep the variables and the workflow.*

### Step 17 — Save the baseline ZIP

**Who:** you.  
**Starting state:** the pull request is merged and CD is off.  
**Why:** the ZIP is the starting point for the next session. It must come from a verified, merged commit.

> [!WARNING]
> If the pull request is not merged, do not archive the branch as the final baseline.

1. In Git Bash, update `main` and check that it is clean and passes the tests:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git log -1 --oneline
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** a clean tree, both files merged, and 14 tests pass.

2. Archive the commit and note its ID:

```bash
ZIP_DIR="/d/TG117/Projects/ecomsphere-baselines"
mkdir -p "$ZIP_DIR"
git archive --format=zip --output="$ZIP_DIR/Session_23_EcomSphere_Baseline.zip" HEAD
ls -lh "$ZIP_DIR/Session_23_EcomSphere_Baseline.zip"
git log -1 --oneline
```

3. Write down the commit ID next to the ZIP.  
   *The ZIP holds tracked code and configuration only. It has no Git history, no GitHub secrets or variables, no workspace data, and no deployed job state.*
4. Check that no credentials are tracked.
5. If you did not do the live deployment, label the ZIP "code and workflow checkpoint, live deployment pending".  
   *Do not call it a completed live release.*

---

## Troubleshooting

Restart from the step that failed.

| Symptom | What to check |
|---|---|
| Only 10 tests on `main` | Recover the Session 21 and 22 code with the Appendix. |
| **Run workflow** button is missing | The workflow must be on the default branch and have `workflow_dispatch`. Check the Actions permissions. |
| Deploy is skipped after green tests | Check `CD_ENABLED`, the branch, and the `needs` status. |
| 401 or 403 | Check the host, the token, and the identity and scopes. Do not bypass workspace policy. |
| Token creation is unavailable | Use the gate-only path, or a trial or paid workspace with a supported unattended sign-in. |
| CLI installation fails | Check the pinned action tag and the repository's Actions policies. |
| Identity check fails | The token belongs to a different user. Correct the host or the identity. Do not remove the check. |
| The bundle shows an old catalog or tags | Check the target and the deploying identity. Use the actual job ID and the SHA of the successful run. |
| Deploy fails after partial updates | Inspect the bundle and job state. A failed deploy is not rolled back. Fix the error and rerun the same revision if it is still current. |
| Wrong job or duplicate names | Check the root path, target, workspace, and identity. Do not delete a deployment you do not recognize. |
| A job runs unexpectedly | Pause the right schedule, look for active runs, and cancel only unwanted lab runs. |

## Check your understanding

1. A pull request passes CI and is merged, but the CD verification job fails. Which revision was tested, and what happens to deployment?
2. The release SHA is correct, but the Gold tables still hold yesterday's data. Is the deployment broken? Explain.
3. Two changes reach `main` quickly while the first deployment is running. Which two controls stop the deployments from overlapping, and why is Databricks job concurrency different?

<details>
<summary><b>Check your answers after you try</b></summary>

1. CD tests the merged revision that its own run belongs to. The `needs` dependency and the success condition block the deployment.
2. Not necessarily. Deployment changes code and job settings. It does not run the paused pipeline or refresh business data.
3. The GitHub `concurrency` group and the bundle deployment lock protect deployments. `max_concurrent_runs` limits the runs of a Databricks job, not the release workflows.

</details>

## FAQ

<details>
<summary><b>Is this continuous delivery or continuous deployment?</b></summary>

When it is on, a reviewed change on `main` deploys to the CD lab automatically. That is continuous deployment to this target. A process that keeps releases ready and needs a separate deployment approval is continuous delivery. Approving a pull request is not a deployment approval.

</details>

<details>
<summary><b>Why keep CI if CD runs the tests too?</b></summary>

CI checks a proposed change before the merge. CD checks the merged revision right before it deploys. Repeating cheap checks is deliberate here. A reusable workflow can reduce the duplication later.

</details>

<details>
<summary><b>Why not deploy straight from a pull request?</b></summary>

A pull request can hold code nobody has reviewed. You deploy from `main`, which holds reviewed code, and that keeps the credential away from the pull request checks. Repository write permissions and rules still matter.

</details>

<details>
<summary><b>Does GitHub use my Databricks login?</b></summary>

No. A hosted runner is a separate machine. It needs its own authorized, unattended credential. `FREE` is a profile name on your laptop, not an identity you can carry.

</details>

<details>
<summary><b>Why use a PAT if OAuth is better?</b></summary>

A PAT is a short-lived lab option, only for a workspace that allows it. For teams, use a dedicated service principal with workload identity federation or M2M OAuth. Never use a personal production credential.

</details>

<details>
<summary><b>Is a GitHub secret a Databricks permission?</b></summary>

No. GitHub stores the credential. Databricks still signs in the caller and checks its workspace and object permissions. A secret's name is not a role.

</details>

<details>
<summary><b>What if the tests pass but bundle validation fails?</b></summary>

The deploy step stops before `bundle deploy`, because the shell stops on a non-zero exit. The verify job can be green while the deploy job fails.

</details>

<details>
<summary><b>Does a successful deployment run the pipeline?</b></summary>

No. Deployment changes definitions and code. A job runs through **Run now**, a run command, or a trigger. Your schedule stays paused.

</details>

<details>
<summary><b>Does the release SHA mean every table comes from that release?</b></summary>

No. It records the code revision of the deployed job settings. Table contents come from runs, and they may come from earlier runs.

</details>

<details>
<summary><b>Why add a target when I already have `dev`?</b></summary>

To avoid replacing your earlier lab jobs. The target name is part of the bundle's state path. It is a separate deployment, not a separate security boundary or a second workspace.

</details>

<details>
<summary><b>Does GitHub concurrency replace `max_concurrent_runs: 1`?</b></summary>

No. GitHub concurrency controls deployment workflows. Databricks job concurrency controls data-processing runs. The bundle deployment lock is a third safeguard, against two deployment operations at once.

</details>

<details>
<summary><b>Does every commit deploy, in order?</b></summary>

No. With the default GitHub behavior, a pending run can replace an older pending run. The goal today is to deploy the latest reviewed revision. A process that needs every revision needs a different queue or promotion design.

</details>

<details>
<summary><b>Can I edit the deployed job in the workspace?</b></summary>

You can if you have permission, but the job then differs from the bundle in Git, and the next deploy may overwrite your edit. Change the YAML through the reviewed workflow instead.

</details>

<details>
<summary><b>What if a deployment is defective?</b></summary>

Turn off automatic deployment, inspect the deployed state, and go back to a known-good release through a controlled rollback. A code rollback does not undo Delta data or watermarks. Rollback has its own session later.

</details>

---

## Appendix — Recover the Session 21 and 22 code

**Skip this appendix if Step 1 already shows 14 tests and the paused schedule.** Use it only when that code is missing from your checkout.

> [!IMPORTANT]
> Look for your own work first. Run `git branch -avv`, `git stash list`, and `gh pr list --state open`, and look at your saved baseline ZIP. If the work is on a local branch, review it, run the tests, and finish its pull request. If it is in a stash, run `git stash show -u --stat <stash-ref>` (replace the placeholder), apply it on a recovery branch with `git stash apply` and not `pop`, and check conflicts first. Never apply a stash onto a half-updated application.

The blocks below restore the published Session 21 code and the Session 22 schedule. They are the original update blocks, not a new design. Use them only if your checkout is the exact Session 20 application with 10 passing tests. If Session 21 is already correct, use only Recovery 8, on a clean recovery branch.

### Recovery 1 — Confirm the Session 20 code and create a recovery branch

**Who:** you.  
**Starting state:** a clean working tree whose application code matches the Session 20 merge (`6280212` in the reference repository). Documentation-only commits are fine.  
**Why:** the recovery blocks change files by exact text. They only work on the Session 20 code.

> [!WARNING]
> Run each recovery block once, in order, and stop at the first failure. If a block says a file already exists, inspect it before you go on.

1. In Git Bash, update `main` and compare the application files with the Session 20 merge:

```bash
git switch main && git pull --ff-only origin main
git status -sb
git diff --stat 6280212 HEAD -- notebooks resources tests config databricks.yml .github/workflows
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** no application diff, exactly 10 tests, and `OK`. If your history differs, check the actual application files and do not reset your repository to the reference hash. If you see a partial change or an unexpected diff, stop and sort it out first.

2. Create the recovery branch:

```bash
git switch -c recover-sessions21-22
```

### Recovery 2 — Create the runtime functions

**Who:** you.  
**Starting state:** on `recover-sessions21-22`, and `notebooks/ecomsphere/runtime.py` does not exist.  
**Why:** the new job tasks call these functions to select datasets, validate them, publish the reject count, and print the report.

1. In Git Bash, run the command. It creates `notebooks/ecomsphere/runtime.py` and stops if the file exists:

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

**Expected:** the new file `notebooks/ecomsphere/runtime.py`.

### Recovery 3 — Create the runtime notebook

**Who:** you.  
**Starting state:** `notebooks/runtime_task.py` does not exist.  
**Why:** the job tasks open one small notebook, which routes to the right function with the same deployed modules as the pipeline.

1. In Git Bash, run the command. It creates `notebooks/runtime_task.py` and stops if the file exists:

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

**Expected:** the new file `notebooks/runtime_task.py`.

### Recovery 4 — Create the four runtime tests

**Who:** you.  
**Starting state:** `tests/test_runtime.py` does not exist.  
**Why:** the tests check the routing and the task values without Spark, and take the suite from 10 to 14 tests.

1. In Git Bash, run the command. It creates `tests/test_runtime.py` and stops if the file exists:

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

**Expected:** the new file `tests/test_runtime.py`.

### Recovery 5 — Update the dispatcher

**Who:** you.  
**Starting state:** `notebooks/task.py` has no `parse_batch` import.  
**Why:** a bad batch number must fail before any table is written, and Silver must publish the reject count only after it succeeds.

1. In Git Bash, run the script. It edits `notebooks/task.py` by exact text, checks that the result compiles, and stops if the file differs from the baseline:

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

### Recovery 6 — Update the job graph

**Who:** you.  
**Starting state:** `resources/jobs.yml` has no `select_datasets` task.  
**Why:** the job graph adds the dataset selection, the validation loop, and the reject report, and keeps the existing reconciliation task.

1. In Git Bash, run the script. It edits `resources/jobs.yml` by exact text and stops if the file differs from the baseline:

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

### Recovery 7 — Verify the Session 21 code

**Who:** you.  
**Starting state:** Recovery 2 to 6 are done.  
**Why:** this proves the restored code compiles and passes before you add the schedule.

1. In Git Bash, compile the code, run the tests, and list the changes:

```bash
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
git status --short
```

**Expected:** 14 tests and `OK`. The five Session 21 files are added or modified. If you restore both sessions, go on to Recovery 8. If Session 21 was already present and only the schedule is missing, start Recovery 8 from a clean, updated `main` on a new `recover-sessions21-22` branch.

### Recovery 8 — Restore the paused Session 22 schedule

**Who:** you.  
**Starting state:** 14 tests pass and the four dynamic tasks exist.  
**Why:** the pipeline job needs its 30-minute schedule, paused, because the source batches are simulated.

> [!NOTE]
> If the schedule already exists and is correct, skip this step.

1. In Git Bash, run the script. It adds the paused schedule and keeps every task definition:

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

2. In Git Bash, run the tests and check the schedule:

```bash
python -X utf8 -m unittest discover -s tests -v
git diff --check
git status --short
grep -A 3 '^      schedule:' resources/jobs.yml
```

**Expected:** 14 tests and `OK`, and a schedule block with `pause_status: PAUSED`.

### Recovery 9 — Commit and open the recovery pull request

**Who:** you.  
**Starting state:** the changes are in your working tree on `recover-sessions21-22`.  
**Why:** a reviewed pull request puts the restored code on `main` the same way as any other change.

1. Review the actual changes. If both sessions were missing, stage the five files below. If only the schedule was missing, staging the unchanged Session 21 files is harmless, and only `resources/jobs.yml` should show in the staged diff.
2. In Git Bash, stage the files, commit, and push:

```bash
git add notebooks/task.py resources/jobs.yml notebooks/ecomsphere/runtime.py \
  notebooks/runtime_task.py tests/test_runtime.py
git diff --cached --stat
git commit -m "Restore completed Session 21 and 22 application baseline"
git push -u origin recover-sessions21-22
```

3. In Git Bash, create the pull request:

```bash
gh pr create --base main --head recover-sessions21-22 \
  --title "Restore completed Session 21/22 baseline" \
  --body "Restore dynamic task execution and paused schedule from delivered lessons."
gh pr view --web
```

4. Wait for CI, then review and merge the pull request by the method your repository allows.
5. Go back to Step 1 and check for 14 tests and the paused schedule.  
   *Recovery restores source code. It does not restore workspace state and is not a new live Databricks test. Do not claim an older Session 21 checkpoint from a combined recovery commit.*

---

## Next: service-principal sign-in

<details>
<summary><b>What changes with OAuth M2M and workload identity federation</b></summary>

The main lesson uses a short-lived PAT, only on a workspace that allows it. A team setup needs an administrator and is not a second hands-on task today.

| PAT path | OAuth M2M | Workload identity federation |
|---|---|---|
| `DATABRICKS_AUTH_TYPE: pat` | `DATABRICKS_AUTH_TYPE: oauth-m2m` | `DATABRICKS_AUTH_TYPE: github-oidc` |
| `DATABRICKS_HOST` | `DATABRICKS_HOST` | `DATABRICKS_HOST` |
| `DATABRICKS_TOKEN` secret | `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` | `DATABRICKS_CLIENT_ID` and an authorized federation policy |
| The credential has a fixed expiry | The CLI gets OAuth access tokens with the client credential | The CLI exchanges GitHub's OIDC identity for Databricks OAuth credentials |

For federation, an administrator creates the service principal, gives it workspace access and the permissions it needs, and sets a policy tied to the right repository and ref or workflow identity. The workflow also needs `id-token: write` for the OIDC exchange, besides reading the repository. Free Edition lacks the account-level administration for this.

Do not grant these permissions or copy secrets into a workflow unless the matching identity exists. When you switch from a personal identity to a service principal, plan the bundle root path and the job permissions and run identity again, because a different user can give a different deployment state path. Replace the `CD_EXPECTED_USER` check with a check for the service principal. Do not remove it. Environment promotion and production governance come in later sessions.

</details>

## References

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
