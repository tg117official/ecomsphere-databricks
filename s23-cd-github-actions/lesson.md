# Session 23 — Continuous deployment with GitHub Actions

**60 minutes · GitHub Actions, GitHub CLI, Databricks CLI, Databricks bundle**

## Today at a glance

**The problem**

- Since Session 17 you deploy the EcomSphere bundle by hand from Git Bash. That depends on one person and one laptop.
- Nothing records which revision is deployed, and untested code can reach the workspace.

**What you build**

- A private working repository for this session, with a copy of the Session 22 code.
- A GitHub workflow that tests the code, signs in to Databricks, validates the bundle, and deploys it to an isolated `cd_lab` target.

**What you will see**

| Run | What happens | Result |
|---|---|---|
| Connection check | The runner signs in to Databricks and deploys nothing | `Databricks identity verified` |
| Pull request | The 14 tests run. Deploy is skipped | Green check, no deployment |
| Merge to `main` | Tests pass, then the bundle deploys | Both jobs carry a `release_sha` tag equal to the run's commit |
| Manual run, `demo_block_deploy` on | The last verify step fails on purpose | Verify is red. Deploy is skipped |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. Deploy by hand.** What you have done so far. | You run `databricks bundle deploy` from your laptop. | Nothing stops untested code. Nothing records the revision. |
| **2. Test first, then deploy by hand.** Session 19. | CI checks the pull request. You deploy yourself after the merge. | Deployment waits for a person. The deployed version is a guess. |
| **3. Deploy automatically after the tests pass.** Steps 7–18. | GitHub tests the merged revision, deploys it, and tags it with the SHA. | It uses a personal token. A service principal and Dev-to-Test promotion come later. |

