# Session 24 — Environment promotion: Dev to Test

**60 minutes · GitHub Actions, GitHub CLI, Databricks CLI, Databricks bundle**

## Today at a glance

**The problem**

- In Session 23 every merge to `main` deploys to one place. There is no step between "the tests passed" and "this is released".
- You cannot try a release in a safe place first. You also cannot prove that the code you tried is the code you released.

**What you build**

- Two environments in your bundle, **Dev** and **Test**. Each has its own catalog, name prefix, and workspace path.
- A Dev workflow that deploys every merge, and a promotion workflow that moves one chosen commit from Dev to Test.

**What you will see**

| Run | What happens | Result |
|---|---|---|
| Release 1 merged | Dev deploys. Test is still empty | Dev jobs carry the commit ID of Release 1 |
| Release 1 promoted | Test deploys the same commit | `SAME`: Dev and Test hold one commit ID |
| Release 2 merged | Dev moves ahead. Test stays | `DIFFERENT`: Dev holds Release 2, Test holds Release 1 |
| Two bad promotions | A short ID, then an old ID, are refused | Red runs. Test does not change |
| Release 2 promoted | Test catches up | `SAME` again |

**What is a commit ID (SHA)?**

- Git gives every saved version of your code a **commit ID**. People also call it the **SHA**. It is 40 characters of letters and digits, such as `3f2a9c1d8b7e4a5b6c7d8e9f0a1b2c3d4e5f6a7b`.
- Two commits with the same ID hold exactly the same files. Two different versions never share an ID.
- The first 7 characters (`3f2a9c1`) are a short form. A short form is enough to read, but today's promotion needs the full 40.
- Today the commit ID is the release label. If Dev and Test show the same commit ID, they run exactly the same code. A branch name such as `main` cannot prove this, because it moves with every merge.
- Session 23 used the same idea and called it `release_sha`. That name stays in the code.

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. One place, every merge deploys.** Session 23. | A merge to `main` tests and deploys to `cd_lab`. | No safe place to try a release first. |
| **2. Two places, both deploy on every merge.** Not built: see the FAQ. | Dev and Test both take each merge. | Test is not a gate. It gets whatever Dev gets, and you cannot choose. |
| **3. Dev on merge, Test by promotion.** Steps 8–22. | Dev takes each merge. You promote one commit ID to Test, and the workflow refuses anything Dev does not hold. | Both environments share one workspace and one personal token. A team uses separate workspaces, service principals, and an approval step. |

