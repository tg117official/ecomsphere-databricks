# Session 23 — Continuous deployment with GitHub Actions

**60 minutes · GitHub Actions, GitHub CLI, Databricks CLI, Databricks bundle**

## Today at a glance

**The problem**

- GitHub already tests your pull requests, but a person still deploys by hand after the merge.
- Nothing records which revision is deployed, and untested code can reach the workspace.

**What you build**

- A GitHub workflow, `s23-cd.yml`, that tests the merged code, validates the bundle, and deploys it.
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
| `.github/workflows/s23-cd.yml` | A new GitHub workflow | Tests a merged revision and deploys exactly that revision |
| `cd_lab` in `databricks.yml` | A new bundle target | Keeps today's jobs apart from the `dev` jobs |
| `release_sha` in `databricks.yml` | A new bundle variable | Tags each deployed job with the Git commit |
| Repository variables and secret | Settings in GitHub | Give the runner the workspace host, expected user, catalog, prefix, and token |
| Catalog `cl_ex_23` | A Unity Catalog catalog | Gives the `cd_lab` target a catalog that belongs to this lesson |

| Term | What it means |
|---|---|
| **Continuous Integration (CI)** | Automatically check each code change. The `verify` job in `.github/workflows/ci.yml` does this. |
| **Continuous delivery** | Keep every tested change ready to release. A person may still approve the deployment. |
| **Continuous Deployment (CD)** | Automatically deploy a change after its checks pass. `.github/workflows/s23-cd.yml` does this today. |
| **Runner** | The machine that runs a workflow job. Here it is `runs-on: ubuntu-latest`. |
| **Workflow trigger** | The event that starts a workflow: `on: push` and `workflow_dispatch`. |
| **Secret** | A sensitive value, such as a token. GitHub → **Settings** → **Secrets and variables** → **Actions**. |
| **Variable** | An ordinary setting, such as the catalog name. Same page, **Variables** tab. |
| **Deployment gate** | A check that must pass before deployment. In `s23-cd.yml` it is `needs: verify` plus the `if` line. |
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

- Two files change: `s23-cd-github-actions/code/databricks.yml` (edited) and `.github/workflows/s23-cd.yml` (new).
- You work in a new folder, `s23-cd-github-actions/code`, copied from `s22-scheduling/code`, on your own branch.
- `resources/jobs.yml`, the notebooks, the tests, and `.github/workflows/ci.yml` stay as they are.
- You deploy with a GitHub workflow instead of your laptop.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | An isolated learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. Free Edition has no account-level federation setup. | Your Databricks account |
| Tools | Git Bash, Python, GitHub CLI (`gh`), Databricks CLI, and the CLI profile `FREE` for your workspace. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| Repository | Two repositories. The course repository, `tg117official/ecomsphere-databricks`, is read-only for you: you clone it once and `git pull` for updates. Your own empty GitHub repository, added as the remote `mine`, is where you push, add secrets, run workflows, and merge. | Step 1 |
| Actions | GitHub Actions is on and has runner quota. | Repository → **Actions** |
| Code | The folder `s22-scheduling/code` in the course repository: 14 tests, four dynamic tasks, a paused schedule | Step 1 |
| Credential | Live path: a short-lived Databricks token for your lab identity, allowed to deploy jobs and workspace files. Gate-only path: none. | Step 4 |
| Data | No real business data and no production credentials | — |

| Path | When you use it | What it proves |
|---|---|---|
| **Live path** | You have an authorized token | A real deployment to `cd_lab`, checked in Step 13 |
| **Gate-only path** | You have no authorized token | A real GitHub run in which verify passes and deploy is skipped. It proves the gate. It is not a deployment. |

---

## Before class

### Step 1 — Get the course code and start your branch

**Who:** you.  
**Starting state:** the course repository has the folder `s22-scheduling/code`. You have no clone yet, or you have one at `/d/TG117/Projects/ecomsphere-databricks`.  
**Why:** you start Session 23 from a full copy of the Session 22 code, on your own branch and in your own repository, so your changes never clash with the course repository.