| Time | What you do | Section |
|---|---|---|
| Before class | Copy the baseline, create your repository, create a token | [Steps 1–6](#before-class) |
| 0–6 min | Understand the problem | [Part A](#part-a--understand-the-problem) |
| 6–16 min | Connect GitHub to Databricks | [Part B](#part-b--connect-github-to-databricks) |
| 16–26 min | Add the `cd_lab` target | [Part C](#part-c--add-the-cd_lab-target) |
| 26–44 min | Build the workflow, merge, and deploy | [Part D](#part-d--build-the-workflow-and-deploy) |
| 44–56 min | Check the SHA and block a deployment | [Step 17](#step-17--check-the-deployed-release-sha) |
| 56–60 min | Clean up and look ahead | [Part E](#part-e--what-changed-and-what-comes-next) |

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s22-scheduling/code/            existing: the source of your copy

Your working folder and private repository: /d/TG117/Work/s23-cd
├── .github/workflows/
│   ├── s23-cd-connect.yml          NEW (Step 7)
│   └── s23-cd.yml                  NEW (Steps 12–14)
└── code/                           NEW: a copy of s22-scheduling/code
    ├── databricks.yml              MODIFIED (Step 9): release_sha and cd_lab
    ├── resources/jobs.yml          existing
    ├── notebooks/                  existing
    └── tests/                      existing (14 tests)
```

Two files change in your copy: `code/databricks.yml` is edited, and the workflows are new. Everything else stays as it is.

| Object | What it is | Why it exists |
|---|---|---|
| `tg117-s23-cd` | A private GitHub repository created for this session | Holds the workflows, the secret, and the runs, apart from the course repository |
| `s23-cd-connect.yml` | A manual GitHub workflow | Proves the runner can sign in, before any deployment |
| `s23-cd.yml` | The CD workflow | Tests, validates, deploys, and records the revision |
| `cd_lab` in `databricks.yml` | A new bundle target | Keeps today's jobs apart from your `dev` jobs |
| `release_sha` in `databricks.yml` | A new bundle variable | Tags each deployed job with the Git commit |

| Term | What it means |
|---|---|
| **Continuous Integration (CI)** | Automatically check each code change. |
| **Continuous delivery** | Keep every tested change ready to release. A person still approves the deployment. |
| **Continuous Deployment (CD)** | Automatically deploy a change after its checks pass. |
| **Runner** | The machine that runs a workflow job. Here it is `runs-on: ubuntu-latest`. |
| **Secret** | A sensitive value, such as a token. GitHub hides it in logs. |
| **Variable** | An ordinary setting, such as the workspace host. GitHub shows it. |
| **Deployment gate** | A check that must pass before deployment. Here it is `needs: verify` plus the `if` line. |
| **Release SHA** | The Git commit of the release. The job tag `release_sha` stores it. |

A GitHub workflow is not a Databricks job. GitHub Actions runs the deployment commands. Databricks runs a job only when someone starts it. Nothing today starts a job, and the EcomSphere schedule stays **PAUSED**. Today does not change ingestion, transformations, watermarks, reconciliation, or the quality rules.

<details>
<summary><b>If you took Session 22: what changes</b></summary>

- You no longer add a second remote to your clone of the course repository. You copy the code into a separate folder and give that folder its own private repository.
- The course clone stays read-only. You only run `git pull` there.
- One new folder and one new repository for each session keeps your work apart from the trainer's updates.
- `resources/jobs.yml`, the notebooks, and the tests stay as they are. `databricks.yml` gains one variable and one target.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | An isolated learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Tools | Git Bash, Python 3.10 or newer, GitHub CLI (`gh`), Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| Course clone | `/d/TG117/Projects/ecomsphere-databricks`, with the folder `s22-scheduling/code` | Step 1 |
| Credential | Live path: a short-lived Databricks token for your lab identity. Gate-only path: none. | Step 5 |
| Data | No real business data. The job is deployed and never started. | — |

| Path | When you use it | What it proves |
|---|---|---|
| **Live path** | You have an authorized token | A real deployment to `cd_lab`, checked in Step 17 |
| **Gate-only path** | You have no authorized token | A real GitHub run in which verify passes and deploy is skipped. It proves the gate. It is not a deployment. Skip Steps 8 (items 2–3) and 17. |

---

## Before class

### Step 1 — Update the course clone

**Who:** you.  
**Starting state:** you have a clone of the course repository at `/d/TG117/Projects/ecomsphere-databricks`, or no clone yet.  
**Why:** the clone is the source of your copy, so it should hold the trainer's latest code.

> [!WARNING]
> Never use `git reset`, `git clean`, or `--force` to make an update work. If a command below stops, stop too and ask the trainer.

1. First time only: in Git Bash, clone the course repository.

```bash
cd /d/TG117/Projects
git clone https://github.com/tg117official/ecomsphere-databricks.git
```

2. Look for unfinished work in the clone:

```bash
cd /d/TG117/Projects/ecomsphere-databricks
git status -sb
```

**Expected:** one line, such as `## main...origin/main`. If other lines follow, commit them on their own branch or run `git stash push -m "before-s23"` first.

3. Update `main` without a merge commit and check the source folder:

```bash
git switch main
git fetch origin
git merge --ff-only origin/main
ls -d s22-scheduling/code
```

**Expected:** `Already up to date.` or a fast-forward, and the line `s22-scheduling/code`. If you read `Not possible to fast-forward`, your local `main` has commits of its own. Stop and ask the trainer.

### Step 2 — Copy the baseline into a working folder

**Who:** you.  
**Starting state:** the course clone is up to date. `/d/TG117/Work/s23-cd` does not exist, or exists and is empty.  
**Why:** a separate folder with its own repository means nothing you do today can clash with the course repository.

> [!WARNING]
> Do not create the working folder inside the course clone. The command stops if `code` already exists, so a repeat never overwrites your work.

1. In Git Bash, create the folder and make it a Git repository:

```bash
mkdir -p /d/TG117/Work/s23-cd
cd /d/TG117/Work/s23-cd
git init -b main
```

**Expected:** `Initialized empty Git repository` or `Reinitialized existing Git repository`.

2. Copy the Session 22 code into `code`:

```bash
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s22-scheduling/code code
ls code
```

**Expected:** the names `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

### Step 3 — Check the baseline

**Who:** you.  
**Starting state:** `/d/TG117/Work/s23-cd/code` is a copy of `s22-scheduling/code`.  
**Why:** a complete baseline has 14 tests, a paused schedule, and no `cd_lab` target. If anything is missing, you find out before you change a file.

1. In Git Bash, run the tests and check the schedule and the targets:

```bash
cd /d/TG117/Work/s23-cd/code
python -X utf8 -m unittest discover -s tests -v
grep -A 3 '^      schedule:' resources/jobs.yml
grep -c 'cd_lab' databricks.yml
```

**Expected:** 14 tests and `OK`. The schedule block reads:

```yaml
      schedule:
        quartz_cron_expression: "0 0/30 * * * ?"
        timezone_id: Asia/Kolkata
        pause_status: PAUSED
```

The last command prints `0`: there is no `cd_lab` target yet.

2. If you see fewer than 14 tests, delete nothing. Compare `code` with `s22-scheduling/code` and use **Start again**.  
   *Never lower the expected test count to keep going.*

### Step 4 — Create your private repository

**Who:** you.  
**Starting state:** `/d/TG117/Work/s23-cd` holds `code` and has no commit and no remote.  
**Why:** workflows, secrets, and runs live in a repository you own. One command creates it and uploads your first commit.

> [!NOTE]
> A private repository uses your account's monthly Actions minutes. This lesson needs only a few.

1. In Git Bash, check that Git knows your name and email:

```bash
git config user.name
git config user.email
```

**Expected:** two lines. If one is empty, run `git config --global user.name "<your name>"` or `git config --global user.email "<your email>"` with your own values.

2. Commit the copy:  
   *Later changes then show only what you edit.*

```bash
cd /d/TG117/Work/s23-cd
git add code
git commit -m "Start Session 23 from s22-scheduling/code"
git log -1 --oneline
```

**Expected:** the last line reads `... Start Session 23 from s22-scheduling/code`.

3. Check that your GitHub token may push workflow files:

```bash
gh auth status
```

**Expected:** the token scopes include `workflow`. If not, run `gh auth refresh -s workflow` and check again.

4. Create the private repository, add it as `origin`, and push:  
   *Run it from the working folder, so `gh` uses it and not the course repository.*

```bash
gh repo create tg117-s23-cd --private --source=. --remote=origin --push
```

**Expected:** a link to `https://github.com/<your-user>/tg117-s23-cd`. If the name already exists, use `tg117-s23-cd-2` here and wherever the lesson says `tg117-s23-cd`.

5. Check the repository:

```bash
gh repo view --json nameWithOwner,visibility --jq '.nameWithOwner + " " + .visibility'
git remote -v
```

**Expected:** `<your-user>/tg117-s23-cd PRIVATE`, and `origin` pointing at it.

<details>
<summary><b>Do item 4 in the browser instead</b></summary>

1. In GitHub, select **+** (top right) → **New repository**.
2. Enter the name `tg117-s23-cd` and select **Private**.
3. Leave **Add a README file**, **.gitignore**, and **license** off, then select **Create repository**.
4. In Git Bash, run `git remote add origin https://github.com/<your-user>/tg117-s23-cd.git`, then `git push -u origin main`. Replace the placeholder first.

</details>

### Step 5 — Create a token

**Who:** you, with a workspace administrator if your policy needs one.  
**Starting state:** you can sign in on your laptop. A GitHub runner has no Databricks login.  
**Why:** a runner starts fresh, cannot open a browser, and needs its own authorized identity to deploy.

> [!CAUTION]
> Never paste a token into YAML, a notebook, a command, chat, or Git. Do not show the token screen while you share your screen.

> [!WARNING]
> If the token page is missing or the token is rejected, stop. Do not bypass the restriction. Do not export a cached browser-login token. Use the gate-only path.

1. In Git Bash, check your laptop sign-in:

```bash
databricks --version
databricks current-user me -p FREE -o json
```

**Expected:** a CLI version and your identity, with your `userName`. Do not share this output.

2. If your sign-in has expired, run `databricks auth login --profile FREE --host <your-workspace-url>`. Replace the placeholder first.
3. In Databricks, open the user menu (top right) → **Settings** → **Developer** → **Access tokens** → **Manage**.
4. Select **Generate new token** if the page shows it and your policy allows it.
5. Name the token `session23-cd-lab`.  
   *The name tells you which token to revoke in Step 18.*
6. Set a lifetime of one day, or the shortest your workspace allows.
7. Copy the token into a password manager. You paste it in Step 6.

### Step 6 — Add the variables and the secret

**Who:** you.  
**Starting state:** your repository `tg117-s23-cd` exists and has no variables or secrets. You have a token, or you follow the gate-only path.  
**Why:** the runner cannot see your laptop. Variables hand it the settings, and one secret hands it the token.

> [!CAUTION]
> The token goes in **Secrets**, never in **Variables**. Variable values show in plain text.

1. In Git Bash, set the switch. It stays `false` until Step 16:

```bash
cd /d/TG117/Work/s23-cd
gh variable set CD_ENABLED --body false
```

2. Set the expected user. It lets the runner check who it is:

```bash
EXPECTED_USER="$(databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])')"
gh variable set CD_EXPECTED_USER --body "$EXPECTED_USER"
```

3. Set the workspace host. Use the origin from your browser's address bar: it starts with `https://` and has no path or query. Replace the placeholder first:

```bash
gh variable set DATABRICKS_HOST --body "<your-workspace-origin>"
```

4. Live path only: store the token as a secret. The prompt hides what you paste:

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

**Expected:** the variables `CD_ENABLED`, `CD_EXPECTED_USER`, and `DATABRICKS_HOST`. On the live path you also see the secret name `DATABRICKS_TOKEN`. GitHub never shows the secret value.

<details>
<summary><b>Do items 1–4 in the browser instead</b></summary>

1. In GitHub, open your repository `tg117-s23-cd` → **Settings** → **Secrets and variables** → **Actions**.
2. Select the **Variables** tab, then **New repository variable**. Add `CD_ENABLED` with the value `false`, `CD_EXPECTED_USER` with your `userName`, and `DATABRICKS_HOST` with the workspace origin.
3. Live path only: select the **Secrets** tab, then **New repository secret**. Name it `DATABRICKS_TOKEN`, paste the token, and select **Add secret**.
4. To change a variable later, select the pencil icon next to it. To delete a secret, select the bin icon next to it.

</details>

---

## Part A — Understand the problem

You do not type anything in this part. Read it, then go to Part B.

| Name | The question it answers | Who presses the final button |
|---|---|---|
| **Continuous Integration** | Does this change pass the tests? | Nobody. GitHub runs the tests. |
| **Continuous delivery** | Is this tested change ready to release? | A person approves the deployment. |
| **Continuous Deployment** | Can the tested change go live by itself? | Nobody. GitHub deploys after the checks pass. |

Until now you deployed from your laptop. You did this in Sessions 17–22. Do not run it now:

```bash
databricks bundle deploy -t dev -p FREE
```

```mermaid
flowchart LR
 subgraph Before[Approach 1: by hand]
  A[Your laptop] --> B[bundle deploy]
 end
 subgraph After[Approach 3: GitHub Actions]
  C[Merge to main] --> D[Runner: tests]
  D --> E{Passed?}
  E -- No --> F[Deploy skipped]
  E -- Yes --> G[Sign in, validate, deploy]
 end
 B --> W[(Workspace)]
 G --> W
```

| By hand | With GitHub Actions |
|---|---|
| Your laptop runs the CLI | A GitHub runner runs the CLI |
| You sign in with the `FREE` profile | The runner signs in with a secret |
| You decide when to deploy | A merge to `main` starts it |
| Nobody records the revision | The job carries the release SHA |

---

## Part B — Connect GitHub to Databricks

First prove that the runner can sign in. Deployment comes later, so a failure here points to the credential and nothing else.

| Your laptop | A GitHub-hosted runner |
|---|---|
| Has the `FREE` CLI profile | Starts in a fresh environment, with no profile |
| Opens a browser to sign in | Signs in with no person present |
| Has your local files | Downloads the exact revision with checkout |

| Setting | Use it for | Example |
|---|---|---|
| **Variable** | An ordinary value that is safe to read | `DATABRICKS_HOST` |
| **Secret** | A value that grants access | `DATABRICKS_TOKEN` |

| Idea | The question | A failure looks like |
|---|---|---|
| **Authentication** | Who are you? | `401`: the token or host is wrong |
| **Authorization** | What may you do? | `403`: you are known but not allowed |

| Method | What signs in | Today |
|---|---|---|
| Personal access token (PAT) | A user | Used today, only if your workspace allows it. It is the simplest and the weakest method. |
| OAuth M2M | A service principal, with a client ID and secret | Teams use it for automation. It needs an administrator. |
| OIDC (workload identity federation) | GitHub's signed identity, exchanged for a short-lived token | The preferred team setup. It needs a service principal and a federation policy. Free Edition has no account console for this. |

Databricks Git folders and GitHub Actions are different mechanisms:

| | Git folders | GitHub Actions |
|---|---|---|
| Direction | Databricks pulls code from GitHub | GitHub pushes a deployment to Databricks |
| Credential lives in | Databricks | GitHub |
| You use it to | Edit and run notebooks from Git inside the workspace | Deploy a tested bundle without a person |

### Step 7 — Create the connection check

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s23-cd` on `main`. The folder `.github` does not exist.  
**Why:** a manual workflow with one job shows whether the runner can sign in, and it deploys nothing.

> [!WARNING]
> The command does not overwrite an existing file. If it prints a message, open the file and compare it with the table instead.

1. In Git Bash, run the command. It creates `.github/workflows/s23-cd-connect.yml` with one job, `connect`, that installs the CLI and checks the identity:

```bash
cd /d/TG117/Work/s23-cd
if [ -e .github/workflows/s23-cd-connect.yml ]; then
  echo "s23-cd-connect.yml exists; inspect it instead of overwriting"
else
mkdir -p .github/workflows
cat > .github/workflows/s23-cd-connect.yml <<'YAML'
name: S23 CD Connect

# Manual check only. It signs in to Databricks and deploys nothing.
on:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  connect:
    name: Check the Databricks sign-in
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Check who the runner is
        shell: bash
        env:
          DATABRICKS_AUTH_TYPE: pat
          DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
          EXPECTED_USER: ${{ vars.CD_EXPECTED_USER }}
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing DATABRICKS_HOST variable}"
          : "${DATABRICKS_TOKEN:?Missing DATABRICKS_TOKEN secret}"
          : "${EXPECTED_USER:?Missing CD_EXPECTED_USER variable}"
          databricks --version
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
YAML
fi
```

**Expected:** a new file `.github/workflows/s23-cd-connect.yml`.

2. Open `.github/workflows/s23-cd-connect.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `on: workflow_dispatch` | Only you start this workflow, by hand. |
   | `permissions: contents: read` | The GitHub token can read the repository and nothing more. It grants no Databricks permission. |
   | `jobs: connect` | One job. Jobs run on separate runners. |
   | `runs-on: ubuntu-latest` | A fresh GitHub-hosted Linux runner. |
   | `steps` | The commands of the job, in order. |
   | `uses: databricks/setup-cli@v1.31.0` | Runs a ready-made action. It installs the Databricks CLI. |
   | `with: version: 0.298.0` | The CLI version to install. It matches the CLI on your laptop. |
   | `env` | Passes values to the step as environment variables. |
   | `${{ vars.DATABRICKS_HOST }}` | Reads a GitHub variable. |
   | `${{ secrets.DATABRICKS_TOKEN }}` | Reads the secret. GitHub hides its value in logs. |
   | `run: \|` | The shell commands of the step. |

<details>
<summary><b>Why there is no <code>-p FREE</code> on the runner</b></summary>

`FREE` is a profile on your laptop. The runner has no profile. The CLI reads `DATABRICKS_AUTH_TYPE`, `DATABRICKS_HOST`, and `DATABRICKS_TOKEN` from the environment instead. Never turn on shell tracing (`set -x`) in a step that holds a secret.

</details>

### Step 8 — Run the connection check

**Who:** you.  
**Starting state:** `s23-cd-connect.yml` exists and is not committed. The secret and the three variables exist.  
**Why:** a green run proves the runner signs in as the identity you expect. A red run points to the token, the host, or the user name.

> [!NOTE]
> GitHub lists a manual workflow only when its file is on the default branch. In your own new repository you push this first file straight to `main`. Every later change goes through a pull request.

1. In Git Bash, commit the file and push it:

```bash
cd /d/TG117/Work/s23-cd
git add .github/workflows/s23-cd-connect.yml
git commit -m "Session 23: Add the Databricks connection check"
git push origin main
```

**Expected:** a line ending in `main -> main`. On Windows, a warning that `LF will be replaced by CRLF` is normal.

2. Live path only: start the workflow, find the run, and wait for it:

```bash
gh workflow run s23-cd-connect.yml --ref main
sleep 8
RUN_ID="$(gh run list --workflow s23-cd-connect.yml --limit 1 --json databaseId --jq '.[0].databaseId')"
gh run watch "$RUN_ID" --exit-status
```

**Expected:** the run ends with a green check. If `gh` cannot find the workflow, wait ten seconds and run the block again.

*Web: your repository → **Actions** → **S23 CD Connect** → **Run workflow** → **Run workflow**.*

3. Live path only: read the proof in the log:

```bash
gh run view "$RUN_ID" --log | grep -E 'identity verified|Missing|Unexpected'
```

**Expected:** `Databricks identity verified`. The log shows no token and no user name.

<details>
<summary><b>If the run fails</b></summary>

| What you read | What it means |
|---|---|
| `Missing DATABRICKS_TOKEN secret` | The secret name is wrong or the secret is missing. |
| `401` or `Invalid access token` | Authentication failed. Check the host and the token. |
| `403` | Authorization failed. The identity may not do this. Do not widen the permissions to make a demo pass. |
| `Unexpected Databricks identity` | The token belongs to a different user than `CD_EXPECTED_USER`. |

</details>

---

## Part C — Add the `cd_lab` target

The bundle is the folder `code`. Three commands act on it, and each does a different job:

| Command | What it does | Changes the workspace? | Runs a job? |
|---|---|---|---|
| `bundle validate` | Checks the files and your sign-in | No | No |
| `bundle deploy` | Uploads the files and creates or updates the jobs | Yes | No |
| `bundle run` | Starts a job | Creates a run | Yes |

Nothing in this lesson uses `bundle run`.

### Step 9 — Add the `cd_lab` target

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s23-cd` on `main`. `code/databricks.yml` has the `dev` target and no `cd_lab` target.  
**Why:** a second target gives the CD jobs their own workspace path and job prefix, so they never replace your `dev` jobs. The `release_sha` tag records which commit was deployed.

> [!WARNING]
> Run the script in item 2 once. It stops if `cd_lab` or `release_sha` already exists, so inspect the file instead of repeating it.

1. In Git Bash, start a branch for the change:

```bash
cd /d/TG117/Work/s23-cd
git switch -c s23-cd
```

**Expected:** `Switched to a new branch 's23-cd'`. If it says the branch exists, run `git switch s23-cd`.

2. Run the script. It adds a variable and a target to `code/databricks.yml`, and stops if the file does not have the expected shape:

```bash
cd /d/TG117/Work/s23-cd/code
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

3. Review the change:

```bash
git diff -- databricks.yml
```

**Expected:** the diff shows only the new variable and the new target. The `dev` target is unchanged and still the default.

4. Open `code/databricks.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `variables.release_sha` | A value you pass at deploy time. Its default, `local-check`, marks a local run. |
   | `workspace.root_path` | Already there. It holds your user, the bundle name, and the target, so a new target gives a new path. |
   | `targets.cd_lab` | A second deployment destination. It is not a second workspace. |
   | `mode: development` | Prefixes names and keeps schedules paused. |
   | `presets.name_prefix` | Puts `[s23-cd <you>]` in front of every job name. |
   | `presets.tags.release_sha` | Tags each deployed job with the commit. You read it back in Step 17. |
   | `bundle.deployment.lock.enabled` | Turns the deployment lock on for this automated target. |

<details>
<summary><b>How the two targets differ</b></summary>

| Existing target | New lab target |
|---|---|
| `dev` | `cd_lab` |
| Your developer jobs | Separate CD lab jobs |
| Root path ends with `/dev` | Root path ends with `/cd_lab` |
| Deployed from your laptop | Deployed from a GitHub runner |

The root path includes the signed-in user, the bundle name, and the target. A different deployment identity can change that path, so two identities do not necessarily manage the same deployment. Today you use the same user and a separate target. The new target changes no data and creates no second workspace.

</details>

### Step 10 — Read the jobs that CD will deploy

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s23-cd/code`. `resources/jobs.yml` is unchanged from Session 22.  
**Why:** CD deploys whatever this file describes, so you should know its two jobs and its paused schedule before GitHub deploys them.

1. In Git Bash, list the job names, the concurrency limit, and the schedule state:

```bash
cd /d/TG117/Work/s23-cd/code
grep -nE '^      name:|max_concurrent_runs|pause_status' resources/jobs.yml
```

**Expected:** the names `ecomsphere-session17-pipeline` and `ecomsphere-session17-reset`, `max_concurrent_runs: 1` once for each job, and one `pause_status: PAUSED` line (the pipeline job's schedule).

2. Open `code/resources/jobs.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `resources.jobs.ecomsphere_pipeline` | The main job, with the dynamic tasks from Session 21. |
   | `resources.jobs.ecomsphere_reset` | A guarded reset job. It has no schedule. |
   | `max_concurrent_runs: 1` | Databricks allows one run of this job at a time. It is not the GitHub `concurrency` setting. |
   | `schedule.pause_status: PAUSED` | The job never starts by itself. CD must keep it paused. |
   | `${var.catalog}` and `${var.prefix}` | Values passed at deploy time. The job uses them only when it runs. |

   *Deployment does not need the catalog to exist. A job reads it only when someone starts the job, and today nobody does.*

### Step 11 — Validate the bundle on your laptop

**Who:** you.  
**Starting state:** `code/databricks.yml` has the `cd_lab` target. You are in `/d/TG117/Work/s23-cd/code`.  
**Why:** you catch mistakes on your laptop before GitHub runs anything with a credential.

> [!WARNING]
> Validate only. Do not deploy from your laptop, and never use `--force` or `--force-lock`.

1. In Git Bash, set the names for the bundle variables and check them:

```bash
cd /d/TG117/Work/s23-cd/code
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_23
export PREFIX=ecomsphere17_s23
export BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX"
echo "$BUNDLE_VARS"
```

**Expected:** `catalog=cl_ex_23,prefix=ecomsphere17_s23`.

2. Live path: validate the bundle against your workspace:

```bash
databricks bundle validate -t cd_lab -p FREE --var="$BUNDLE_VARS,release_sha=local-check"
```

**Expected:** `Target: cd_lab`, your workspace, a path ending in `/cd_lab`, and `Validation OK!`. Fix any error or warning that affects deployment before you go on. Validation changes nothing in the workspace and starts no job.

3. Gate-only path with no workspace login: skip item 2. The GitHub run later proves the gate, not the bundle.

---

## Part D — Build the workflow and deploy

You build `s23-cd.yml` in three parts. Each part is a small command that adds one piece.

| Piece | Job it does |
|---|---|
| Triggers and settings | Decide when the workflow runs and what it may do |
| `verify` job | Runs the 14 tests on the exact revision. It is the release gate. |
| `deploy` job | Signs in, validates, deploys, and writes the summary |

### Step 12 — Create the workflow: triggers and settings

**Who:** you.  
**Starting state:** you are on `s23-cd`, in `/d/TG117/Work/s23-cd`. `.github/workflows/s23-cd.yml` does not exist.  
**Why:** the triggers decide which events start a release, and the settings keep the workflow small and safe.

> [!WARNING]
> The command does not overwrite an existing file. If it prints a message, inspect that file instead.

1. In Git Bash, create the file with the triggers and settings:

```bash
cd /d/TG117/Work/s23-cd
if [ -e .github/workflows/s23-cd.yml ]; then
  echo "s23-cd.yml exists; inspect it instead of overwriting"
else
mkdir -p .github/workflows
cat > .github/workflows/s23-cd.yml <<'YAML'
name: S23 CD

# A pull request or a push to main that changes the code starts the workflow. You can also start it by hand.
on:
  pull_request:
    branches: [main]
    paths: ['code/**', '.github/workflows/s23-cd.yml']
  push:
    branches: [main]
    paths: ['code/**', '.github/workflows/s23-cd.yml']
  workflow_dispatch:
    inputs:
      demo_block_deploy:
        description: 'Demonstrate a failed release gate (no deployment)'
        type: boolean
        default: false

permissions:
  contents: read

concurrency:
  group: s23-cd-${{ github.ref }}
  cancel-in-progress: false
YAML
fi
```

2. Open `.github/workflows/s23-cd.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `on` | The events that start the workflow. |
   | `pull_request` | Runs the tests when you open a pull request. It never deploys. |
   | `push: branches: [main]` | A merge or other push to `main` starts the workflow. |
   | `paths` | Only a change inside `code/` or in this file starts it. |
   | `workflow_dispatch` | You can start it by hand. |
   | `inputs.demo_block_deploy` | A checkbox for the manual run. Step 18 uses it. |
   | `permissions: contents: read` | The GitHub token reads the repository and nothing more. |
   | `concurrency` | Runs in the same group wait for each other. The group name includes the branch. |

<details>
<summary><b>What concurrency does and does not do</b></summary>

GitHub concurrency is not a guaranteed first-in, first-out queue. With the default behavior, a newer pending run can replace an older pending run. `cancel-in-progress: false` stops GitHub from cancelling a run that is already deploying. The branch in the group name keeps a pull request run from replacing a pending deployment on `main`. GitHub concurrency does not coordinate with a deployment from your laptop, so do not deploy `cd_lab` from your laptop while CD is on. It is also not the Databricks `max_concurrent_runs` setting, and the bundle deployment lock is a third safeguard.

</details>

### Step 13 — Add the verify job

**Who:** you.  
**Starting state:** the file holds triggers and settings but no `jobs:` key.  
**Why:** the `verify` job tests the exact revision that will be deployed. If it fails, the deploy job never starts.

> [!WARNING]
> The command stops if the file already has a `jobs:` key, so a repeat adds nothing.

1. In Git Bash, add the `verify` job to the end of the file:

```bash
cd /d/TG117/Work/s23-cd
grep -q '^jobs:' .github/workflows/s23-cd.yml && echo "jobs: already exists; inspect the file" || cat >> .github/workflows/s23-cd.yml <<'YAML'

jobs:
  verify:
    name: Verify release
    runs-on: ubuntu-latest
    timeout-minutes: 10
    defaults:
      run:
        working-directory: code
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
YAML
```

2. Open the file in your editor. Find each key under `jobs.verify` and read it:

   | Key in the file | What it does |
   |---|---|
   | `jobs: verify` | The first job. |
   | `defaults.run.working-directory: code` | Every `run` step starts inside `code`. |
   | `uses: actions/checkout@v6` | Downloads the exact revision of this run. |
   | `with: persist-credentials: false` | The checkout leaves no GitHub credential in the folder. |
   | `uses: actions/setup-python@v6` with `python-version` | Installs Python 3.12. |
   | `run: python -X utf8 -m unittest ...` | Runs the 14 tests. A failing test fails the job. |
   | `if: github.event_name == 'workflow_dispatch' && inputs.demo_block_deploy` | The last step runs only on a manual run with the box ticked. It fails on purpose. |

### Step 14 — Add the deploy job

**Who:** you.  
**Starting state:** the file has a `verify` job and no `deploy` job.  
**Why:** the deploy job holds the credential and the deployment commands. Two conditions guard it.

> [!IMPORTANT]
> `CD_ENABLED` is an operational switch, not a security boundary. A trusted writer who can change workflows can reach repository secrets. Protect `main`, require reviews and checks where your repository plan supports them, and limit who can write. Never give deployment credentials to code from forks or pull requests.

> [!WARNING]
> The command stops if the file already has a `deploy:` job.

1. In Git Bash, add the `deploy` job to the end of the file:

```bash
cd /d/TG117/Work/s23-cd
grep -q '^  deploy:' .github/workflows/s23-cd.yml && echo "deploy job already exists; inspect the file" || cat >> .github/workflows/s23-cd.yml <<'YAML'

  deploy:
    name: Deploy to Databricks cd_lab
    needs: verify
    if: success() && github.ref == 'refs/heads/main' && vars.CD_ENABLED == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 15
    defaults:
      run:
        working-directory: code
    steps:
      - name: Checkout same release revision
        uses: actions/checkout@v6
        with:
          persist-credentials: false
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Sign in, validate and deploy
        shell: bash
        env:
          DATABRICKS_AUTH_TYPE: pat
          DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
          EXPECTED_USER: ${{ vars.CD_EXPECTED_USER }}
          CATALOG: cl_ex_23
          PREFIX: ecomsphere17_s23
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing DATABRICKS_HOST variable}"
          : "${DATABRICKS_TOKEN:?Missing DATABRICKS_TOKEN secret}"
          : "${EXPECTED_USER:?Missing CD_EXPECTED_USER variable}"
          test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
          databricks --version
          echo '1. Check the identity'
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          BUNDLE_VARS="catalog=$CATALOG,prefix=$PREFIX,release_sha=$GITHUB_SHA"
          echo "2. Validate the bundle for revision $GITHUB_SHA"
          databricks bundle validate -t cd_lab --var="$BUNDLE_VARS"
          echo '3. Deploy the bundle'
          databricks bundle deploy -t cd_lab --var="$BUNDLE_VARS"
          echo '4. Show the deployed resources'
          databricks bundle summary -t cd_lab --var="$BUNDLE_VARS"
      - name: Write the release summary
        run: |
          {
            echo '### EcomSphere deployed to cd_lab'
            echo "- Revision: \`$GITHUB_SHA\`"
            echo '- Target: `cd_lab`'
          } >> "$GITHUB_STEP_SUMMARY"
YAML
```

2. Check that the file is valid YAML and that `deploy` depends on `verify`:

```bash
python -X utf8 -c "import yaml; d=yaml.safe_load(open('.github/workflows/s23-cd.yml', encoding='utf-8')); print(list(d['jobs'])); print(d['jobs']['deploy']['needs'])"
```

**Expected:** `['verify', 'deploy']` and `verify`. If you read `No module named 'yaml'`, skip this item. GitHub reports YAML errors when the workflow runs.

3. Open the file in your editor. Find each key under `jobs.deploy` and read it:

   | Key in the file | What it does |
   |---|---|
   | `needs: verify` | Deploy waits for verify. If verify fails, deploy is skipped. |
   | `if: success() && github.ref == 'refs/heads/main' && vars.CD_ENABLED == 'true'` | Deploy runs only when verify passed, the ref is `main`, and the switch is on. A pull request never deploys. |
   | `uses: databricks/setup-cli@v1.31.0` with `version: 0.298.0` | Installs the same CLI version as your laptop. |
   | `env` | Gives this one step the host, the token, the expected user, and the bundle names. No other step has the token. |
   | `run` | Four checks in order: identity, validate, deploy, summary. `set -euo pipefail` stops at the first failure. |
   | `$GITHUB_SHA` | The commit of this run. It becomes the `release_sha` tag. |
   | `test "$(git rev-parse HEAD)" = "$GITHUB_SHA"` | Stops if the downloaded code is not the release commit. |
   | `$GITHUB_STEP_SUMMARY` | Text appended here appears on the run page. |

<details>
<summary><b>Why the CLI version is pinned</b></summary>

Each deployment saves state files. A newer CLI can write a state version that an older CLI cannot read. In the rehearsal, a runner with CLI 1.31.0 left a state that a laptop with CLI 0.298.0 refused to read (`state version 3 is newer than supported version 2`). A newer laptop can read an older state, so the runner uses 0.298.0. If your laptop CLI is older than 0.298.0, update it before class.

</details>

<details>
<summary><b>A failed deployment is not rolled back</b></summary>

`bundle deploy` can stop halfway after it has changed some resources. GitHub does not undo that. The `release_sha` tag then may not match the last good release. After a failure, inspect the deployed jobs, fix the error, and rerun the same revision. A controlled rollback comes in a later session.

</details>

### Step 15 — Open the pull request

**Who:** you.  
**Starting state:** you are on `s23-cd`. Two files are uncommitted: `code/databricks.yml` and `.github/workflows/s23-cd.yml`. `CD_ENABLED` is `false`.  
**Why:** the pull request runs the 14 tests before the merge. Deploy is skipped there, so no credential is used.

1. In Git Bash, stage the two files, check them, and commit:

```bash
cd /d/TG117/Work/s23-cd
git status --short
git add code/databricks.yml .github/workflows/s23-cd.yml
git diff --cached --check
git diff --cached --stat
git commit -m "Session 23: Automate isolated Databricks deployment"
```

**Expected:** `git status` shows ` M code/databricks.yml` and `?? .github/workflows/s23-cd.yml`. The commit holds exactly those two files.

2. Push the branch and create the pull request. If the pull request already exists, open it instead of creating a duplicate:

```bash
git push -u origin s23-cd
gh pr create --base main --head s23-cd \
  --title "Session 23: Continuous deployment" \
  --body "Add a test-gated CD workflow and a separate cd_lab target. Keep schedules paused."
```

**Expected:** a link to the pull request.

3. Wait for the checks and read the result:

```bash
gh pr checks --watch
```

**Expected:** **Verify release** passes with 14 tests. **Deploy to Databricks cd_lab** is skipped, because a pull request never deploys.

*Web: open the pull request → **Checks** tab.*

### Step 16 — Merge and watch the deployment

**Who:** you.  
**Starting state:** the pull request is open and **Verify release** is green. `CD_ENABLED` is `false`.  
**Why:** the merge is the trigger. The workflow tests and deploys without you running `bundle deploy`.

> [!IMPORTANT]
> Live path: before you merge, check that the connection check in Step 8 passed and the validation in Step 11 passed. Nothing in this step starts a job. If you repeat the lesson, check that no `[s23-cd` job has an active run.

1. Live path only: in Git Bash, turn the switch on:  
   *On the gate-only path, leave it `false`.*

```bash
gh variable set CD_ENABLED --body true
```

2. Merge the pull request:

```bash
gh pr merge --merge --delete-branch
```

**Expected:** the pull request is merged, and your local copy returns to `main`.

*Web: open the pull request → **Merge pull request** → **Confirm merge**.*

3. Find the run for the merge commit and wait for it:

```bash
sleep 8
RUN_ID="$(gh run list --workflow s23-cd.yml --branch main --limit 1 --json databaseId --jq '.[0].databaseId')"
gh run watch "$RUN_ID" --exit-status
```

4. In GitHub, open **Actions** → **S23 CD**, and select the run. Expand each step and compare:

   | Step | Live-path result |
   |---|---|
   | Verify release | Green. 14 tests pass |
   | Demonstrate failed release gate | Skipped on a push |
   | Install Databricks CLI | Installed |
   | Sign in, validate and deploy | `Databricks identity verified`, then `Validation OK!`, then the deployment, then a summary |
   | Write the release summary | The revision SHA on the run page |

**Expected (gate-only path):** Verify release is green and **Deploy to Databricks cd_lab** is skipped because `CD_ENABLED` is `false`. A green run with a skipped deploy is not a deployed application.

> [!NOTE]
> If sign-in or validation fails, do not claim a deployment. Use the Troubleshooting table, and do not paste logs that hold credentials.

### Step 17 — Check the deployed release SHA

**Who:** you. Live path only.  
**Starting state:** the run for the merge commit is green and its deploy step succeeded.  
**Why:** `bundle validate` only checks files. `jobs get` shows what the workspace actually holds, so you compare the deployed tags with the run's commit.

> [!NOTE]
> If someone pushed a later commit, use the SHA of the successful CD run, not the latest commit. A newer commit is not the deployed version.

1. In Git Bash, read the SHA of the last successful run and show the deployed bundle:

```bash
cd /d/TG117/Work/s23-cd/code
export DATABRICKS_CONFIG_PROFILE=FREE
export CATALOG=cl_ex_23
export PREFIX=ecomsphere17_s23
export RELEASE_SHA="$(gh run list --workflow s23-cd.yml --branch main --status success --limit 1 --json headSha --jq '.[0].headSha')"
echo "$RELEASE_SHA"
databricks bundle summary -t cd_lab -p FREE --var="catalog=$CATALOG,prefix=$PREFIX,release_sha=$RELEASE_SHA"
```

**Expected:** a 40-character SHA, and the two CD lab jobs with their links. They are not your `dev` jobs.

2. Read the two job IDs from the bundle:  
   *The summary in JSON form lists each deployed job with its ID.*

```bash
databricks bundle summary -t cd_lab -p FREE -o json --var="catalog=$CATALOG,prefix=$PREFIX,release_sha=$RELEASE_SHA" > .databricks/summary.json
export PIPELINE_JOB_ID="$(python -X utf8 -c 'import json; print(json.load(open(".databricks/summary.json"))["resources"]["jobs"]["ecomsphere_pipeline"]["id"])')"
export RESET_JOB_ID="$(python -X utf8 -c 'import json; print(json.load(open(".databricks/summary.json"))["resources"]["jobs"]["ecomsphere_reset"]["id"])')"
echo "$PIPELINE_JOB_ID $RESET_JOB_ID"
```

**Expected:** two numbers. They are the IDs in the job page URLs.

3. In Databricks, open **Jobs & Pipelines** and search for `[s23-cd`. Check that both jobs are there.  
   *Use the links in the bundle summary if several jobs have similar names.*

4. Read both deployed jobs and compare each tag with the run's SHA:

```bash
for JOB_ID in "$PIPELINE_JOB_ID" "$RESET_JOB_ID"; do
databricks jobs get "$JOB_ID" -p FREE -o json | python -X utf8 -c '
import json, os, sys
settings = json.load(sys.stdin)["settings"]
sha = settings.get("tags", {}).get("release_sha")
print("job name    :", settings["name"])
print("release_sha :", sha)
print("schedule    :", settings.get("schedule", {}).get("pause_status", "no schedule"))
print("MATCH" if sha == os.environ["RELEASE_SHA"] else "DIFFERENT: do not trust this deployment")
'
done
```

**Expected:** two jobs whose names start with `[s23-cd `. The pipeline job shows `schedule    : PAUSED`, the reset job shows `no schedule`, and both print `MATCH`. The tag equals the commit that CD tested and deployed.

5. Do not select **Run now**.  
   *Deployment creates the jobs. Starting one is a separate action, and the 14 tests are local tests, not Spark tests.*

<details>
<summary><b>What the release SHA proves</b></summary>

The SHA tag ties the deployed job settings to the GitHub release. It is a traceability marker, not a cryptographic proof. It does not say that any table came from that release. Tables change only when a job runs.

</details>

### Step 18 — Block a deployment on purpose

**Who:** you.  
**Starting state:** the CD workflow is on `main` and the first run has finished.  
**Why:** you see a failed check stop the deploy job. A real test failure behaves the same way, and you do not have to merge defective code.

> [!NOTE]
> The `demo_block_deploy` input fails the last verify step after the 14 tests pass. It is a made-up failure, not a business test.

1. In Git Bash, start a manual run with the box ticked, and wait for it:

```bash
cd /d/TG117/Work/s23-cd
gh workflow run s23-cd.yml --ref main -f demo_block_deploy=true
sleep 8
RUN_ID="$(gh run list --workflow s23-cd.yml --branch main --limit 1 --json databaseId --jq '.[0].databaseId')"
gh run watch "$RUN_ID" --exit-status || echo "The run failed, as planned"
```

**Expected:** the 14 tests pass and `Demonstrate failed release gate` exits with code 1. **Verify release** is red. **Deploy to Databricks cd_lab** is skipped. No sign-in or deploy step ran.

*Web: **Actions** → **S23 CD** → **Run workflow** → tick **Demonstrate a failed release gate** → **Run workflow**.*

2. Live path only: in Databricks, open the CD lab pipeline job and its tags.

**Expected:** `release_sha` still holds the SHA from Step 17. A blocked run changes nothing in the workspace.

3. Start a normal run again, with the box off:  
   *Rerunning the failed run would fail again, because it has the same input.*

```bash
gh workflow run s23-cd.yml --ref main -f demo_block_deploy=false
```

**Expected:** the 14 tests pass and the demo step is skipped. With `CD_ENABLED` on, deploy runs again and updates the same two jobs. You see one pipeline job and one reset job, not duplicates.

### Step 19 — Switch CD off and clean up

**Who:** you.  
**Starting state:** the demonstrations have finished.  
**Why:** the next exercise should start with no automatic deployment and no credential left behind.

> [!CAUTION]
> If a token was ever exposed, revoke it at once, find out how it leaked, and replace it.

1. In Git Bash, switch CD off:  
   *This stops future deployments. It does not cancel a deploy step that is already running, so wait for the current run to finish.*

```bash
cd /d/TG117/Work/s23-cd
gh variable set CD_ENABLED --body false
```

2. Delete the secret and check that it is gone:

```bash
gh secret delete DATABRICKS_TOKEN
gh secret list
```

**Expected:** the list does not show `DATABRICKS_TOKEN`.

*Web: your repository → **Settings** → **Secrets and variables** → **Actions** → **Secrets** → the bin icon next to `DATABRICKS_TOKEN`.*

3. In Databricks, open **Settings** → **Developer** → **Access tokens** → **Manage**, and revoke `session23-cd-lab`.
4. In Databricks, open **Jobs & Pipelines**, search for `[s23-cd`, and check both jobs. The pipeline schedule must read **PAUSED**, and the reset job has no schedule.  
   *Do not delete jobs or catalogs from earlier sessions.*
5. Optional: remove the two CD lab jobs from the workspace. Type `y` only when the prompt names `ecomsphere-session17` and `cd_lab`:  
   *`bundle destroy` deletes only the resources of this bundle and target.*

```bash
cd /d/TG117/Work/s23-cd/code
databricks bundle destroy -t cd_lab -p FREE --var="catalog=cl_ex_23,prefix=ecomsphere17_s23,release_sha=local-check"
```

6. Update the folder from `main` and check it:  
   *Keep this folder. Its `code` is your Session 23 baseline.*

```bash
cd /d/TG117/Work/s23-cd
git switch main
git pull --ff-only
git status -sb
git log --oneline -3
```

**Expected:** a clean `main` with the merged pull request on top.

---

## Part E — What changed and what comes next

You do not type anything in this part.

| File | Status | What changed |
|---|---|---|
| `code/databricks.yml` | Modified | One variable, `release_sha`, and one target, `cd_lab` |
| `.github/workflows/s23-cd.yml` | New | Tests, gate, sign-in, validate, deploy, summary |
| `.github/workflows/s23-cd-connect.yml` | New | The manual connection check |
| `code/resources/jobs.yml`, `code/notebooks/`, `code/tests/`, `code/config/` | Unchanged | Ingestion, transformations, watermarks, reconciliation, and the quality rules never changed |

The trainer publishes the finished Session 23 code as `s23-cd-github-actions/code` in the course repository after the session. Your `code` folder holds the same files. Session 24 starts by copying one of them into a new working folder:

- your own `code`, from `/d/TG117/Work/s23-cd/code`, or
- the trainer's `s23-cd-github-actions/code`, after you run `git pull` in the course clone.

---

## Troubleshooting

Restart from the step that failed.

| Symptom | What to check |
|---|---|
| `Not possible to fast-forward` in Step 1 | Your local `main` has commits of its own. Stop and ask the trainer. Do not reset. |
| Fewer than 14 tests | `code` is not a full copy of `s22-scheduling/code`. Use **Start again** below. |
| `gh repo create` says the name exists | Use `tg117-s23-cd-2` everywhere the lesson says `tg117-s23-cd`. |
| `git push` is refused for a workflow file | Your token lacks the `workflow` scope. Run `gh auth refresh -s workflow`, then push again. |
| `gh workflow run` cannot find the workflow | The file must be on `main` in your repository. Wait ten seconds, then check Step 8. |
| **Run workflow** button is missing | The workflow must be on the default branch and have `workflow_dispatch`. Check the repository's Actions settings. |
| Deploy is skipped after green tests | Check `CD_ENABLED`, the branch, and the `needs` status. |
| 401 or 403 | Check the host, the token, and the identity. Do not bypass workspace policy. |
| Token creation is unavailable | Use the gate-only path, or a trial or paid workspace with a supported unattended sign-in. |
| Identity check fails | The token belongs to a different user. Correct the host or the identity. Do not remove the check. |
| CLI installation fails | Check the pinned action tag, the `version` value, and the repository's Actions policies. |
| `state version 3 is newer than supported version 2` | Your laptop CLI is older than the one that deployed. Update your CLI, or use the version in the workflow. |
| `bundle validate` fails on your laptop | Read the first error. A path or indentation error in `databricks.yml` means the file differs from this lesson. |
| The bundle shows an old catalog or tags | Check the target and the deploying identity. Use the SHA of the successful run. |
| Deploy fails after partial updates | Inspect the jobs. A failed deploy is not rolled back. Fix the error and rerun the same revision if it is still current. |
| Two jobs with similar names | Check the root path, target, and identity. Do not delete a deployment you do not recognize. |
| A job runs unexpectedly | Pause the right schedule, look for active runs, and cancel only unwanted lab runs. |

## Check your understanding

1. A pull request has green tests and you merge it, but the verify job fails on `main`. Which revision was tested, and what happens to deployment?
2. The release SHA on both jobs is correct, but the Gold tables still hold yesterday's data. Is the deployment broken? Explain.
3. `bundle validate` succeeds on your laptop, but the runner fails with `401`. Is this an authentication or an authorization problem, and which setting do you check first?

<details>
<summary><b>Check your answers after you try</b></summary>

1. CD tests the merged revision that its own run belongs to. The `needs` dependency blocks the deploy job, so nothing deploys.
2. Not necessarily. Deployment changes code and job settings. It does not run the paused pipeline or refresh business data.
3. Authentication: the runner could not prove who it is. Check the `DATABRICKS_TOKEN` secret and the `DATABRICKS_HOST` variable first. Your laptop uses the `FREE` profile, so a good local result says nothing about the runner.

</details>

## FAQ

<details>
<summary><b>Is this continuous delivery or continuous deployment?</b></summary>

When the switch is on, a reviewed change on `main` deploys to `cd_lab` by itself. That is continuous deployment to this target. A process that keeps releases ready and waits for a person to approve the deployment is continuous delivery.

</details>

<details>
<summary><b>Why a new repository for each session?</b></summary>

The course repository is read-only for you, and a second remote on the same clone is easy to get wrong. A separate folder with its own repository keeps your workflows, secrets, and runs apart. Nothing you do can clash with the trainer's updates.

</details>

<details>
<summary><b>Does GitHub use my Databricks login?</b></summary>

No. A hosted runner is a separate machine. It needs its own credential. `FREE` is a profile name on your laptop, not an identity you can carry.

</details>

<details>
<summary><b>Are Databricks Git folders the same as this?</b></summary>

No. Git folders let Databricks pull code from GitHub, and the credential lives in Databricks. GitHub Actions pushes a deployment into Databricks, and the credential lives in GitHub.

</details>

<details>
<summary><b>Why use a PAT if OAuth M2M and OIDC are better?</b></summary>

A PAT is a short-lived lab option, only for a workspace that allows it. Free Edition has no account console, so you cannot create a service principal or a federation policy there. Teams use a dedicated service principal with OIDC or OAuth M2M. Never use a personal production credential.

</details>

<details>
<summary><b>Is <code>CD_ENABLED</code> a security control?</b></summary>

No. It is an on and off switch. Anyone who can change workflows in your repository can still reach its secrets. Branch rules, reviews, and limited write access protect them.

</details>

<details>
<summary><b>Why does a pull request not deploy?</b></summary>

A pull request can hold code nobody has reviewed. Deploy runs only on `main`, and the token stays out of pull request runs.

</details>

<details>
<summary><b>What if the tests pass but validation fails?</b></summary>

The deploy step stops before `bundle deploy`, because the shell stops on a non-zero exit. The verify job is green and the deploy job is red.

</details>

<details>
<summary><b>Why does the job use <code>catalog=cl_ex_23</code> if the catalog may not exist?</b></summary>

Deployment only stores the value in the job settings. A job reads the catalog when it runs, and nothing starts a job today. Create the catalog before the first run, as you did in earlier sessions.

</details>

<details>
<summary><b>What if a deployment is defective?</b></summary>

Turn off automatic deployment, inspect the deployed jobs, and go back to a known-good release through a controlled rollback. A code rollback does not undo Delta data or watermarks. Rollback has its own session later.

</details>

---

## Start again

Use this if a step left your folder or repository in a bad state.

1. In Git Bash, run `cd /d/TG117/Work/s23-cd` and `git status -sb`. Commit or stash anything you have not looked at.  
   *Never discard work you have not looked at.*
2. Create a fresh working folder and repository with a new name. Use `/d/TG117/Work/s23-cd-2` in Step 2, and `tg117-s23-cd-2` in Step 4.
3. Go back to Step 2 and check for 14 tests and the paused schedule in Step 3.

## Next: service-principal sign-in

Today's runnable path uses a short-lived PAT. For a team, an administrator creates a service principal and you switch to OAuth M2M (`DATABRICKS_AUTH_TYPE: oauth-m2m`, with `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET`) or OIDC (`DATABRICKS_AUTH_TYPE: github-oidc`, a federation policy, and `id-token: write` in the workflow). Replace the `CD_EXPECTED_USER` check with a check for the service principal. Do not remove it. A different identity gives a different bundle root path, so plan the job permissions before you switch.

## References

- [Databricks Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Databricks GitHub Actions CI/CD](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github)
- [Databricks bundle authentication](https://docs.databricks.com/aws/en/dev-tools/bundles/authentication)
- [Databricks PAT authentication](https://docs.databricks.com/aws/en/dev-tools/auth/pat)
- [Databricks OAuth M2M](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m)
- [Databricks GitHub OIDC federation](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github)
- [Databricks bundle CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Databricks bundle deployment modes](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes)
- [Databricks CLI setup action](https://github.com/databricks/setup-cli)
- [GitHub CLI manual](https://cli.github.com/manual/)
- [GitHub workflow syntax and concurrency](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [GitHub secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [GitHub variables](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables)
- [GitHub manually running workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
