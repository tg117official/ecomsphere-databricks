# Session 19 — EcomSphere: Continuous Integration with GitHub Actions

## 1. Session introduction

- **Continuous Integration (CI):** automatically verify code changes as developers integrate work into a shared repository. In EcomSphere, detect regressions before merging changes into `main`.
- **Automated test:** executable code that compares actual behavior with an expected result. Our tests protect source contracts, batch outcomes and reconciliation decisions.
- **Regression:** a change that breaks previously working behavior. Today we will introduce a defect that allows an incomplete Batch 3 recovery to pass reconciliation.
- **Quality gate:** a decision point that requires acceptable evidence before proceeding. CI reports the evidence; required status checks can enforce the gate.
- **Continuous Delivery / Deployment (CD):** continuous delivery keeps validated code ready for release, usually with a release decision; continuous deployment automatically releases changes that satisfy the gates. Today we validate code only; we do not deploy or run a Databricks job.

**Practical outcome:** a working CI workflow on the existing EcomSphere GitHub repository, a failed PR check, a corrected PR with passing checks, and a validated merge into `main`.

```mermaid
flowchart LR
    A[Feature branch] --> B[Pull request to main]
    B --> C[GitHub Actions runner]
    C --> D{Tests pass?}
    D -- No --> E[Fix and push again]
    E --> B
    D -- Yes --> F[Review and merge]
    F --> G[CI on main]
```

## 2. Start here — use the existing repository

### Step 1 — Local readiness

Use **Windows Git Bash**, Git, an authenticated GitHub CLI (`gh`), Python 3.12 or a compatible Python 3 version, and the existing private `ecomsphere-databricks` repository from Session 18. You need permission to push branches and open PRs; a repository maintainer must be able to merge them. Admin permission is needed only for the optional branch protection step.

No new repository, Databricks catalog, credentials, cluster, bundle deployment or source-data reset is needed. Keep the corrected application and the existing `engine: direct` configuration unchanged.

```bash
cd /d/TG117/Projects/ecomsphere-databricks
python --version
gh auth status
git remote -v
git status --short
gh repo view --json nameWithOwner,defaultBranchRef,visibility
```

**Expected:** authenticated account, correct `origin`, a clean working tree (no output from `git status --short`), and default branch `main`. If Python is not found, install/enable Python 3.12 before continuing; if `py -3.12` works instead, substitute it for local `python` commands. If `gh` is not authenticated, use `gh auth login` and select GitHub.com; use the same account that owns the repository. If there are local changes, preserve them separately before switching branches. If your default branch is not `main`, use its actual name consistently in the commands, YAML and protection rule.

```bash
git switch main
git pull --ff-only origin main
git status -sb
git rev-parse HEAD
git rev-parse origin/main
git ls-files .github/workflows
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** local `main` and `origin/main` show the same commit; the existing test suite ends with `Ran 6 tests` and `OK` on the Session 18 reference application. If your repository has additional tests, record their count instead. A nonzero test result must be investigated before proceeding. No workflow files are expected on the starting version. If `.github/workflows/ci.yml` already exists, inspect it rather than overwrite it. If any workflow already deploys code, do not run the intentional regression exercise until the maintainer confirms the demo branches cannot deploy.

`git pull --ff-only` updates the local branch without creating an unexpected merge commit. It does not deploy Databricks. The `-X utf8` option makes Python read text consistently on Windows and Linux.

### Step 2 — GitHub readiness

Open your repository with `gh repo view --web`. Check the **Actions** tab. If Actions is disabled or an action is restricted, the maintainer can check **Settings → Actions → General → Actions permissions**. Use only the permitted official actions below; do not weaken organization policy. Ensure hosted-runner minutes are available for the private repository (account/organization billing settings).

We will use two lab branches: `session19-ci-bootstrap` and `session19-ci-regression`. If they already exist from an earlier attempt, resume the relevant PR instead of recreating them. All commands that create or modify files are run from the repository root in Git Bash. If `git diff` opens a pager, press `q` to return to the prompt.

## 3. Scenario 1 — First workflow: execute code on GitHub

**Before:** GitHub stores our source code, but does not yet run our tests automatically.

### Workflow terminology

| Term | Meaning in EcomSphere |
|---|---|
| GitHub Actions | GitHub's automation service; runs our CI instructions independently of our laptop and Databricks. |
| Workflow | A YAML file under `.github/workflows/` defining when and how automation runs. |
| Event / trigger | An activity such as a push that starts a workflow. |
| Workflow run | One execution of a workflow in response to an event. |
| Job | A group of steps executed on a runner; today's job validates the repository. This is not a Databricks Job. |
| Runner | The machine that executes a job. A GitHub-hosted Linux runner is provisioned for the job and discarded afterwards. |
| Step | One action or shell command within a job. Steps run in order by default. |
| Action | A reusable automation component. `actions/checkout` copies repository files into the runner. |
| Log | Output from a job or step, used to understand what executed and why it failed. |

A workflow may contain multiple jobs, which can run independently or depend on other jobs. Today one job is sufficient. YAML describes configuration using indentation, key/value pairs and lists. Use spaces, not tabs.

### Step 3 — Create a small workflow on a feature branch

```bash
git switch -c session19-ci-bootstrap
mkdir -p .github/workflows
cat > .github/workflows/ci.yml <<'YAML'
name: EcomSphere CI