> [!WARNING]
> If you have local changes, do not switch branches or discard them. Commit or stash them first. Work only on your own branch, never on `main`.

> [!NOTE]
> The course repository is read-only for you. You push only to your own private repository, `mine`. Private repositories use your account's monthly Actions minutes. This lesson needs only a few.

1. First time only: open Git Bash and clone the course repository.

```bash
cd /d/TG117/Projects
git clone https://github.com/tg117official/ecomsphere-databricks.git
```

2. Update `main` and check that the Session 22 folder is there:

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
git switch main
git pull
ls -d s22-scheduling/code
```

**Expected:** a clean working tree and the line `s22-scheduling/code`.

3. Create your branch and copy the Session 22 code into a new Session 23 folder:  
   *The folder `s23-cd-github-actions` already holds the lesson document. The command stops with a message if `s23-cd-github-actions/code` exists, because the trainer has then published the finished code.*

```bash
git switch -c session23-continuous-deployment
mkdir -p s23-cd-github-actions
[ -e s23-cd-github-actions/code ] && echo "s23-cd-github-actions/code already exists: stop and ask the trainer" || cp -r s22-scheduling/code s23-cd-github-actions/code
```

4. Commit the copy, so later changes show only what you edit:

```bash
git add s23-cd-github-actions
git commit -m "Start Session 23 from s22-scheduling/code"
git log -1 --oneline
```

**Expected:** the last line reads `... Start Session 23 from s22-scheduling/code`.

5. In GitHub, create your own private repository:
   1. Select **+** (top right) → **New repository**.
   2. Enter the name `ecomsphere-databricks`.
   3. Select **Private**.
   4. Leave **Add a README file**, **.gitignore**, and **license** off.
   5. Select **Create repository**.

   *An empty private repository takes your first push without a clash, and only you can see it.*
6. In Git Bash, add it as the remote `mine`. Run `git remote add mine https://github.com/<your-user>/ecomsphere-databricks.git`, and replace the placeholder first.
7. In Git Bash, run `gh repo set-default <your-user>/ecomsphere-databricks`, with your user name in place of the placeholder.  
   *Later `gh` commands, such as `gh pr create`, then use your repository and not the course repository.*
8. Check that your token may push workflow files, then push `main` to your repository:  
   *If `gh auth status` does not list `workflow` among the token scopes, run `gh auth refresh -s workflow` first.*

```bash
gh auth status
git push mine main
```

**Expected:** your repository on GitHub shows the session folders and the file `.github/workflows/s19-ci.yml`.

### Step 2 — Check the baseline

**Who:** you.  
**Starting state:** you are on `session23-continuous-deployment`, and `s23-cd-github-actions/code` is a copy of `s22-scheduling/code`.  
**Why:** a complete baseline has 14 tests and a paused schedule. If anything is missing, you find out before you change a file.

1. In Git Bash, go to the code folder, run the tests, and check the Session 21 tasks and the schedule:

```bash
cd /d/TG117/Projects/ecomsphere-databricks/s23-cd-github-actions/code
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

2. If you see fewer than 14 tests or no schedule, check that `s23-cd-github-actions/code` is a full copy of `s22-scheduling/code`. If it is not, use **Start again**.  
   *Never lower the expected test count to keep going.*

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
**Starting state:** you are on `session23-continuous-deployment`, with Git Bash in `s23-cd-github-actions/code`. `databricks.yml` has the `dev` target and no `cd_lab` target.  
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
**Starting state:** `.github/workflows/s19-ci.yml` runs the unit tests of every session folder. There is no deployment workflow.  
**Why:** the CD workflow tests the merged revision again, then deploys exactly that revision, so no untested code reaches the workspace.

> [!WARNING]
> The command below does not overwrite an existing `s23-cd.yml`. If the file exists, it prints a message. Inspect that file instead.

1. In Git Bash, go to the repository root with `cd /d/TG117/Projects/ecomsphere-databricks`, then run the command. It creates `.github/workflows/s23-cd.yml` with two jobs:
   - `verify` checks out the code, compiles it, runs the 14 tests, and can fail on purpose.
   - `deploy` waits for `verify`, installs the Databricks CLI, signs in, validates the bundle, deploys it, and prints a summary.

```bash
if [ -e .github/workflows/s23-cd.yml ]; then
  echo "s23-cd.yml exists; inspect it instead of overwriting"