| Time | What you do | Section |
|---|---|---|
| Before class | Copy the baseline, create your repository, create a token | [Steps 1–6](#before-class) |
| 0–6 min | Understand environments, promotion, and commit IDs | [Part A](#part-a--understand-environments-promotion-and-commit-ids) |
| 6–14 min | Add the Dev and Test targets | [Part B](#part-b--add-the-dev-and-test-targets) |
| 14–28 min | Build both workflows and release to Dev | [Part C](#part-c--build-the-workflows-and-release-to-dev) |
| 28–40 min | Promote Release 1 to Test | [Part D](#part-d--promote-release-1-to-test) |
| 40–54 min | Release 2, then two refused promotions, then a good one | [Part E](#part-e--release-2-and-refused-promotions) |
| 54–60 min | Clean up and look ahead | [Step 23](#step-23--switch-promotion-off-and-clean-up) and [Part F](#part-f--what-changed-and-what-comes-next) |

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s23-cd-github-actions/code/     existing: the source of your copy

Your working folder and private repository: /d/TG117/Work/s24-promotion
├── .github/workflows/
│   ├── s24-dev.yml                 NEW (Steps 10–11): tests, then deploys to Dev
│   └── s24-promote.yml             NEW (Steps 12–13): promotes one commit ID to Test
└── code/                           NEW: a copy of s23-cd-github-actions/code
    ├── databricks.yml              MODIFIED (Step 8): targets promo_dev and promo_test
    ├── resources/jobs.yml          existing
    ├── notebooks/                  existing
    └── tests/                      existing (14 tests)

Outside the repository
└── /d/TG117/Work/s24_check_envs.py NEW (Step 16): compares Dev and Test
```

Two files change in your copy: `code/databricks.yml` is edited, and the workflows are new. Everything else stays as it is.

| Object | What it is | Why it exists |
|---|---|---|
| `tg117-s24-promotion` | A private GitHub repository created for this session | Holds the workflows, the secret, and the runs, apart from the course repository |
| `promo_dev` | A bundle target | The Dev environment. Every merge to `main` deploys here |
| `promo_test` | A bundle target | The Test environment. Only a promotion deploys here |
| `s24-dev.yml` | A workflow, `S24 Dev` | Tests each change and deploys it to Dev |
| `s24-promote.yml` | A manual workflow, `S24 Promote to Test` | Takes one commit ID and deploys exactly that commit to Test |
| `s24_check_envs.py` | A small Python helper | Reads both environments and says whether they hold the same commit ID |

| Term | What it means |
|---|---|
| **Environment** | A separate place where the same application runs for a different purpose. Today: Dev and Test. |
| **Dev** | The environment that takes every merge. It is where a change is tried first. |
| **Test** | The environment that receives a release only by a deliberate promotion. |
| **Promotion** | Moving the same, already tried commit from one environment to the next. Nothing is rebuilt or edited on the way. |
| **Commit ID (SHA)** | The 40-character ID of one saved version of the code. |
| **Code names for a commit ID** | `GITHUB_SHA` (set by GitHub for each run), `release_sha` (the bundle variable and the job tag), `commit_id` and `COMMIT_ID` (the input of `S24 Promote to Test` and its script variable). All of them hold a commit ID. |
| **Target** | A named deployment destination in `databricks.yml`. |
| **Release 1, Release 2** | The commit that appears on `main` when each pull request merges. Git makes a new commit for the merge, so its ID differs from the commit you made on your branch. |
| **Runner** | The machine that runs a workflow job. Here it is `runs-on: ubuntu-latest`. |
| **Secret** | A sensitive value, such as a token. GitHub hides it in logs. |
| **Variable** | An ordinary setting, such as the workspace host. GitHub shows it. |
| **Gate** | The set of checks that must pass before a deployment. Here: the four promotion checks. |
| **`PROMO_ENABLED`** | A repository variable. `true` lets the workflows deploy. `false` makes them skip deployment. |

```mermaid
flowchart LR
 A[Merge to main] --> B[S24 Dev: tests]
 B --> C[Deploy to Dev, tagged with the commit ID]
 C -.->|you choose the commit ID| D[S24 Promote to Test]
 D --> E{Four checks pass?}
 E -- No --> F[Refused: Test unchanged]
 E -- Yes --> G[Deploy to Test, same commit ID]
```

A GitHub workflow is not a Databricks job. GitHub Actions runs the deployment commands. Databricks runs a job only when someone starts it. Nothing today starts a job, and the EcomSphere schedule stays **PAUSED**. Today does not change ingestion, transformations, watermarks, reconciliation, or the quality rules.

<details>
<summary><b>If you took Session 23: what changes</b></summary>

- You start from the finished Session 23 code, `s23-cd-github-actions/code`, in a new working folder with a new private repository.
- `databricks.yml` keeps `cd_lab` and gains two targets, `promo_dev` and `promo_test`. Each target holds its own catalog and prefix, so the workflow no longer passes them.
- The Session 23 workflow becomes `S24 Dev`, with one change: it deploys to `promo_dev`. A second workflow, `S24 Promote to Test`, is new.
- There is no separate connection check. The first Dev run proves the sign-in in its first step.
- The token, the pinned CLI version 0.298.0, and the paused schedule work as before.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | An isolated learning workspace. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Accounts | A GitHub account, with `gh auth login` already done, and your Databricks workspace account | github.com and your Databricks account |
| Tools | Git Bash, Python 3.10 or newer, GitHub CLI (`gh`), Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| Course clone | `/d/TG117/Projects/ecomsphere-databricks`, with the folder `s23-cd-github-actions/code` | Step 1 |
| Credential | A short-lived Databricks token for your lab identity | Step 5 |
| Data | No real business data. The jobs are deployed and never started. | — |

If your workspace does not allow tokens, stop at Step 5 and ask the trainer. Do not bypass the restriction. You can still follow Steps 7, 8, and 10–14 and see the tests run, but nothing deploys.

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

**Expected:** one line, such as `## main...origin/main`. If other lines follow, commit them on their own branch or run `git stash push -m "before-s24"` first.

3. Update `main` without a merge commit and check the source folder:

```bash
git switch main
git fetch origin
git merge --ff-only origin/main
ls -d s23-cd-github-actions/code
```

**Expected:** `Already up to date.` or a fast-forward, and the line `s23-cd-github-actions/code`. If you read `Not possible to fast-forward`, your local `main` has commits of its own. Stop and ask the trainer.

### Step 2 — Copy the baseline into a working folder

**Who:** you.  
**Starting state:** the course clone is up to date. `/d/TG117/Work/s24-promotion` does not exist, or exists and is empty.  
**Why:** a separate folder with its own repository means nothing you do today can clash with the course repository.

> [!WARNING]
> Do not create the working folder inside the course clone. The command stops if `code` already exists, so a repeat never overwrites your work.

1. In Git Bash, create the folder and make it a Git repository:

```bash
mkdir -p /d/TG117/Work/s24-promotion
cd /d/TG117/Work/s24-promotion
git init -b main
```

**Expected:** `Initialized empty Git repository` or `Reinitialized existing Git repository`.

2. Copy the Session 23 code into `code`:

```bash
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s23-cd-github-actions/code code
ls code
```

**Expected:** the names `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

### Step 3 — Check the baseline

**Who:** you.  
**Starting state:** `/d/TG117/Work/s24-promotion/code` is a copy of `s23-cd-github-actions/code`.  
**Why:** a complete baseline has 14 tests, a paused schedule, the `cd_lab` target, and no promotion targets. If anything is missing, you find out before you change a file.

1. In Git Bash, run the tests and check the schedule and the targets:

```bash
cd /d/TG117/Work/s24-promotion/code
python -X utf8 -m unittest discover -s tests -v
grep -A 3 '^      schedule:' resources/jobs.yml
grep -c '^  cd_lab:' databricks.yml
grep -c '^  promo_' databricks.yml
grep -c '^  release_sha:' databricks.yml
```

**Expected:** 14 tests and `OK`. The schedule block reads:

```yaml
      schedule:
        quartz_cron_expression: "0 0/30 * * * ?"
        timezone_id: Asia/Kolkata
        pause_status: PAUSED
```

The last three commands print `1`, `0`, and `1`: the `cd_lab` target exists, there is no promotion target yet, and the variable `release_sha` exists. If you see fewer than 14 tests, delete nothing. Compare `code` with `s23-cd-github-actions/code` and use **Start again**. Never lower the expected test count to keep going.

### Step 4 — Create your private repository

**Who:** you.  
**Starting state:** `/d/TG117/Work/s24-promotion` holds `code` and has no commit and no remote.  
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
cd /d/TG117/Work/s24-promotion
git add code
git commit -m "Start Session 24 from s23-cd-github-actions/code"
git log -1 --oneline
```

**Expected:** the last line reads `... Start Session 24 from s23-cd-github-actions/code`.

3. Check that your GitHub token may push workflow files:

```bash
gh auth status
```

**Expected:** the token scopes include `workflow`. If not, run `gh auth refresh -s workflow` and check again.

4. Create the private repository, add it as `origin`, and push:  
   *Run it from the working folder, so `gh` uses it and not the course repository.*

```bash
gh repo create tg117-s24-promotion --private --source=. --remote=origin --push
```

**Expected:** a link to `https://github.com/<your-user>/tg117-s24-promotion`. If the name already exists, use `tg117-s24-promotion-2` here and wherever the lesson says `tg117-s24-promotion`.

5. Check the repository:

```bash
gh repo view --json nameWithOwner,visibility --jq '.nameWithOwner + " " + .visibility'
git remote -v
```

**Expected:** `<your-user>/tg117-s24-promotion PRIVATE`, and `origin` pointing at it.

<details>
<summary><b>Do item 4 in the browser instead</b></summary>

1. In GitHub, select **+** (top right) → **New repository**.
2. Enter the name `tg117-s24-promotion` and select **Private**.
3. Leave **Add a README file**, **.gitignore**, and **license** off, then select **Create repository**.
4. In Git Bash, run `git remote add origin https://github.com/<your-user>/tg117-s24-promotion.git`, then `git push -u origin main`. Replace the placeholder first.

</details>

### Step 5 — Create a token

**Who:** you, with a workspace administrator if your policy needs one.  
**Starting state:** you can sign in on your laptop. A GitHub runner has no Databricks login.  
**Why:** a runner starts fresh, cannot open a browser, and needs its own authorized identity to deploy.

> [!CAUTION]
> Never paste a token into YAML, a notebook, a command, chat, or Git. Do not show the token screen while you share your screen.

> [!WARNING]
> If the token page is missing or the token is rejected, stop. Do not bypass the restriction. Do not export a cached browser-login token.

> [!NOTE]
> Create the token on the day of class. A token that has expired makes the first deploy fail with a 401 error.

1. In Git Bash, check your laptop sign-in:

```bash
databricks --version
databricks current-user me -p FREE -o json
```

**Expected:** a CLI version and your identity, with your `userName`. Do not share this output.

2. If your sign-in has expired, run `databricks auth login --profile FREE --host <your-workspace-url>`. Replace the placeholder first.
3. In Databricks, open the user menu (top right) → **Settings** → **Developer** → **Access tokens** → **Manage**.
4. Select **Generate new token** if the page shows it and your policy allows it.
5. Name the token `session24-promo-lab`.  
   *The name tells you which token to revoke in Step 23.*
6. Set a lifetime of two days, or the nearest value your workspace allows.
7. Copy the token into a password manager. You paste it in Step 6.

### Step 6 — Add the variables and the secret

**Who:** you.  
**Starting state:** your repository `tg117-s24-promotion` exists and has no variables or secrets. You have a token.  
**Why:** the runner cannot see your laptop. Variables hand it the settings, and one secret hands it the token.

1. In Git Bash, set the switch. It stays `false` until Step 15:

```bash
cd /d/TG117/Work/s24-promotion
gh variable set PROMO_ENABLED --body false
```

2. Set your Databricks user name. It lets the runner check who it is:

```bash
EXPECTED_USER="$(databricks current-user me -p FREE -o json | python -c 'import json,sys; print(json.load(sys.stdin)["userName"])')"
gh variable set PROMO_EXPECTED_USER --body "$EXPECTED_USER"
```

3. Set the workspace address. Copy the start of your workspace address from the browser, such as `https://<your-workspace>.cloud.databricks.com`. It has no `/` path after it. Replace the placeholder first:

```bash
gh variable set DATABRICKS_HOST --body "<your-workspace-address>"
```

> [!CAUTION]
> The token goes in **Secrets**, never in **Variables**. Variable values show in plain text.

4. Store the token as a secret. The prompt hides what you paste:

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

**Expected:** the variables `PROMO_ENABLED`, `PROMO_EXPECTED_USER`, and `DATABRICKS_HOST`, and the secret name `DATABRICKS_TOKEN`. GitHub never shows the secret value.

<details>
<summary><b>Do items 1–4 in the browser instead</b></summary>

1. In GitHub, open your repository `tg117-s24-promotion` → **Settings** → **Secrets and variables** → **Actions**.
2. Select the **Variables** tab, then **New repository variable**. Add `PROMO_ENABLED` with the value `false`, `PROMO_EXPECTED_USER` with your `userName`, and `DATABRICKS_HOST` with the workspace address.
3. Select the **Secrets** tab, then **New repository secret**. Name it `DATABRICKS_TOKEN`, paste the token, and select **Add secret**.
4. To change a variable later, select the pencil icon next to it. To delete a secret, select the bin icon next to it.

</details>

---

## Part A — Understand environments, promotion, and commit IDs

Read the tables, then do Step 7.

| Question | Session 23 | Today |
|---|---|---|
| Where does a merge go? | One place, `cd_lab` | Dev only |
| How does code reach the next place? | There is no next place | You promote one commit ID to Test |
| Who decides? | The merge decides | A person names the commit ID. The workflow checks it |
| What proves Dev and Test run the same code? | Nothing | The same commit ID on the jobs in both places |

| Rule of promotion | Why |
|---|---|
| Promote a commit ID, never a branch name | `main` moves with every merge. A commit ID never moves. |
| Never rebuild or edit between Dev and Test | Then what you tried in Dev is what Test receives. |
| Test only receives what Dev already holds | Dev is the place where a change is tried first. |
| Test only receives commits that are on `main` | A commit from a side branch can never reach Test. |
| The tests run again on the exact commit | A promotion does not trust an earlier run. |

| What differs between Dev and Test | Dev | Test |
|---|---|---|
| Target | `promo_dev` | `promo_test` |
| Catalog name | `cl_ex_24_dev` | `cl_ex_24_test` |
| Name prefix | `ecomsphere17_s24_dev` | `ecomsphere17_s24_test` |
| Job name starts with | `[s24-dev <you>]` | `[s24-test <you>]` |
| Workspace path ends with | `/promo_dev` | `/promo_test` |
| Commit ID | Whatever was merged last | Whatever you promoted |

The two environments share one workspace and one token today. A real team uses a separate workspace for each environment. The promotion rules stay the same.

### Step 7 — Look at a commit ID

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s24-promotion` on `main`. The repository has one commit.  
**Why:** every later step compares commit IDs. You see what one is before you use it.

1. In Git Bash, print the full commit ID of the latest commit, with its message:  
   *`%H` prints the full commit ID, which Git also calls the SHA. `%s` prints the message.*

```bash
cd /d/TG117/Work/s24-promotion
git log -1 --format='%H  %s'
```

**Expected:** 40 characters of letters and digits, two spaces, then `Start Session 24 from s23-cd-github-actions/code`.

2. Print the short form:

```bash
git rev-parse --short HEAD
```

**Expected:** the first 7 characters of the ID in item 1.

3. List the files that this commit holds:  
   *`head -5` keeps the first five lines.*

```bash
git show --stat --format='%H' HEAD | head -5
```

**Expected:** the same full ID, then file names under `code/`. One ID points to one exact set of files. Your own ID differs from the example in this lesson, because it belongs to your commit.

<details>
<summary><b>Where the commit ID comes from</b></summary>

Git computes the ID from the content of the files, the previous commit, the author, the time, and the message. Change any of them and the ID changes. That is why two environments with the same ID are known to hold the same code. A branch is only a name that points at one ID, and the name moves when a new commit is added.

</details>

---

## Part B — Add the Dev and Test targets

The bundle is the folder `code`. A **target** is one named destination for it. Today you add two.

| Command | What it does | Changes the workspace? | Runs a job? |
|---|---|---|---|
| `bundle validate` | Checks the files and your sign-in | No | No |
| `bundle deploy` | Uploads the files and creates or updates the jobs | Yes | No |
| `bundle run` | Starts a job | Creates a run | Yes |

Nothing in this lesson uses `bundle run`.

### Step 8 — Add the Dev and Test targets

**Who:** you.  
**Starting state:** you are in `/d/TG117/Work/s24-promotion` on `main`. `code/databricks.yml` has the targets `dev` and `cd_lab`, and no `promo_` target.  
**Why:** each environment keeps its own settings in its own target. Then a workflow cannot send Dev's catalog to Test by mistake.

1. In Git Bash, start a branch for the change:

```bash
cd /d/TG117/Work/s24-promotion
git switch -c s24-environments
```

**Expected:** `Switched to a new branch 's24-environments'`. If it says the branch exists, run `git switch s24-environments`.

> [!WARNING]
> Run the script in item 2 once. It stops if a promotion target already exists, so inspect the file instead of repeating it.

2. Run the script. It adds two targets to `code/databricks.yml`, and stops if the file does not have the expected shape:

```bash
cd /d/TG117/Work/s24-promotion/code
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
s = p.read_text(encoding='utf-8')
if '  promo_dev:' in s or '  promo_test:' in s:
    raise SystemExit('Promotion targets exist; inspect rather than repeat')
if s.count('targets:\n') != 1 or '  cd_lab:' not in s:
    raise SystemExit('Unexpected bundle structure; inspect databricks.yml')
if not s.rstrip().endswith('          enabled: true'):
    raise SystemExit('Unexpected baseline target; inspect databricks.yml')
s = s.rstrip() + '''
  promo_dev:
    mode: development
    variables:
      catalog: cl_ex_24_dev
      prefix: ecomsphere17_s24_dev
    presets:
      name_prefix: "[s24-dev ${workspace.current_user.short_name}] "
      tags:
        environment: dev
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
  promo_test:
    mode: development
    variables:
      catalog: cl_ex_24_test
      prefix: ecomsphere17_s24_test
    presets:
      name_prefix: "[s24-test ${workspace.current_user.short_name}] "
      tags:
        environment: test
        release_sha: ${var.release_sha}
    bundle:
      deployment:
        lock:
          enabled: true
'''
p.write_text(s, encoding='utf-8', newline='\n')
print('Added promo_dev and promo_test targets')
PY
```

**Expected:** `Added promo_dev and promo_test targets`.

3. Review the change:

```bash
git diff -- databricks.yml
```

**Expected:** the diff shows only the two new targets. The `dev` and `cd_lab` targets are unchanged.

4. Open `code/databricks.yml` in your editor. Find each key under `promo_dev` and read it:

   | Key in the file | What it does |
   |---|---|
   | `targets.promo_dev` | The Dev destination. |
   | `mode: development` | Prefixes names and keeps schedules paused. Both targets use it today. Production mode needs more settings, such as `run_as`, which are outside this lesson. |
   | `variables.catalog` and `variables.prefix` | The catalog and prefix for this environment. They replace the values you passed with `--var` in Session 23. |
   | `presets.name_prefix` | Puts `[s24-dev <you>]` in front of every job name. |
   | `presets.tags.environment` | Tags each job `dev`. You read it back in Step 16. Development mode also adds a tag named `dev` that holds your user name, so each job carries three tags. The script reads only the `environment` and `release_sha` tags. |
   | `presets.tags.release_sha` | Tags each job with the commit ID. `release_sha` is the code name for the commit ID. The workflow passes the value at deploy time. |
   | `bundle.deployment.lock.enabled` | Turns the deployment lock on for this automated target. |

5. Find the same keys under `promo_test`. Only the names `cl_ex_24_test`, `ecomsphere17_s24_test`, `[s24-test`, and `test` differ.

<details>
<summary><b>How a target's variables are used, and the tags</b></summary>

`databricks.yml` declares `catalog` and `prefix` at the top without a default. Each target gives them a value. When you run a bundle command with `-t promo_test`, the CLI uses the Test values. A value you pass with `--var` wins over the target's value, so the workflow passes only `release_sha`. The catalogs do not need to exist for a deployment. A job reads its catalog only when someone starts it, and nobody does today. Development mode may also add tags of its own. Read the `environment` tag, which this lesson sets.

</details>

### Step 9 — Validate both targets on your laptop

**Who:** you.  
**Starting state:** `code/databricks.yml` has the targets `promo_dev` and `promo_test`. You are in `/d/TG117/Work/s24-promotion/code`.  
**Why:** you catch mistakes on your laptop before GitHub runs anything with a credential.

> [!WARNING]
> Validate only. Do not deploy from your laptop, and never use `--force` or `--force-lock`.

1. In Git Bash, validate Dev:

```bash
cd /d/TG117/Work/s24-promotion/code
databricks bundle validate -t promo_dev -p FREE
```

**Expected:** `Target: promo_dev`, your workspace, a path ending in `/promo_dev`, and `Validation OK!`. Validation changes nothing in the workspace and starts no job.

2. Validate Test:

```bash
databricks bundle validate -t promo_test -p FREE
```

**Expected:** `Target: promo_test`, a path ending in `/promo_test`, and `Validation OK!`. The two paths differ, so the two deployments never share files.

3. If validation prints an error, read the first error line and open `code/databricks.yml` at that line. Run `git diff -- databricks.yml` to see what changed.  
   *A path or indentation error means the file differs from this lesson.*

---

## Part C — Build the workflows and release to Dev

You build two workflow files. Each part is a small command that adds one piece.

| File | Workflow name | Starts when | Does |
|---|---|---|---|
| `s24-dev.yml` | `S24 Dev` | A pull request or a push to `main` changes the code | Tests the code. On `main` it also deploys to Dev. |
| `s24-promote.yml` | `S24 Promote to Test` | You start it by hand and give a commit ID | Checks the ID, tests that commit, checks Dev holds it, then deploys it to Test. |

### Step 10 — Create the Dev workflow: triggers and tests

**Who:** you.  
**Starting state:** you are on `s24-environments`, in `/d/TG117/Work/s24-promotion`. `.github/workflows/s24-dev.yml` does not exist.  
**Why:** the triggers decide which events start a Dev release, and the `verify` job tests the exact commit that Dev would receive.

> [!WARNING]
> The command does not overwrite an existing file. If it prints a message, inspect that file instead.

1. In Git Bash, create the file with the triggers, the settings, and the `verify` job:

```bash
cd /d/TG117/Work/s24-promotion
if [ -e .github/workflows/s24-dev.yml ]; then
  echo "s24-dev.yml exists; inspect it instead of overwriting"
else
mkdir -p .github/workflows
cat > .github/workflows/s24-dev.yml <<'YAML'
name: S24 Dev

# A pull request or a push to main that changes the code starts this workflow. You can also start it by hand.
on:
  pull_request:
    branches: [main]
    paths: ['code/**', '.github/workflows/s24-dev.yml']
  push:
    branches: [main]
    paths: ['code/**', '.github/workflows/s24-dev.yml']
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: s24-dev-${{ github.ref }}
  cancel-in-progress: false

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
YAML
fi
```

**Expected:** a new file `.github/workflows/s24-dev.yml`.

2. Open `.github/workflows/s24-dev.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `on: pull_request` | Runs the tests when you open a pull request. It never deploys. |
   | `on: push: branches: [main]` | A merge to `main` starts the workflow. |
   | `paths` | Only a change inside `code/` or in this file starts it. |
   | `workflow_dispatch` | You can start it by hand. |
   | `permissions: contents: read` | The GitHub token reads the repository and nothing more. |
   | `concurrency` | Runs in the same group wait for each other, and GitHub keeps only the newest waiting run. `cancel-in-progress: false` never cancels a run that is already deploying. |
   | `jobs: verify` | The first job. It tests the code before any deployment. |
   | `defaults.run.working-directory: code` | Every `run` step starts inside `code`. |
   | `uses: actions/checkout@v6` | Downloads the exact commit of this run. `@v6` matches Session 23. Newer major versions may exist, and the pin is a choice. |
   | `run: python -X utf8 -m unittest ...` | Runs the 14 tests. A failing test fails the job. |

### Step 11 — Add the Dev deploy job

**Who:** you.  
**Starting state:** `s24-dev.yml` has a `verify` job and no `deploy_dev` job.  
**Why:** this job holds the credential and the deployment commands. Two conditions guard it, and it tags the jobs with the commit ID it deployed.

> [!IMPORTANT]
> `PROMO_ENABLED` turns deployment on or off. It does not protect secrets: anyone who can change workflows can reach them. Protect `main` and limit who can write. Never give deployment credentials to forks or pull requests.

> [!WARNING]
> The command stops if the file already has a `deploy_dev:` job.

1. In Git Bash, add the `deploy_dev` job to the end of the file:

```bash
cd /d/TG117/Work/s24-promotion
grep -q '^  deploy_dev:' .github/workflows/s24-dev.yml && echo "deploy_dev job already exists; inspect the file" || cat >> .github/workflows/s24-dev.yml <<'YAML'

  deploy_dev:
    name: Deploy to Dev
    needs: verify
    if: success() && github.ref == 'refs/heads/main' && vars.PROMO_ENABLED == 'true'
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
      - name: Sign in, validate and deploy to Dev
        shell: bash
        env:
          DATABRICKS_AUTH_TYPE: pat
          DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
          EXPECTED_USER: ${{ vars.PROMO_EXPECTED_USER }}
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing DATABRICKS_HOST variable}"
          : "${DATABRICKS_TOKEN:?Missing DATABRICKS_TOKEN secret}"
          : "${EXPECTED_USER:?Missing PROMO_EXPECTED_USER variable}"
          test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
          databricks --version
          echo '1. Check the identity'
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          echo "2. Validate Dev for commit $GITHUB_SHA"
          databricks bundle validate -t promo_dev --var="release_sha=$GITHUB_SHA"
          echo '3. Deploy Dev'
          databricks bundle deploy -t promo_dev --var="release_sha=$GITHUB_SHA"
          echo '4. Show the deployed resources'
          databricks bundle summary -t promo_dev --var="release_sha=$GITHUB_SHA"
      - name: Write the release summary
        run: |
          {
            echo '### EcomSphere deployed to Dev'
            echo "- Commit ID (SHA): \`$GITHUB_SHA\`"
            echo '- Target: `promo_dev`'
            echo '- Next: promote this commit ID to Test'
          } >> "$GITHUB_STEP_SUMMARY"
YAML
```

2. Optional: check that the file is valid YAML and that `deploy_dev` depends on `verify`:

```bash
python -X utf8 -c "import yaml; d=yaml.safe_load(open('.github/workflows/s24-dev.yml', encoding='utf-8')); print(list(d['jobs'])); print(d['jobs']['deploy_dev']['needs'])"
```

**Expected:** `['verify', 'deploy_dev']` and `verify`. If you read `No module named 'yaml'`, skip this item. GitHub reports YAML errors when the workflow runs.

3. Open the file in your editor. Find each key under `jobs.deploy_dev` and read it:

   | Key in the file | What it does |
   |---|---|
   | `needs: verify` | Deploy waits for verify. If verify fails, deploy is skipped. |
   | `if: success() && github.ref == 'refs/heads/main' && vars.PROMO_ENABLED == 'true'` | Deploy runs only when verify passed, the ref is `main`, and the switch is on. A pull request never deploys. |
   | `uses: databricks/setup-cli@v1.31.0` with `version: 0.298.0` | Installs the same CLI version as your laptop. |
   | `env` | Gives this one step the host, the token, and the expected user. No other step has the token. |
   | `$GITHUB_SHA` | The commit ID that GitHub gives this run. `release_sha` stores it on the Dev jobs. |
   | `test "$(git rev-parse HEAD)" = "$GITHUB_SHA"` | Stops if the downloaded code is not the commit that started the run. |
   | `-t promo_dev` | Every command in this job acts on Dev and on nothing else. |
   | `$GITHUB_STEP_SUMMARY` | Text appended here appears on the run page. |

<details>
<summary><b>Why the CLI version is pinned</b></summary>

Each deployment saves state files. A newer CLI can write a state version that an older CLI cannot read. `@v1.31.0` is the version of the setup action. `version: 0.298.0` is the version of the Databricks CLI that it installs. Without the `version` line, the action installs its own default CLI, 1.31.0. That CLI writes a newer state format than the CLI on your laptop can read (`state version 3 is newer than supported version 2`). Pinning 0.298.0 avoids this. If your laptop CLI is older than 0.298.0, update it before class.

</details>

### Step 12 — Create the promotion workflow: input and checks

**Who:** you.  
**Starting state:** `.github/workflows/s24-promote.yml` does not exist.  
**Why:** the promotion workflow takes the commit ID as an input and refuses a bad one before it uses any credential.

> [!WARNING]
> The command does not overwrite an existing file. If it prints a message, inspect that file instead.

1. In Git Bash, create the file with the input, the settings, and the first checks:

```bash
cd /d/TG117/Work/s24-promotion
if [ -e .github/workflows/s24-promote.yml ]; then
  echo "s24-promote.yml exists; inspect it instead of overwriting"
else
mkdir -p .github/workflows
cat > .github/workflows/s24-promote.yml <<'YAML'
name: S24 Promote to Test

# Manual only. You give the commit ID (SHA) to promote. A branch name is never accepted.
on:
  workflow_dispatch:
    inputs:
      commit_id:
        description: 'Full 40-character commit ID (SHA) that Dev holds'
        type: string
        required: true

permissions:
  contents: read

concurrency:
  group: s24-promote-test
  cancel-in-progress: false

jobs:
  promote:
    name: Promote to Test
    if: github.ref == 'refs/heads/main' && vars.PROMO_ENABLED == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - name: Check the commit ID format
        env:
          COMMIT_ID: ${{ inputs.commit_id }}
        run: |
          set -euo pipefail
          if ! [[ "$COMMIT_ID" =~ ^[0-9a-f]{40}$ ]]; then
            echo "Enter the full 40-character commit ID, not a branch name or a short ID."
            exit 1
          fi
      - name: Checkout the commit to promote
        uses: actions/checkout@v6
        with:
          ref: ${{ inputs.commit_id }}
          fetch-depth: 0
          persist-credentials: false
      - name: Check the commit is on main
        env:
          COMMIT_ID: ${{ inputs.commit_id }}
        run: |
          set -euo pipefail
          test "$(git rev-parse HEAD)" = "$COMMIT_ID"
          if ! git merge-base --is-ancestor "$COMMIT_ID" origin/main; then
            echo "This commit is not on main. Only commits merged to main can reach Test."
            exit 1
          fi
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'
      - name: Run application tests on this commit
        working-directory: code
        run: python -X utf8 -m unittest discover -s tests -v
YAML
fi
```

**Expected:** a new file `.github/workflows/s24-promote.yml`.

2. Open `.github/workflows/s24-promote.yml` in your editor. Find each key and read it:

   | Key in the file | What it does |
   |---|---|
   | `on: workflow_dispatch: inputs: commit_id` | The workflow starts only by hand, and it needs a commit ID. |
   | `concurrency: group: s24-promote-test` | A second promotion waits for the one that is running. If several wait, GitHub keeps only the newest waiting run. |
   | `if: github.ref == 'refs/heads/main' && vars.PROMO_ENABLED == 'true'` | The job runs only when you start the workflow on `main` and the switch is on. Another branch is skipped. |
   | `COMMIT_ID: ${{ inputs.commit_id }}` | Passes the input to the script as an environment variable. The script never has the text pasted into it. |
   | `=~ ^[0-9a-f]{40}$` | Accepts only 40 characters of lowercase letters `a`–`f` and digits. A short ID or a branch name fails here. |
   | `ref: ${{ inputs.commit_id }}` | Checks out exactly that commit, not whatever `main` holds now. |
   | `fetch-depth: 0` | Downloads the full history, so the next step can look at `main`. |
   | `git merge-base --is-ancestor` | Succeeds only if the commit is part of `main`. |

<details>
<summary><b>Why the input goes through an environment variable</b></summary>

Text in `${{ ... }}` is pasted into the script before the shell reads it. If a person typed shell commands as the input, they would run. An environment variable carries the text as data. The format check then refuses anything that is not 40 hexadecimal characters.

</details>

### Step 13 — Add the Test deployment to the promotion workflow

**Who:** you.  
**Starting state:** `s24-promote.yml` has the checks and the tests, and no sign-in step.  
**Why:** this step holds the credential. It deploys to Test only if Dev already holds the same commit ID.

> [!WARNING]
> The command stops if the file already has an `Install Databricks CLI` step.

1. In Git Bash, add the deployment steps to the end of the file:

```bash
cd /d/TG117/Work/s24-promotion
grep -q 'Install Databricks CLI' .github/workflows/s24-promote.yml && echo "deployment steps already exist; inspect the file" || cat >> .github/workflows/s24-promote.yml <<'YAML'
      - name: Install Databricks CLI
        uses: databricks/setup-cli@v1.31.0
        with:
          version: 0.298.0
      - name: Sign in, check Dev, validate and deploy to Test
        working-directory: code
        shell: bash
        env:
          DATABRICKS_AUTH_TYPE: pat
          DATABRICKS_HOST: ${{ vars.DATABRICKS_HOST }}
          DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}
          EXPECTED_USER: ${{ vars.PROMO_EXPECTED_USER }}
          COMMIT_ID: ${{ inputs.commit_id }}
        run: |
          set -euo pipefail
          : "${DATABRICKS_HOST:?Missing DATABRICKS_HOST variable}"
          : "${DATABRICKS_TOKEN:?Missing DATABRICKS_TOKEN secret}"
          : "${EXPECTED_USER:?Missing PROMO_EXPECTED_USER variable}"
          databricks --version
          echo '1. Check the identity'
          databricks current-user me -o json | python3 -c 'import json, os, sys; user=json.load(sys.stdin).get("userName"); sys.exit("Unexpected Databricks identity") if user != os.environ["EXPECTED_USER"] else print("Databricks identity verified")'
          echo '2. Check that Dev holds this commit ID'
          databricks bundle summary -t promo_dev -o json > "$RUNNER_TEMP/dev-summary.json"
          for JOB in ecomsphere_pipeline ecomsphere_reset; do
            JOB_ID="$(python3 -c 'import json, sys; jobs = json.load(open(sys.argv[1])).get("resources", {}).get("jobs", {}); print(jobs.get(sys.argv[2], {}).get("id", ""))' "$RUNNER_TEMP/dev-summary.json" "$JOB")"
            if [ -z "$JOB_ID" ]; then
              echo "Dev has no deployment yet. Merge a release to Dev first."
              exit 1
            fi
            DEV_ID="$(databricks jobs get "$JOB_ID" -o json | python3 -c 'import json, sys; print(json.load(sys.stdin).get("settings", {}).get("tags", {}).get("release_sha", "none"))')"
            echo "Dev $JOB holds commit $DEV_ID"
            if [ "$DEV_ID" != "$COMMIT_ID" ]; then
              echo "Dev does not hold $COMMIT_ID. Test only receives what Dev holds."
              exit 1
            fi
          done
          echo "3. Validate Test for commit $COMMIT_ID"
          databricks bundle validate -t promo_test --var="release_sha=$COMMIT_ID"
          echo '4. Deploy Test'
          databricks bundle deploy -t promo_test --var="release_sha=$COMMIT_ID"
          echo '5. Show the deployed resources'
          databricks bundle summary -t promo_test --var="release_sha=$COMMIT_ID"
      - name: Write the promotion summary
        env:
          COMMIT_ID: ${{ inputs.commit_id }}
        run: |
          {
            echo '### EcomSphere promoted to Test'
            echo "- Commit ID (SHA): \`$COMMIT_ID\`"
            echo '- Target: `promo_test`'
          } >> "$GITHUB_STEP_SUMMARY"
YAML
```

2. Optional: check that the file is valid YAML and has one job:

```bash
python -X utf8 -c "import yaml; d=yaml.safe_load(open('.github/workflows/s24-promote.yml', encoding='utf-8')); print(list(d['jobs'])); print(len(d['jobs']['promote']['steps']))"
```

**Expected:** `['promote']` and `8`. If you read `No module named 'yaml'`, skip this item. GitHub reports YAML errors when the workflow runs.

3. Open the file in your editor. Find each key in the steps **Install Databricks CLI** and **Sign in, check Dev, validate and deploy to Test**, and read it:

   | Key in the file | What it does |
   |---|---|
   | `uses: databricks/setup-cli@v1.31.0` with `version: 0.298.0` | Installs the same CLI version as your laptop and the Dev workflow. |
   | `working-directory: code` | The bundle commands run inside the commit you checked out. |
   | `env` | Gives this one step the host, the token, the expected user, and the commit ID. |
   | `bundle summary -t promo_dev -o json` | Reads which jobs Dev holds. |
   | `jobs get "$JOB_ID"` | Reads the deployed settings of one Dev job, including its `release_sha` tag. |
   | `[ "$DEV_ID" != "$COMMIT_ID" ]` | The gate. Dev must hold the commit ID you named, on both jobs. |
   | `bundle deploy -t promo_test --var="release_sha=$COMMIT_ID"` | Deploys the checked-out commit to Test and tags the Test jobs with its ID. |
   | `set -euo pipefail` | Stops at the first failure, so a refused check never reaches `bundle deploy`. |

<details>
<summary><b>Which file does the promotion run?</b></summary>

A manual run uses the workflow file from the branch you start it on. The job refuses to run on any branch except `main`, so the promotion rules always come from `main`. The commit you name decides which code and which `databricks.yml` the CLI deploys. So the application, and the settings of the Dev and Test targets, come from the commit you chose.

</details>

### Step 14 — Open the pull request for Release 1

**Who:** you.  
**Starting state:** you are on `s24-environments`. Three files are uncommitted: `code/databricks.yml`, `.github/workflows/s24-dev.yml`, and `.github/workflows/s24-promote.yml`. `PROMO_ENABLED` is `false`. Both targets passed `bundle validate` in Step 9.  
**Why:** the pull request runs the 14 tests before the merge. Deploy is skipped there, so no credential is used.

1. In Git Bash, list the uncommitted files:

```bash
cd /d/TG117/Work/s24-promotion
git status --short -uall
```

**Expected:** exactly these three lines:

```text
 M code/databricks.yml
?? .github/workflows/s24-dev.yml
?? .github/workflows/s24-promote.yml
```

2. Stage the three files:

```bash
git add code/databricks.yml .github/workflows/s24-dev.yml .github/workflows/s24-promote.yml
```

3. Check the staged files:  
   *`--check` finds whitespace mistakes. `--stat` lists what the commit will hold.*

```bash
git diff --cached --check
git diff --cached --stat
```

**Expected:** no warning from `--check`, and `--stat` lists exactly three files.

4. Commit:

```bash
git commit -m "Session 24: Add Dev and Test environments and promotion"
```

5. Push the branch:

```bash
git push -u origin s24-environments
```

6. Create the pull request. If the pull request already exists, open it instead of creating a duplicate:

```bash
gh pr create --base main --head s24-environments \
  --title "Session 24: Dev and Test environments" \
  --body "Add promo_dev and promo_test targets, a Dev workflow, and a promotion workflow. Keep schedules paused."
```

**Expected:** a link to the pull request.

7. Wait for the checks and read the result:

```bash
gh pr checks --watch
```

**Expected:** two check lines. **Verify release** shows `pass`. **Deploy to Dev** shows `skipping`, because a pull request never deploys. If you read `no checks reported`, wait ten seconds and run the command again. To see the 14 tests, open the run on GitHub and expand the step **Run application tests**.

*Web: open the pull request → **Checks** tab.*

### Step 15 — Merge Release 1 and watch Dev deploy

**Who:** you.  
**Starting state:** the pull request is open and **Verify release** is green. `PROMO_ENABLED` is `false`. Dev and Test hold nothing.  
**Why:** the merge is the trigger. The workflow tests and deploys to Dev without you running `bundle deploy`. This merge is Release 1.

1. In Git Bash, turn the switch on:  
   *The merge deploys to Dev as soon as it lands.*

```bash
cd /d/TG117/Work/s24-promotion
gh variable set PROMO_ENABLED --body true
```

2. Merge the pull request:

```bash
gh pr merge --merge --delete-branch
```

**Expected:** the pull request is merged, and your local copy returns to `main`.

*Web: open the pull request → **Merge pull request** → **Confirm merge**.*

3. Read the commit ID of Release 1 and find the run that tests it:  
   *Release 1 is the merge commit on `main`. It differs from the commit you made on your branch in item 4 of Step 14. The loop waits until GitHub lists the run.*

```bash
RELEASE_1="$(gh pr list --state merged --head s24-environments --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 1 commit ID: $RELEASE_1"
echo "Release 1 short form: ${RELEASE_1:0:7}"
RUN_ID=""
for i in $(seq 1 20); do
  RUN_ID="$(gh run list --workflow s24-dev.yml --branch main --json databaseId,headSha --jq ".[] | select(.headSha == \"$RELEASE_1\") | .databaseId" | head -1)"
  [ -n "$RUN_ID" ] && break
  sleep 3
done
echo "Run: $RUN_ID"
```

**Expected:** a 40-character commit ID, its 7-character short form, and `Run:` followed by a number. If the number is missing, wait ten seconds and run the block again.

4. Wait for the run:

```bash
gh run watch "$RUN_ID" --exit-status
```

**Expected:** the run ends with a green check.

5. In GitHub, open your repository's **Actions** tab, select **S24 Dev** in the left list, and select the top run. Expand each step and compare:

   | Step | Result |
   |---|---|
   | Verify release | Green. 14 tests pass |
   | Install Databricks CLI | Installed |
   | Sign in, validate and deploy to Dev | `Databricks identity verified`, then `Validation OK!`, then the deployment, then a summary |

6. On the run page, select **Summary** (top left) and scroll down.

**Expected:** the heading `EcomSphere deployed to Dev` and the 40-character commit ID of Release 1.

If the run is red, find the message in the Troubleshooting table. Do not paste logs that hold credentials, and do not claim a deployment.

---

## Part D — Promote Release 1 to Test

Dev now holds Release 1. Test holds nothing. You move Release 1 forward by naming its commit ID.

### Step 16 — Compare Dev and Test

**Who:** you.  
**Starting state:** the Dev run is green. Test has never been deployed.  
**Why:** one small script reads the deployed jobs in both environments. You use it four more times, so you create it once, outside the repository.

> [!NOTE]
> The script only reads. It runs `bundle summary` and `jobs get`, which change nothing in the workspace.

1. In Git Bash, create the script. For each environment it reads the deployed jobs, prints their environment, catalog, prefix, commit ID, and schedule, and then says whether the two environments hold the same commit ID:

```bash
cat > /d/TG117/Work/s24_check_envs.py <<'PY'
"""Compare the deployed jobs of the Dev and Test environments by commit ID (SHA)."""
import json
import os
import subprocess
import sys

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "FREE")
ENVIRONMENTS = [("Dev", "promo_dev"), ("Test", "promo_test")]
expected = sys.argv[1] if len(sys.argv) > 1 else None


def databricks(*args):
    run = subprocess.run(["databricks", *args, "-p", PROFILE, "-o", "json"],
                         capture_output=True, text=True)
    if run.returncode == 0 and run.stdout.strip():
        return json.loads(run.stdout), ""
    return None, (run.stderr.strip().splitlines() or ["no output"])[0]


found = {}
for label, target in ENVIRONMENTS:
    print(f"== {label} ({target})")
    summary, error = databricks("bundle", "summary", "-t", target)
    jobs = ((summary or {}).get("resources") or {}).get("jobs") or {}
    ids = [job["id"] for job in jobs.values() if job.get("id")]
    if not ids:
        print("   not deployed yet")
        if error:
            print(f"   CLI said   : {error}")
        found[label] = None
        continue
    shas = set()
    for job_id in ids:
        job, _ = databricks("jobs", "get", str(job_id))
        settings = (job or {}).get("settings", {})
        tags = settings.get("tags", {})
        sha = tags.get("release_sha", "none")
        shas.add(sha)
        params = {}
        for task in settings.get("tasks", []):
            params = task.get("notebook_task", {}).get("base_parameters", {})
            if "catalog" in params:
                break
        print(f"   job        : {settings.get('name')}")
        print(f"   environment: {tags.get('environment', 'none')}")
        print(f"   catalog    : {params.get('catalog', 'none')}")
        print(f"   prefix     : {params.get('prefix', 'none')}")
        print(f"   commit ID  : {sha}")
        print(f"   schedule   : {settings.get('schedule', {}).get('pause_status', 'no schedule')}")
    found[label] = shas.pop() if len(shas) == 1 else "MIXED"

print("== Result")
dev, test = found["Dev"], found["Test"]
if "MIXED" in (dev, test):
    print("MIXED: the jobs of one environment carry different commit IDs. Do not trust this deployment.")
elif dev is None or test is None:
    print("Not both deployed yet. Dev:", (dev or "none")[:7], " Test:", (test or "none")[:7])
elif dev == test:
    print(f"SAME: Dev and Test both hold commit {dev[:7]}")
else:
    print(f"DIFFERENT: Dev holds {dev[:7]}, Test holds {test[:7]}")
if expected:
    print(f"Dev holds the commit you expected: {'yes' if dev == expected else 'NO'}")
PY
```

**Expected:** no output. The file `/d/TG117/Work/s24_check_envs.py` exists.

2. Run it from the `code` folder. Pass the commit ID of Release 1, so it also checks that Dev holds it:

```bash
cd /d/TG117/Work/s24-promotion/code
export DATABRICKS_CONFIG_PROFILE=FREE
RELEASE_1="$(gh pr list --state merged --head s24-environments --json mergeCommit --jq '.[0].mergeCommit.oid')"
python -X utf8 /d/TG117/Work/s24_check_envs.py "$RELEASE_1"
```

**Expected:** Dev shows two jobs, and Test is not deployed. The two Dev jobs can appear in either order:

```text
== Dev (promo_dev)
   job        : [s24-dev <you>] ecomsphere-session17-pipeline
   environment: dev
   catalog    : cl_ex_24_dev
   prefix     : ecomsphere17_s24_dev
   commit ID  : <the 40 characters of Release 1>
   schedule   : PAUSED
   job        : [s24-dev <you>] ecomsphere-session17-reset
   environment: dev
   catalog    : cl_ex_24_dev
   prefix     : ecomsphere17_s24_dev
   commit ID  : <the 40 characters of Release 1>
   schedule   : no schedule
== Test (promo_test)
   not deployed yet
== Result
Not both deployed yet. Dev: <7 characters of Release 1>  Test: none
Dev holds the commit you expected: yes
```

This proves that Dev carries Release 1 on both jobs and that the schedule is paused. If a line `CLI said` follows `not deployed yet`, read it: your sign-in may have expired.

<details>
<summary><b>What the commit ID on a job proves</b></summary>

The tag ties the deployed job settings to one Git commit. It is a traceability marker, not a cryptographic proof. It does not say that any table came from that release. Tables change only when a job runs.

</details>

### Step 17 — Promote Release 1 to Test

**Who:** you.  
**Starting state:** Dev holds Release 1. Test holds nothing. `PROMO_ENABLED` is `true`.  
**Why:** this is the promotion. You name the commit ID, and the workflow tests that commit, checks Dev, and deploys it to Test.

> [!WARNING]
> The workflow refuses a short ID and a branch name. It needs the full 40-character commit ID.

1. In Git Bash, read the commit ID of Release 1:

```bash
cd /d/TG117/Work/s24-promotion
RELEASE_1="$(gh pr list --state merged --head s24-environments --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "$RELEASE_1"
```

**Expected:** one line of 40 characters.

2. Start the promotion with that commit ID:  
   *`OLD_ID` remembers the latest promotion run, so the next item can tell the new run from an old one.*

```bash
OLD_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
gh workflow run s24-promote.yml --ref main -f commit_id="$RELEASE_1"
```

**Expected:** a line such as `Created workflow_dispatch event for s24-promote.yml at main`. If `gh` cannot find the workflow, wait ten seconds and run only this block again.

*Web: your repository → **Actions** → **S24 Promote to Test** → **Run workflow** → paste the 40-character ID from item 1 → **Run workflow**.*

3. Wait for the new run and watch it:

```bash
RUN_ID="$OLD_ID"
for i in $(seq 1 20); do
  sleep 3
  RUN_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
  [ "$RUN_ID" != "$OLD_ID" ] && break
done
if [ "$RUN_ID" = "$OLD_ID" ]; then echo "GitHub has not listed the new run yet. Wait ten seconds and run this block again."; else gh run watch "$RUN_ID" --exit-status; fi
```

**Expected:** the run ends with a green check.

4. In GitHub, open your repository's **Actions** tab, select **S24 Promote to Test** in the left list, and select the top run. Expand each step and compare:

   | Step | Result |
   |---|---|
   | Check the commit ID format | Green |
   | Checkout the commit to promote | The commit you named |
   | Check the commit is on main | Green |
   | Run application tests on this commit | 14 tests pass |
   | Sign in, check Dev, validate and deploy to Test | `Databricks identity verified`, `Dev ecomsphere_pipeline holds commit <ID>`, the same for `ecomsphere_reset`, then `Validation OK!` and the deployment |

5. On the run page, select **Summary** (top left) and scroll down.

**Expected:** the heading `EcomSphere promoted to Test` and the 40-character commit ID of Release 1.

### Step 18 — Prove that Dev and Test hold the same commit

**Who:** you.  
**Starting state:** the promotion run is green.  
**Why:** a green run is not proof. The deployed jobs are. You read both environments and compare their commit IDs.

1. In Git Bash, run the script from the `code` folder:

```bash
cd /d/TG117/Work/s24-promotion/code
export DATABRICKS_CONFIG_PROFILE=FREE
RELEASE_1="$(gh pr list --state merged --head s24-environments --json mergeCommit --jq '.[0].mergeCommit.oid')"
python -X utf8 /d/TG117/Work/s24_check_envs.py "$RELEASE_1"
```

**Expected:** four jobs. Under Dev you read `environment: dev` and the catalog `cl_ex_24_dev`. Under Test you read `environment: test` and the catalog `cl_ex_24_test`. All four jobs show the 40 characters of Release 1, and the pipeline jobs show `PAUSED`. The result reads:

```text
== Result
SAME: Dev and Test both hold commit <7 characters of Release 1>
Dev holds the commit you expected: yes
```

This proves that Test runs the same commit as Dev, with its own catalog and names.

> [!WARNING]
> Do not select **Run now** on any job. Promotion deploys the jobs. Starting one is a separate action.

2. In Databricks, select **Jobs & Pipelines** in the left sidebar and type `[s24-` in the search box.

**Expected:** four jobs. Two names start with `[s24-dev` and two with `[s24-test`.

<details>
<summary><b>What is the same and what differs</b></summary>

| Same in Dev and Test | Different in Dev and Test |
|---|---|
| The code and the job definitions | The catalog and the prefix |
| The commit ID | The job names and the workspace path |
| The paused schedule | The `environment` tag |

Test received the code of Release 1 directly from Git. Nothing was copied from Dev.

</details>

---

## Part E — Release 2 and refused promotions

Dev keeps taking merges. Test only moves when you promote. You ship a second release, see the two environments drift apart, and then see the workflow refuse two bad promotions.

### Step 19 — Merge Release 2 to Dev

**Who:** you.  
**Starting state:** you are on `main`. Dev and Test both hold Release 1. `PROMO_ENABLED` is `true`.  
**Why:** a second merge moves Dev ahead. The change is one blank line and one note line, so only the commit ID changes. That is what you track.

1. In Git Bash, start a branch and add the note to `code/README.md`:  
   *Pull first, so your branch starts from the merged Release 1. The guard stops a repeat from adding the note twice.*

```bash
cd /d/TG117/Work/s24-promotion
git switch main
git pull --ff-only
git switch -c s24-release-2
grep -q 'Release 2 note' code/README.md || printf '\nRelease 2 note: promoted from Dev to Test in Session 24.\n' >> code/README.md
git diff --stat
```

**Expected:** `code/README.md` with 2 insertions.

2. Commit the note:

```bash
git add code/README.md
git commit -m "Session 24: Release 2 note"
```

3. Push the branch and create the pull request:

```bash
git push -u origin s24-release-2
gh pr create --base main --head s24-release-2 \
  --title "Session 24: Release 2" \
  --body "A one-line notes change, to move Dev ahead of Test."
```

**Expected:** a link to the pull request.

4. Merge the pull request:  
   *The tests run again on `main` before Dev deploys.*

```bash
gh pr merge --merge --delete-branch
```

**Expected:** the pull request is merged, and your local copy returns to `main`.

5. Read the commit ID of Release 2 and find the run that tests it:

```bash
RELEASE_2="$(gh pr list --state merged --head s24-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
echo "Release 2 commit ID: $RELEASE_2"
echo "Release 2 short form: ${RELEASE_2:0:7}"
RUN_ID=""
for i in $(seq 1 20); do
  RUN_ID="$(gh run list --workflow s24-dev.yml --branch main --json databaseId,headSha --jq ".[] | select(.headSha == \"$RELEASE_2\") | .databaseId" | head -1)"
  [ -n "$RUN_ID" ] && break
  sleep 3
done
echo "Run: $RUN_ID"
```

**Expected:** a 40-character commit ID that differs from Release 1, its 7-character short form, and `Run:` followed by a number. If the number is missing, wait ten seconds and run the block again.

6. Wait for the run:

```bash
gh run watch "$RUN_ID" --exit-status
```

**Expected:** the run ends with a green check. **Deploy to Dev** ran.

### Step 20 — Prove that Dev moved ahead and Test did not

**Who:** you.  
**Starting state:** the Release 2 run is green. Test has had no promotion since Release 1.  
**Why:** this is what a promotion gate buys you. Dev takes every change, and Test holds a release that you chose.

1. In Git Bash, run the script from the `code` folder:

```bash
cd /d/TG117/Work/s24-promotion/code
export DATABRICKS_CONFIG_PROFILE=FREE
RELEASE_2="$(gh pr list --state merged --head s24-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
python -X utf8 /d/TG117/Work/s24_check_envs.py "$RELEASE_2"
```

**Expected:** the two Dev jobs show the 40 characters of Release 2. The two Test jobs show the 40 characters of Release 1. The result reads:

```text
== Result
DIFFERENT: Dev holds <7 characters of Release 2>, Test holds <7 characters of Release 1>
Dev holds the commit you expected: yes
```

This proves that Dev took Release 2 by itself and that Test stayed where it was.

<details>
<summary><b>Why Test must not follow Dev automatically</b></summary>

If Test took every merge, it would only repeat Dev with a delay. Test exists so that a person can pick a release, hold it still, and check it while Dev keeps changing. The commit ID makes that visible: Test keeps its ID until you promote a new one.

</details>

### Step 21 — Try two promotions that must fail

**Who:** you.  
**Starting state:** Dev holds Release 2. Test holds Release 1.  
**Why:** a gate you have never seen refuse anything is a gate you cannot trust. You send two bad commit IDs and read where each one stops.

> [!NOTE]
> Both runs are meant to fail. After each one, Test is unchanged. GitHub may email you about the two red runs. That is expected.

1. In Git Bash, start a promotion with a short commit ID:  
   *`${RELEASE_2:0:7}` keeps the first 7 characters. The workflow needs 40.*

```bash
cd /d/TG117/Work/s24-promotion
RELEASE_2="$(gh pr list --state merged --head s24-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
OLD_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
gh workflow run s24-promote.yml --ref main -f commit_id="${RELEASE_2:0:7}"
```

**Expected:** a line such as `Created workflow_dispatch event for s24-promote.yml at main`.

2. Wait for the new run and watch it:

```bash
RUN_ID="$OLD_ID"
for i in $(seq 1 20); do
  sleep 3
  RUN_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
  [ "$RUN_ID" != "$OLD_ID" ] && break
done
if [ "$RUN_ID" = "$OLD_ID" ]; then echo "GitHub has not listed the new run yet. Wait ten seconds and run this block again."; else gh run watch "$RUN_ID" --exit-status || echo "The run failed, as planned"; fi
```

**Expected:** `The run failed, as planned`. The step **Check the commit ID format** is red. Every later step was skipped, so no sign-in ran.

3. Read why the run stopped:  
   *`grep -v 'echo '` hides the script lines that GitHub prints above the output.*

```bash
gh run view "$RUN_ID" --log-failed | grep -E 'Enter the full|holds commit|Test only receives' | grep -v 'echo '
```

**Expected:** one line that ends with `Enter the full 40-character commit ID, not a branch name or a short ID.`

*Web: **Actions** → the red run → expand the red step.*

4. Start a promotion with the full commit ID of Release 1. It is a valid commit on `main` and its tests pass, but Dev no longer holds it:

```bash
RELEASE_1="$(gh pr list --state merged --head s24-environments --json mergeCommit --jq '.[0].mergeCommit.oid')"
OLD_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
gh workflow run s24-promote.yml --ref main -f commit_id="$RELEASE_1"
```

**Expected:** a line such as `Created workflow_dispatch event for s24-promote.yml at main`.

5. Wait for the new run and watch it:

```bash
RUN_ID="$OLD_ID"
for i in $(seq 1 20); do
  sleep 3
  RUN_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
  [ "$RUN_ID" != "$OLD_ID" ] && break
done
if [ "$RUN_ID" = "$OLD_ID" ]; then echo "GitHub has not listed the new run yet. Wait ten seconds and run this block again."; else gh run watch "$RUN_ID" --exit-status || echo "The run failed, as planned"; fi
```

**Expected:** `The run failed, as planned`. The format check, the checkout, the `main` check, and the 14 tests are green. The step **Sign in, check Dev, validate and deploy to Test** is red, and no deployment ran.

6. Read why the run stopped:

```bash
gh run view "$RUN_ID" --log-failed | grep -E 'Enter the full|holds commit|Test only receives' | grep -v 'echo '
```

**Expected:** two lines. One ends with `Dev ecomsphere_pipeline holds commit` and the 40 characters of Release 2. The other ends with `Dev does not hold` and the 40 characters of Release 1, then `. Test only receives what Dev holds.`

7. Read both environments again from the `code` folder:

```bash
cd /d/TG117/Work/s24-promotion/code
export DATABRICKS_CONFIG_PROFILE=FREE
python -X utf8 /d/TG117/Work/s24_check_envs.py "$RELEASE_2"
```

**Expected:** the result line still starts with `DIFFERENT`. Test still holds Release 1.

<details>
<summary><b>Why the second promotion is refused, and what about going back</b></summary>

The workflow promotes only what Dev holds right now. Release 1 is a good commit, but Dev has moved on, so Test cannot take it. Going back to an older release is a rollback, and it needs its own rule: a known-good release, chosen on purpose, with a record of why. Session 28 covers it.

Do not re-run an old `S24 Dev` run on GitHub. A re-run uses the old commit and puts it back into Dev, and that old commit then becomes promotable.

The same workflow also refuses a commit that is not on `main`. You can try it later with a commit from an unmerged branch. The `main` check then fails before any sign-in.

</details>

### Step 22 — Promote Release 2 and prove the match

**Who:** you.  
**Starting state:** Dev holds Release 2. Test holds Release 1.  
**Why:** you finish the cycle. Test catches up by a deliberate promotion, and the two environments hold one commit ID again.

1. In Git Bash, read the commit ID of Release 2 and start the promotion:

```bash
cd /d/TG117/Work/s24-promotion
RELEASE_2="$(gh pr list --state merged --head s24-release-2 --json mergeCommit --jq '.[0].mergeCommit.oid')"
OLD_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
gh workflow run s24-promote.yml --ref main -f commit_id="$RELEASE_2"
```

**Expected:** a line such as `Created workflow_dispatch event for s24-promote.yml at main`.

2. Wait for the new run and watch it:

```bash
RUN_ID="$OLD_ID"
for i in $(seq 1 20); do
  sleep 3
  RUN_ID="$(gh run list --workflow s24-promote.yml --limit 1 --json databaseId --jq '.[0].databaseId // 0')"
  [ "$RUN_ID" != "$OLD_ID" ] && break
done
if [ "$RUN_ID" = "$OLD_ID" ]; then echo "GitHub has not listed the new run yet. Wait ten seconds and run this block again."; else gh run watch "$RUN_ID" --exit-status; fi
```

**Expected:** the run ends with a green check.

3. Read both environments from the `code` folder:

```bash
cd /d/TG117/Work/s24-promotion/code
export DATABRICKS_CONFIG_PROFILE=FREE
python -X utf8 /d/TG117/Work/s24_check_envs.py "$RELEASE_2"
```

**Expected:** all four jobs show the 40 characters of Release 2. The result reads:

```text
== Result
SAME: Dev and Test both hold commit <7 characters of Release 2>
Dev holds the commit you expected: yes
```

4. In Databricks, select **Jobs & Pipelines** in the left sidebar and type `[s24-` in the search box.

**Expected:** still four jobs. Promotion updates the existing Test jobs. It does not create a second pair.

### Step 23 — Switch promotion off and clean up

**Who:** you.  
**Starting state:** the demonstrations have finished.  
**Why:** the next exercise should start with no automatic deployment and no credential left behind.

> [!CAUTION]
> If a token was ever exposed, revoke it at once, find out how it leaked, and replace it.

1. In Git Bash, switch promotion off:  
   *This stops future deployments. It does not cancel a deploy step that is already running, so wait for the current run to finish.*

```bash
cd /d/TG117/Work/s24-promotion
gh variable set PROMO_ENABLED --body false
```

2. Delete the secret and check that it is gone:

```bash
gh secret delete DATABRICKS_TOKEN
gh secret list
```

**Expected:** the list does not show `DATABRICKS_TOKEN`.

*Web: your repository → **Settings** → **Secrets and variables** → **Actions** → **Secrets** → the bin icon next to `DATABRICKS_TOKEN`.*

3. In Databricks, open the user menu (top right) → **Settings** → **Developer** → **Access tokens** → **Manage**, and revoke `session24-promo-lab`.
4. In Databricks, select **Jobs & Pipelines**, type `[s24-` in the search box, and open each pipeline job.

**Expected:** every pipeline schedule reads **PAUSED**, and each reset job has no schedule. Do not delete jobs or catalogs from earlier sessions.

5. Update your working folder from `main` and check it:  
   *Keep this folder. Its `code` is your Session 24 baseline.*

```bash
cd /d/TG117/Work/s24-promotion
git switch main
git pull --ff-only
git status -sb
git log --oneline -4
```

**Expected:** a clean `main`, and four log lines: the merge of Release 2, your Release 2 note, the merge of Release 1, and your Session 24 commit from Step 14.

<details>
<summary><b>Optional: remove the Dev and Test jobs from the workspace</b></summary>

`bundle destroy` deletes only the resources of this bundle and one target. Type `y` only when the prompt names `ecomsphere-session17` and the target you mean.

1. In Git Bash, remove the Dev jobs:

```bash
cd /d/TG117/Work/s24-promotion/code
databricks bundle destroy -t promo_dev -p FREE
```

2. Remove the Test jobs:

```bash
databricks bundle destroy -t promo_test -p FREE
```

</details>

---

## Part F — What changed and what comes next

You do not type anything in this part.

| File | Status | What changed |
|---|---|---|
| `code/databricks.yml` | Modified | Two targets, `promo_dev` and `promo_test`, each with its own catalog, prefix, and tags |
| `.github/workflows/s24-dev.yml` | New | Tests each change. On `main` it deploys to Dev and tags the jobs with the commit ID |
| `.github/workflows/s24-promote.yml` | New | Takes a commit ID, runs four checks, and deploys that commit to Test |
| `code/README.md` | Modified | One line, added by Release 2 |
| `code/resources/jobs.yml`, `code/notebooks/`, `code/tests/`, `code/config/` | Unchanged | Ingestion, transformations, watermarks, reconciliation, and the quality rules never changed |

Your trainer shares the finished Session 24 code in the course repository after the session. Your `code` folder holds the same files, plus your Release 2 note. Session 25 starts by copying one of them into a new working folder:

- your own `code`, from `/d/TG117/Work/s24-promotion/code`, or
- the trainer's Session 24 `code` folder, after you run `git pull` in the course clone.

Today a person chose the commit ID and typed it. Session 25 adds automatic checks of the data before a release is allowed to move forward.

---

## Troubleshooting

Restart from the step that failed.

| Symptom | What to check |
|---|---|
| `Not possible to fast-forward` in Step 1 | Your local `main` has commits of its own. Stop and ask the trainer. Do not reset. |
| Fewer than 14 tests | `code` is not a full copy of `s23-cd-github-actions/code`. Use **Start again** below. |
| `grep -c '^  promo_'` prints more than `0` in Step 3 | The copy already has promotion targets. Do not run Step 8 again. Inspect `databricks.yml`. |
| `gh repo create` says the name exists | Use `tg117-s24-promotion-2` everywhere the lesson says `tg117-s24-promotion`. |
| `git push` is refused for a workflow file | Your token lacks the `workflow` scope. Run `gh auth refresh -s workflow`, then push again. |
| `bundle validate` fails in Step 9 | Read the first error. A path or indentation error means `databricks.yml` differs from Step 8. |
| Deploy to Dev is skipped after green tests | Check `PROMO_ENABLED`, the branch, and the `needs` status. |
| `gh workflow run` cannot find the promotion workflow | The file must be on `main` in your repository. Wait ten seconds, then check that Step 15 merged. |
| **Run workflow** button is missing | The workflow must be on the default branch and have `workflow_dispatch`. Check the repository's Actions settings. |
| The promotion run shows **skipped**, and `gh run watch --exit-status` ends with an error | The job was skipped, because `PROMO_ENABLED` is `false` or you started the run on a branch other than `main`. Set the variable to `true`, start the run on `main`, and try again. |
| `Enter the full 40-character commit ID` | You gave a short ID or a branch name. Use the full ID from `echo "$RELEASE_1"`. |
| `This commit is not on main` | The commit is not part of `main`. Promote a merged release. |
| `Dev has no deployment yet` | Dev never deployed. Check that Step 15 finished green and that `PROMO_ENABLED` was `true`. |
| `Dev does not hold <ID>` | Dev holds a different commit. Promote the ID the script shows under Dev. |
| 401 or 403 | Check the workspace address, the token, and the identity. The token may have expired: create a new one (Step 5) and store it again (Step 6, item 4). Do not bypass workspace policy. |
| Identity check fails | The token belongs to a different user. Correct the host or the identity. Do not remove the check. |
| `state version 3 is newer than supported version 2` | Your laptop CLI is older than the one that deployed. Update your CLI, or use the version in the workflows. |
| The script prints `not deployed yet` and a `CLI said` line | Read the `CLI said` line. Run the script from `/d/TG117/Work/s24-promotion/code`, with the profile `FREE` signed in. |
| `s24_check_envs.py` is missing | Run item 1 of Step 16 again. |
| `MIXED` in the script result | The two jobs of one environment carry different commit IDs. A deployment stopped halfway. For Dev, rerun the failed `S24 Dev` run for the same commit. For Test, promote the commit that Dev holds, or merge a fix to Dev and promote that. |
| `no such target` or an error about `promo_dev` or `promo_test` in a promotion run | The commit you named has no promotion targets in its `databricks.yml`. Promote a commit from Release 1 or later. |
| A deployment says the bundle is locked | An earlier run stopped before it released the lock. Wait for any running workflow to finish, and ask the trainer. Never use `--force-lock`. |
| The script shows an old job for a destroyed deployment | Delete the folder `code/.databricks` and run the script again. |
| Two jobs with similar names | Check the prefix in the name: `[s24-dev` or `[s24-test`. Do not delete a deployment you do not recognize. |
| A job runs unexpectedly | Pause the right schedule, look for active runs, and cancel only unwanted lab runs. |

## Check your understanding

1. Dev holds commit `a1b2c3d` and Test holds `9f8e7d6`. How do you find out which environment runs newer code, and how do you move Test forward?
2. Why does the promotion workflow ask for a commit ID and not the name `main`?
3. The promotion run for Release 1 is green, but the script shows `Not both deployed yet`. Name two things you check first.

<details>
<summary><b>Check your answers after you try</b></summary>

1. The IDs do not show it, because an ID has no order. Run `git log --oneline` on `main` to see which commit came later. To move Test forward, merge to Dev first, then run `S24 Promote to Test` with the full commit ID that Dev holds.
2. `main` moves with every merge. The code behind the name changes between the time you decide and the time the workflow runs. A commit ID always points to the same files.
3. Check that `PROMO_ENABLED` was `true` and that you started the run on `main`, because a skipped job shows **skipped**, not a green check. Check that you ran the script from the `code` folder with the `FREE` profile signed in.

</details>

## FAQ

<details>
<summary><b>Is this a real Test environment?</b></summary>

It is a separate target with its own catalog name, prefix, job names, and workspace path. It is not a separate workspace: Free Edition has one workspace, and both environments use the same token. A team uses one workspace for each environment, so a mistake in Test cannot touch Dev data. The promotion rules are the same.

</details>

<details>
<summary><b>Why not let Test deploy on every merge too?</b></summary>

Then Test is only a copy of Dev with a delay. You could not hold a release still while Dev keeps moving, and you could not choose what to test.

</details>

<details>
<summary><b>Why not use GitHub Environments with required reviewers?</b></summary>

GitHub Environments can ask a named person to approve a deployment. GitHub's documentation says that on the Free, Pro, and Team plans, required reviewers are available only for public repositories. Your repository is private, so this lesson uses a manual workflow with a commit ID instead. Check your own plan on the GitHub documentation page in the references. If your plan supports it, a team adds an environment with reviewers and moves the Test deployment into it.

</details>

<details>
<summary><b>Why the full 40 characters and not the short form?</b></summary>

A short form is enough to read, but it can match more than one commit in a large repository. A deployment must name exactly one commit, so the workflow accepts only the full ID.

</details>

<details>
<summary><b>What if the Dev deployment fails?</b></summary>

A failed validation changes nothing. A deployment that stops halfway can leave a mix of old and new settings, and the tag may still show the old commit. Inspect the jobs with the script, fix the error, and merge again or rerun the failed run for the same commit. A failed deployment is not rolled back automatically.

</details>

<details>
<summary><b>Does promotion run the pipeline in Test?</b></summary>

No. Promotion deploys the jobs and nothing more. Starting a job, and checking the data it produces, is a separate step. A later session adds automatic data checks before a release moves forward.

</details>

<details>
<summary><b>Is <code>PROMO_ENABLED</code> a security control?</b></summary>

No. It is an on and off switch. Anyone who can change workflows in your repository can still reach its secrets. Branch rules, reviews, and limited write access protect them.

</details>

<details>
<summary><b>Why does a pull request not deploy?</b></summary>

A pull request can hold code nobody has reviewed. Deploy runs only on `main`, and the token stays out of pull request runs.

</details>

<details>
<summary><b>Why use a personal token if a service principal is better?</b></summary>

A token is a short-lived lab option, only for a workspace that allows it. Free Edition has no account console, and a service principal and a federation policy are set up at account level, so ask your workspace administrator what your workspace allows. Teams use a dedicated service principal. Never use a personal production credential.

</details>

---

## Start again

Use this if a step left your folder or repository in a bad state.

1. In Git Bash, run `cd /d/TG117/Work/s24-promotion` and `git status -sb`. Commit or stash anything you have not looked at.  
   *Never discard work you have not looked at.*
2. Create a fresh working folder and repository with a new name. Use `/d/TG117/Work/s24-promotion-2` in Step 2, and `tg117-s24-promotion-2` in Step 4.
3. Go back to Step 2 and check for 14 tests and no promotion targets in Step 3.

## References

- [Databricks Free Edition limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)
- [Databricks GitHub Actions CI/CD](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github)
- [Databricks bundle variables and substitutions](https://docs.databricks.com/aws/en/dev-tools/bundles/variables)
- [Databricks bundle deployment modes](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes)
- [Databricks bundle CLI commands](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands)
- [Databricks bundle authentication](https://docs.databricks.com/aws/en/dev-tools/bundles/authentication)
- [Databricks CLI setup action](https://github.com/databricks/setup-cli)
- [GitHub CLI manual](https://cli.github.com/manual/)
- [GitHub workflow syntax and concurrency](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [GitHub manually running workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [GitHub deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [GitHub variables](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables)
- [Git revision selection (commit IDs and short forms)](https://git-scm.com/book/en/v2/Git-Tools-Revision-Selection)