# Start only when this lab's bootstrap branch receives a push.
on:
  push:
    branches: [session19-ci-bootstrap]

permissions:
  contents: read

jobs:
  verify:
    name: EcomSphere checks
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      # Download the commit being checked into the runner's working directory.
      - name: Checkout repository
        uses: actions/checkout@v6
        with:
          persist-credentials: false

      # Prove that the runner can read the actual application files.
      - name: Inspect application
        run: |
          git log -1 --oneline
          test -f databricks.yml
          test -f tests/test_fixtures.py
          echo "EcomSphere files are available"
YAML

git add .github/workflows/ci.yml
git commit -m "Add first EcomSphere CI workflow"
git push -u origin session19-ci-bootstrap
```

**What the YAML controls:**

| Key | Purpose |
|---|---|
| `name` | Display name in the Actions tab. |
| `on` | Event configuration; only the named branch triggers this first version. |
| `permissions` | Restricts the workflow's automatic `GITHUB_TOKEN` to reading repository contents. It does not need Databricks secrets. |
| `jobs.verify` | Stable job identifier; `name` beneath it is the visible check name. |
| `runs-on` | Selects a GitHub-hosted Ubuntu runner. |
| `timeout-minutes` | Stops a job that exceeds its configured execution time. |
| `steps` | Ordered list of operations. Each `-` starts a step. |
| `uses` / `with` | Invoke an existing action and pass its inputs. `@v6` selects a major action version. `persist-credentials: false` avoids retaining checkout credentials for subsequent Git commands. |
| `run: \|` | A multiline shell-command block; the runner executes it, not your local terminal. |

`git push -u` publishes the branch and sets its upstream. If GitHub rejects the workflow-file push for missing `workflow` scope, check your authentication method. For a GitHub CLI OAuth login, run `gh auth refresh -h github.com -s workflow`, then `gh auth setup-git` if you want Git to use that authenticated account, and retry the push. With another credential type, ask the maintainer for the appropriate workflow-write permission. Do not paste tokens into YAML or the repository.

### Step 4 — Observe the first workflow run

In GitHub, open **Actions → EcomSphere CI → latest run on `session19-ci-bootstrap` → EcomSphere checks → Inspect application**. Select the run for your new commit, not an older run.

**Expected log excerpt:**

```text
<commit SHA> Add first EcomSphere CI workflow
EcomSphere files are available
```

The job should conclude successfully. **Queued** means waiting for a runner; **in progress** means executing; **success** or **failure** is the result of a completed job. If the run is queued, refresh or wait for the hosted runner. If no run appears, check that the commit contains `.github/workflows/ci.yml`, the branch name matches the trigger, and Actions is enabled. Do not create another workflow to fix a queued run.

**What changed?** A workflow executed on GitHub immediately after the push. No tests ran yet, and no Databricks tables or jobs changed.

## 4. Scenario 2 — Automate EcomSphere tests

### Step 5 — Understand what the existing suite protects

Open `tests/test_fixtures.py` from the repository root. It uses Python's built-in `unittest`, so there is no need to install pytest, PySpark or third-party packages for this lesson.

| Existing test | Purpose |
|---|---|
| `test_schema_catalog` | Check the 56 schema contracts, 910 column entries, 50 DQ references and source-column agreement. |
| `test_three_business_outcomes` | Independently derive sales, rejects, events and customer history expectations from the simulated snapshots. |
| `test_overlap_and_logical_batch_replay` | Model overlap and replay identity to check expected Bronze counts. |
| `test_tolerance_and_recovery` | Check the fixture's one-cent boundary, invalid order and corrected order. |
| `test_payment_shipment_grain` | Check the source fixture includes multiple payments/shipments for one order line. |
| `test_namespace_and_reset_guard` | Exercise unsafe runtime input and reset confirmation guards. |

These are fixture and guard checks, not a Spark or Delta integration test. For example, the grain test checks the input shape; it does not execute the real Silver joins. A passing fixture suite alone cannot prove that every production transformation works.

- **Unit test:** exercise a small function in isolation.
- **Fixture:** fixed test input or expected outcome, making runs repeatable.
- **Assertion:** a condition that must be true; a failed assertion makes the test fail.
- **Mock:** a controlled substitute for a dependency, used here to return predictable SQL results without a Databricks session.
- **Integration test:** exercise multiple real components together, e.g. Spark executing Delta SQL. This is a later validation layer.

### Step 6 — Add tests for the actual reconciliation function

Business context: Batch 3 should recover order `O004` and its line `OI004`. The application expects **4 trusted lines and ₹440**, not the earlier partial result of 3 lines and ₹330.

The real function `metrics(c)` in `notebooks/ecomsphere/operations.py` checks Silver, the Gold fact, OBT, the daily mart, DQ counts and expected fixture metrics. A regression could allow all sales outputs to agree with one another while still being incomplete.

| Batch 3 case | Silver / Fact / OBT / Mart | Rejects | Expected decision |
|---|---|---:|---|
| Complete recovery | 4 lines, ₹440 each | 0 | Accept |
| Incomplete recovery | 3 lines, ₹330 each | 0 | Raise `RuntimeError` |

Create an additional unit-test file; do not modify the existing test suite. If `tests/test_reconciliation.py` already exists, inspect it before replacing anything. The mock returns the results that the SQL queries would return; the real application decision is executed. It does not execute SQL or prove query correctness.

```bash
cat > tests/test_reconciliation.py <<'PY'
"""Exercise the real reconciliation decision without a Spark session."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

# Import the application package from its existing repository location.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'notebooks'))
from ecomsphere.operations import metrics


def batch3_context(lines, revenue):
    """Simulate the SQL results observed by metrics() for Batch 3."""
    c = Mock()
    c.batch = 3
    c.table.side_effect = lambda layer, name: f'{layer}.{name}'
    amount = Decimal(revenue)

    # Silver, fact and OBT return count, distinct count and revenue.
    # The mart returns total order items and total revenue.
    c.sql.return_value.first.side_effect = [
        (lines, lines, amount), (lines, lines, amount),
        (lines, lines, amount), (lines, amount),
    ]

    # Current rejects, events, customer versions, duplicate-current
    # dimension groups and unknown customer keys, in query order.
    c.scalar.side_effect = [0, 3, 3, 0, 0]
    return c


class ReconciliationTests(unittest.TestCase):
    def test_complete_batch3_recovery(self):
        # The expected business outcome must be accepted.
        c = batch3_context(4, '440.00')
        self.assertEqual(metrics(c), (4, Decimal('440.00'), 0))

    def test_incomplete_batch3_recovery_is_rejected(self):
        # All serving outputs agree, but one valid order line is missing.
        # The independent expected-batch check must reject this outcome.
        c = batch3_context(3, '330.00')
        with self.assertRaisesRegex(RuntimeError, 'Fixture check failed'):
            metrics(c)


if __name__ == '__main__':
    unittest.main()
PY

python -X utf8 -m unittest discover -s tests -v
```

**Expected:** both new tests pass, including the test that expects an exception. The reference suite now ends with `Ran 8 tests` and `OK` (six existing plus two new). An expected exception is a successful test, because rejection is the required behavior.

If `metrics()` has been redesigned in your repository and the mock's call sequence no longer matches it, inspect the function before proceeding. Do not alter the expected business numbers simply to make a test green.

### Step 7 — Replace the simple workflow with the real CI workflow

Three triggers serve distinct purposes:

| Event | When it runs | Why we need it |
|---|---|---|
| `pull_request` targeting `main` | PR opened, updated by a new commit, or reopened by default | Check proposed integration before merge. The default checkout tests GitHub's proposed merge result when available. |
| `push` to `main` | Changes reach the integration branch, including a merge | Confirm the integrated version still passes. |
| `workflow_dispatch` | Manually requested run | Run the checks on demand after the workflow exists on the default branch. |

A **check** is the recorded result of a job for a revision; a **required check** is a check explicitly enforced by repository rules. A passing check does not itself merge or deploy anything.

```bash
cat > .github/workflows/ci.yml <<'YAML'
name: EcomSphere CI

# Test proposed integration, integrated code and manual requests.
on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read

jobs:
  verify:
    name: EcomSphere checks
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      # Obtain the source revision associated with this workflow run.
      - name: Checkout repository
        uses: actions/checkout@v6
        with:
          persist-credentials: false

      # Match the Python 3.12 major/minor runtime used by the lab.
      - name: Set up Python
        uses: actions/setup-python@v6
        with:
          python-version: '3.12'

      # Detect Python syntax errors without executing application jobs.
      - name: Check Python syntax
        run: python -X utf8 -m compileall -q notebooks tests

      # Execute all local tests and propagate a nonzero exit code on failure.
      - name: Run application tests
        run: python -X utf8 -m unittest discover -s tests -v
YAML

git add .github/workflows/ci.yml tests/test_reconciliation.py
git commit -m "Automate EcomSphere fixture and reconciliation tests"
git push
```

The `setup-python` action makes Python 3.12 available on the runner's PATH. Our tests have no external Python dependencies, so a `pip install` step would be unnecessary. Future packaging sessions can add pinned dependencies. `compileall -q` checks Python syntax quietly; it cannot parse embedded Databricks SQL. `unittest discover -s tests -v` discovers test modules starting at `tests` and displays each test's result. A nonzero exit code makes the step fail, which makes the job fail unless explicitly overridden. We do not override failures.

This push is to the bootstrap branch and the new workflow no longer has a push trigger for that branch. The next PR event starts the new workflow.

### Step 8 — Open the bootstrap PR and establish CI on main

```bash
gh pr create --base main --head session19-ci-bootstrap \
  --title "Add EcomSphere continuous integration" \
  --body "Automate fixture tests and reconciliation decision tests."
gh pr view --web
```

**GitHub:** open the PR → **Checks** → `EcomSphere checks` → `Run application tests`. The workflow name and check can also appear together in the PR summary.

**Expected:** eight tests pass, including both reconciliation tests. The syntax-check step is green. The job conclusion is success. Optional CLI evidence: `gh pr checks --watch` (if the check is not registered yet, wait for it to appear in the PR and retry).

After checking the **Files changed** tab, merge the PR using the enabled merge method and confirm. If approval is required, ask an authorized reviewer; do not bypass existing rules. A new push-event CI run should start on `main`. Verify it succeeds in **Actions**.

```bash
git switch main
git pull --ff-only origin main
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** `main` now contains the CI workflow and the new test file; all eight tests pass. The remote merge alone did not update local `main` until you pulled it.

Optional manual run: **Actions → EcomSphere CI → Run workflow → Branch: main → Run workflow**. This is available after the workflow is present on the default branch and is enabled. It creates another test run, not a Databricks pipeline run.

### Step 9 — Optional: require the CI check before merging

A red check is evidence of a failure; it is not necessarily a merge blocker by default. On private repositories, protected-branch enforcement requires a supporting plan (e.g. GitHub Pro, Team or Enterprise) and appropriate repository permission. Public repositories on GitHub Free can use branch protection. Do not change repository visibility to enable this exercise.

If available, a repository admin can open **Settings → Branches → Branch protection rules → Add classic branch protection rule**, or edit the existing rule for `main`:

- Branch name pattern: `main`.
- Require a pull request before merging. For a solo training repository, do not add a mandatory review count unless an eligible reviewer is available; existing organization policies still apply.
- Require status checks to pass before merging; select the observed `EcomSphere checks` check from GitHub Actions. It must have run recently; use the actual displayed name, not a guessed one. Avoid duplicate job names in other workflows.
- If appropriate, enable the option that prevents bypassing the settings, then save. Retain existing protections.

**Expected:** the rule targets `main` and requires the CI check. If unavailable, leave the private repository as it is and use the PR check as a manual quality gate: merge only when it is green. The following demonstration works in both cases. Do not assume a red check blocks merging unless enforcement applies to your account.

## 5. Scenario 3 — Detect a genuine application regression

**Before:** `main` contains the validated application and tests. Batch 3's incomplete recovery must raise `RuntimeError` even if all serving outputs agree.

### Step 10 — Create a branch and deliberately weaken the reconciliation gate

```bash
git switch -c session19-ci-regression
python -X utf8 - <<'PY'
from pathlib import Path

# Change one actual application decision, not the test expectation.
p = Path('notebooks/ecomsphere/operations.py')
s = p.read_text(encoding='utf-8')
old = 'if actual != EXPECTED[c.batch]:'
new = 'if actual != EXPECTED[c.batch] and c.batch != 3:'
if s.count(old) != 1 or new in s:
    raise SystemExit('Expected baseline not found; inspect operations.py first.')
p.write_text(s.replace(old, new, 1), encoding='utf-8')
PY

git diff -- notebooks/ecomsphere/operations.py
```

**Expected change:**

```diff
-    if actual != EXPECTED[c.batch]:
+    if actual != EXPECTED[c.batch] and c.batch != 3:
```

The defect excludes Batch 3 from the independent expected-metrics check. A partial result of 3 lines and ₹330 can now be accepted even though 4 lines and ₹440 are required. Other reconciliation checks are unchanged. This is a defect in application logic, not invalid YAML or a manufactured test failure.

```bash
git add notebooks/ecomsphere/operations.py
git commit -m "Demo: introduce incomplete recovery regression"
git push -u origin session19-ci-regression
gh pr create --base main --head session19-ci-regression \
  --title "Demo: investigate Batch 3 reconciliation regression" \
  --body "Intentional CI failure. Do not merge until fixed."
gh pr view --web
```

The feature-branch push alone does not trigger the final workflow; opening the PR does. Do not deploy this branch to Databricks, and do not merge while red.

### Step 11 — Investigate the failed CI check

**GitHub:** PR → **Checks** → `EcomSphere checks` → `Run application tests`. Alternatively, open **Actions → EcomSphere CI** and select the PR run. Expand the failed step.

**Expected log excerpt:**

```text
test_incomplete_batch3_recovery_is_rejected ... FAIL
...
AssertionError: RuntimeError not raised
...
Ran 8 tests
FAILED (failures=1)
```

| Evidence | Interpretation |
|---|---|
| Syntax check succeeds | Python syntax is valid. |
| Seven tests pass | Existing fixture and guard behavior plus successful recovery are unchanged. |
| One test fails | The actual `metrics()` decision wrongly accepts the incomplete recovery. |
| PR check is red | The proposed change failed validation. With applicable branch protection, the required check blocks integration. Otherwise stop manually. |
| Deployed Databricks job unchanged | CI tests source code; the defective revision was not deployed. |

Reproduce locally on the same feature branch:

```bash
python -X utf8 -m unittest discover -s tests -p 'test_reconciliation.py' -v
```

**Expected:** two tests run, one passes and one fails. The nonzero exit code is intentional (run `echo $?` immediately after the test command to see `1`). Continue directly to Step 12; do not change the test expectation or rerun the same defective commit as a fix.

## 6. Scenario 4 — Fix the defect and observe the feedback cycle

### Step 12 — Restore the reconciliation decision

The PR is still open on `session19-ci-regression`. Restore only the deliberately changed line, retaining the new tests.

```bash
python -X utf8 - <<'PY'
from pathlib import Path

# Restore the rule that applies to every batch, including Batch 3.
p = Path('notebooks/ecomsphere/operations.py')
s = p.read_text(encoding='utf-8')
old = 'if actual != EXPECTED[c.batch] and c.batch != 3:'
new = 'if actual != EXPECTED[c.batch]:'
if s.count(old) != 1:
    raise SystemExit('Expected demo defect not found; inspect operations.py.')
p.write_text(s.replace(old, new, 1), encoding='utf-8')
PY

git diff -- notebooks/ecomsphere/operations.py
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** the condition again rejects incorrect metrics for every batch. `Ran 8 tests`, `OK`.

To keep the fix PR meaningful after restoring the deliberately introduced defect, add a small permanent explanatory comment to the same file, without changing behavior:

```bash
python -X utf8 - <<'PY'
from pathlib import Path
p = Path('notebooks/ecomsphere/operations.py')
s = p.read_text(encoding='utf-8')
line = '    if actual != EXPECTED[c.batch]:'
comment = '    # Agreement across serving tables does not prove completeness.\n'
if s.count(line) != 1:
    raise SystemExit('Expected reconciliation guard not found.')
if comment not in s:
    p.write_text(s.replace(line, comment + line, 1), encoding='utf-8')
PY

git add notebooks/ecomsphere/operations.py
git commit -m "Fix Batch 3 reconciliation and document completeness check"
git push
```

### Step 13 — Verify the new run on the existing PR

**GitHub:** open the same PR → **Checks**. A new commit on the PR branch produces a new `pull_request` synchronize event; no second PR is needed. Wait for the check for the latest commit, then expand the test step.

**Expected:** eight tests pass. The earlier failed run remains in **Actions** history; it is not erased by the successful run.

| Revision | Expected incomplete-batch decision | CI |
|---|---|---|
| Defective commit | Accepts 3 lines / ₹330 incorrectly | Failed |
| Corrected commit | Rejects 3 lines / ₹330 | Passed |

A **re-run** executes a prior workflow revision again (useful for transient infrastructure issues). A **new push** tests a new revision. Fix code defects with a new commit rather than re-running unchanged faulty code.

## 7. Scenario 5 — Review, merge and verify the integrated version

### Step 14 — Integrate the validated change

In the same PR, open **Files changed**. The final diff should contain only the explanatory comment in `operations.py`; the intentional defect has been removed. Check the latest successful `EcomSphere checks` result. Complete required reviews if applicable and merge using the repository's permitted merge method. Never bypass a failing gate.

**Expected:** PR state becomes `Merged`. The push to `main` starts a fresh CI run. In **Actions → EcomSphere CI**, select the new `main` run and confirm all eight tests pass.

### Step 15 — Synchronize and verify the final baseline

```bash
git switch main
git pull --ff-only origin main
git status -sb
git rev-parse HEAD
git rev-parse origin/main
python -X utf8 -m compileall -q notebooks tests
python -X utf8 -m unittest discover -s tests -v
```

**Expected:** clean `main`, matching commit IDs, eight passing tests and a retained `.github/workflows/ci.yml`. The final workflow runs on PRs targeting `main`, pushes to `main`, and manual requests. The source fixtures, existing Databricks bundle identity, catalog and deployed resources have not been changed by CI.

### Restart and troubleshooting reference

| Situation | Action |
|---|---|
| Workflow creation push rejected | Check workflow-write scope and repository permissions; retry the same commit. |
| No Actions run | Verify the workflow file is committed and the event/branch matches `on`; check Actions policy and billing. A manual run requires the workflow on the default branch. |
| PR check queued or missing | Open the latest run; wait for registration/runner availability. Do not merge while validation is incomplete. |
| Red check with Python/test error | Open the failed step, compare exact assertion and commit, reproduce with the local test command. |
| Need to abandon the deliberate defect | Close the regression PR without merging, return to `main` and pull. Keep the branch for later inspection; no reset or force push is needed. |
| Resuming after an interruption | Use `git status -sb` and `gh pr status`, inspect the current branch and latest check, and resume the matching step. Do not recreate existing branches or overwrite existing workflow files. |
| Private repo lacks protection feature | Keep the repo private and enforce the review decision manually. CI execution still provides the pass/fail evidence. |

**CI coverage boundary:** We have checked Python syntax, fixture contracts and an actual application reconciliation decision using mocked SQL results. We have not executed the Spark SQL, Auto Loader, Delta transactions, workspace permissions or the complete Databricks pipeline. Those require separate deployment-time/integration validations.

## 8. Active recall

1. How do an event, workflow, job, runner, step and action collaborate to validate an EcomSphere pull request?
2. Why can all Silver and Gold sales outputs agree and still fail the Batch 3 reconciliation test? Which part of the test protects against that?
3. What is the difference between a failed CI check, a required status check that blocks merging, and a failed Databricks job?

**Completion evidence:** one successful bootstrap PR, one red and one green regression PR run, a successful `main` run, and the CI workflow retained in the same repository. The Session 18 flowchart assignment continues independently.

## References

- [GitHub Actions quickstart](https://docs.github.com/en/actions/get-started/quickstart)
- [Workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
- [Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- [Building and testing Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
- [Checkout action](https://github.com/actions/checkout/tree/v6) · [Setup Python action](https://github.com/actions/setup-python/tree/v6)
- [Viewing workflow run history](https://docs.github.com/en/actions/how-tos/monitor-workflows/view-workflow-run-history) · [Manual runs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)
- [Managing branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule)
- [GitHub CLI PR checks](https://cli.github.com/manual/gh_pr_checks) · [Python unittest](https://docs.python.org/3.12/library/unittest.html)