else
mkdir -p .github/workflows
cat > .github/workflows/s23-cd.yml <<'YAML'
name: S23 CD

on:
  push:
    branches: [main]
    paths: ['s23-cd-github-actions/code/**', '.github/workflows/s23-cd.yml']
  workflow_dispatch:
    inputs:
      demo_block_deploy:
        description: 'Demonstrate a failed release gate (no deployment)'
        type: boolean
        default: false

permissions:
  contents: read

concurrency:
  group: s23-cd-lab
  cancel-in-progress: false

jobs:
  verify:
    name: Verify release
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    timeout-minutes: 10
    defaults:
      run:
        working-directory: s23-cd-github-actions/code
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
    defaults:
      run:
        working-directory: s23-cd-github-actions/code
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

**Expected:** a new file `.github/workflows/s23-cd.yml`.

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
**Starting state:** `.github/workflows/s23-cd.yml` exists and has not been run.  
**Why:** the deployment gate and the credential rules sit in a handful of lines, so you should know where they are before GitHub runs them.

> [!IMPORTANT]
> `CD_ENABLED` is an operational switch, not a security boundary. A trusted writer who can change workflows can reach repository secrets. Protect `main`, require review and required checks where your repository plan supports them, and limit who can write. Never give deployment credentials to code from forks or pull requests.

1. Open `.github/workflows/s23-cd.yml`.
2. Find each key below and read the line:

   | Code | What it does |
   |---|---|
   | `push: branches: [main]` | A merge or other push to `main` starts CD. |
   | `paths: ['s23-cd-github-actions/code/**', ...]` | Only a change in `s23-cd-github-actions/code` or in this workflow file starts CD. |
   | `working-directory: s23-cd-github-actions/code` | Every command runs inside the session folder. |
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
**Starting state:** `s23-cd-github-actions/code/databricks.yml` is edited and `.github/workflows/s23-cd.yml` is new. Both are uncommitted.  
**Why:** you catch mistakes on your laptop before GitHub runs the workflow with a credential.

> [!WARNING]
> Validate only. Do not deploy from your laptop, and never use `--force` or `--force-lock` to get past a problem.

1. In Git Bash, go to `s23-cd-github-actions/code` with `cd /d/TG117/Projects/ecomsphere-databricks/s23-cd-github-actions/code`, then run the local checks:

```bash
git status --short
git diff --check
git diff -- databricks.yml
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** `git status` shows ` M databricks.yml` and `?? ../../.github/workflows/s23-cd.yml`, and 14 tests pass. `resources/jobs.yml`, the existing CI workflow, the notebooks, and the tests are unchanged.

2. Open `.github/workflows/s23-cd.yml` and read it before you stage it.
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
**Starting state:** two files are changed locally, and local checks pass. Git Bash is in `s23-cd-github-actions/code`.  
**Why:** the pull request lets CI and a reviewer check the change before it reaches `main`, where CD starts.

1. In Git Bash, stage the two files, check them, commit, and push the branch:

```bash
git add databricks.yml ../../.github/workflows/s23-cd.yml
git diff --cached --check
git diff --cached --stat
git commit -m "Session 23: Automate isolated Databricks deployment"
git push -u mine session23-continuous-deployment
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
3. In GitHub, open **Actions** → **S23 CD**, and select the run for the merge commit.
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
gh run list --workflow s23-cd.yml --branch main --limit 5
```

**Expected (gate-only path):** Verify release succeeds. Deploy to Databricks CD lab is skipped because `CD_ENABLED` is `false`. A green run with a skipped deploy is not a deployed application.

<details>
<summary><b>What else runs on the push</b></summary>

The existing **EcomSphere CI** workflow also runs on the push to `main`. It is independent. CD does not wait for it, because the `verify` job inside `s23-cd.yml` is the gate. Do not paste logs that contain credentials. Wait for this run to finish before Step 14. If sign-in or validation fails, do not claim a deployment, and use the Troubleshooting table.

</details>

### Step 13 — Check what was deployed (live path)

**Who:** you.  
**Starting state:** the CD run for the merge commit finished green, and its deploy step succeeded.  
**Why:** `bundle validate` only checks local files. `bundle summary` names the deployed resources, and `jobs get` shows what the workspace actually holds.

> [!NOTE]
> If someone pushed a later commit, use the full SHA from the successful CD run. A newer commit is not the deployed version.

1. In Git Bash, update `main`, set the variables, print the commit SHA, and show the deployed bundle:

```bash
git fetch mine
git switch --detach mine/main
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
**Starting state:** `s23-cd.yml` is on `main` and the first CD run has finished.  
**Why:** you see a failed check stop the deploy job. A real test failure behaves the same way, and you do not have to merge broken code.

> [!NOTE]
> The `demo_block_deploy` input fails the last verify step after the normal 14 tests pass. It is a made-up failure, not a business test.

1. In GitHub, open **Actions** → **S23 CD** → **Run workflow**.
2. Select branch `main` and turn on `demo_block_deploy`.
3. Select **Run workflow**.  
   *Or run this in Git Bash. The workflow must already be on the default branch.*

```bash
gh workflow run s23-cd.yml --ref main -f demo_block_deploy=true
gh run list --workflow s23-cd.yml --branch main --limit 5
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
gh workflow run s23-cd.yml --ref main -f demo_block_deploy=false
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

### Step 17 — Check the merged result and return to main

**Who:** you.  
**Starting state:** the pull request is merged in your repository, and CD is off.  
**Why:** you confirm that your repository holds the finished work. Then you return to `main`, which only follows the course repository.

> [!WARNING]
> Do not merge your work into your local `main`. Your local `main` follows the course repository, and a merge there would clash with the trainer's next update.

1. In Git Bash, go to the code folder of your merged work and run the tests:

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git fetch mine
git switch --detach mine/main
git log -1 --oneline
cd s23-cd-github-actions/code
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** the last commit is your merged pull request, and 14 tests pass.

2. Return to `main` and get the trainer's updates:

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git switch main
git pull
git status -sb
```

**Expected:** a clean `main`. When the trainer publishes `s23-cd-github-actions/code`, `git pull` brings it in. Your own work stays on `session23-continuous-deployment` and in your repository.

3. Check that no credentials are in your repository.
4. If you did not do the live deployment, note "live deployment pending" for yourself.  
   *Do not call it a completed live release.*

---

## Troubleshooting

Restart from the step that failed.

| Symptom | What to check |
|---|---|
| Fewer than 14 tests | `s23-cd-github-actions/code` is not a full copy of `s22-scheduling/code`. Use **Start again** below. |
| `git push` is refused for a workflow file | Your token lacks the `workflow` scope. Run `gh auth refresh -s workflow`, then push again. |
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

## Start again

Use this if your code does not match the baseline, or if a step left your branch in a bad state.

1. Commit or stash your changes.  
   *Never discard work you have not looked at.*
2. In Git Bash, update `main` with `git switch main` and `git pull`.
3. Create a new branch with `git switch -c session23-retry`.
4. Copy the Session 22 code again with `mkdir -p s23-cd-github-actions` and `cp -r s22-scheduling/code s23-cd-github-actions/code`, then commit the copy.
5. Go back to Step 2 and check for 14 tests and the paused schedule.

<details>
<summary><b>Why there are no recovery scripts</b></summary>

The folder `s22-scheduling/code` holds the Session 21 code and the Session 22 schedule. Copying it gives you the same files as everyone else, so you do not rebuild earlier sessions from instructions.

</details>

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
