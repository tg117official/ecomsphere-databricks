# Session 27 — Production security and governance

**60 minutes · Service principals, Unity Catalog grants, Databricks bundle, Databricks CLI and web UI**

## Today at a glance

**The problem**

- The EcomSphere job runs as the person who deployed it. It can do everything that person can do.
- If that person leaves or loses access, the job stops.
- A sales analyst needs the final sales figures, not every customer table.

Think of an office. The machine gets its own access card, and the analyst's card opens only the reporting room. Nobody needs the master key.

**What you build**

- A **service principal**, an account for the job instead of a person.
- The few permissions it needs, added one at a time.

**What you will see**

| Run | What the job's account has | Result |
|---|---|---|
| Run 1 | No access to the code or the catalogs | Refused: it cannot read the notebooks |
| Run 2 | View access to the code | Refused: it cannot use the catalog |
| Run 3 | View access and two catalog grants | Success |
| Run 4 | Same job, pointed at another catalog | Refused |

**Approaches, one after the other**

| Approach | What it is | What it still can't do |
|---|---|---|
| **1. The job runs as you.** | What you had until today. | It has all your rights and depends on your account. |
| **2. The job runs as its own account.** Steps 3–9. | A service principal with only what it needs. | People cannot read its tables yet. |
| **3. Readers get only what they read.** Steps 10–12. | A grant on Gold, and nothing on Silver. | Grants are typed by hand. |
| **4. What a team adds.** Discussed in the FAQ. | Groups, separate workspaces, and CI sign-in without a personal token. | It needs account setup that this class does not have. |

| Time | What you do | Section |
|---|---|---|
| Before class | Copy the baseline, create two catalogs | [Steps 1–2](#before-class) |
| 0–15 min | Create the job's account and point the job at it | [Part A](#part-a--give-the-job-its-own-account) |
| 15–30 min | Give access one layer at a time | [Part B](#part-b--give-access-one-layer-at-a-time) |
| 30–50 min | Check who owns and who can read | [Part C](#part-c--check-who-can-read-what) |
| 50–60 min | Prove a refusal and clean up | [Part D](#part-d--prove-the-limit), [Step 14](#step-14--clean-up) |

## Commands or UI

Where a step has a UI block, use **one** of the two. Never run the same grant or job run both ways.

| Action | Commands or SQL | Databricks UI |
|---|:---:|:---:|
| Copy and edit code, deploy, destroy | ✓ | — |
| Create catalogs | ✓ | ✓ |
| Create and delete the service principal | ✓ | ✓ |
| Give yourself **Use** on it | — | ✓ |
| Start a job and read the result | ✓ | ✓ |
| Grant data access | ✓ | ✓ |
| Test what you can read | ✓ | — |
| Delete catalogs with their tables | ✓ | — |

The code and deploy steps stay as commands, because the bundle files are on your laptop.

## What you will build

```text
Course repository (read-only, you only copy from it)
└── s26-pipeline-monitoring/code/   existing: the source of your copy

Your working folder: /d/TG117/Work/s27-secure
└── code/                           NEW: a copy of s26-pipeline-monitoring/code
    ├── databricks.yml              MODIFIED (Steps 5 and 7): target s27_secure
    └── tests/                      existing (14 tests)
```

| Object | What it is | Why it exists |
|---|---|---|
| `ecomsphere-s27-runner` | A service principal | The account the job runs as |
| `s27_secure` | A bundle target | Today's own copy of the jobs, with catalog `cl_ex_27` |
| `cl_ex_27` | A catalog | Where the job may work |
| `cl_ex_27_private` | A catalog | Where the job may **not** work |

| Term | What it means |
|---|---|
| **Service principal** | An account for a program. It has no password you type and no inbox. |
| **Application ID** | The service principal's unique ID. Grants and the bundle use it, not the name. |
| **Run as** | The account a job uses when it runs. In the bundle it is `run_as`. |
| **Grant** | A permission given on a catalog, schema, or table. |
| **Owner** | The account that controls an object, normally the one that created it. It can grant on it. |
| **Least privilege** | Give only the access the work needs. |

```mermaid
flowchart LR
 Y[You] -->|deploy| J[Job]
 J -->|runs as| S[Service principal]
 S -->|view| C[Deployed code]
 S -->|grants| D[cl_ex_27]
 S -.no grant.-> P[cl_ex_27_private]
```

**Three layers of permission**

| Layer | What it controls | Where you set it |
|---|---|---|
| **Identity** | Who can manage or use the service principal | Settings, Step 4 |
| **Deployed code and job** | Who can view or manage them | `databricks.yml`, Step 7 |
| **Data** | What an account can do in Unity Catalog | Grants, Steps 8 and 11 |

One layer never gives you another. Holding **Use** on an account does not let that account read anything.

<details>
<summary><b>If you took Session 26: what changes</b></summary>

- You start from `s26-pipeline-monitoring/code`, in a new working folder.
- There is one new target, `s27_secure`, with its own catalog.
- The job emails still go to you, because you deploy it.
- There is no GitHub repository or token today.

</details>

## What you need

| Item | Value in this lesson | Where you get it |
|---|---|---|
| Workspace | Your own learning workspace, where you are a **workspace admin**. Free Edition is for non-commercial use. Use a licensed trial or paid workspace for commercial training. | Your Databricks account |
| Tools | Git Bash, Python 3.10 or newer, Git, Databricks CLI 0.298.0 or newer, and the CLI profile `FREE`. If your profile has another name, use it wherever you see `FREE`. | Your laptop |
| SQL warehouse | The one your workspace already has | **SQL Editor** |
| Data | Simulated data only | — |

---

## Before class

### Step 1 — Copy the baseline into a new working folder

**Who:** you.  
**Starting state:** you have a clone of the course repository at `/d/TG117/Projects/ecomsphere-databricks`, or no clone yet. `/d/TG117/Work/s27-secure` does not exist.  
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

**Expected:** `Already up to date.` or a fast-forward, then `s26-pipeline-monitoring/code`. If you read `Not possible to fast-forward`, stop and ask the trainer.

3. Copy the Session 26 code into a new folder:  
   *The command stops if `code` exists, so a repeat never overwrites your work.*

```bash
mkdir -p /d/TG117/Work/s27-secure
cd /d/TG117/Work/s27-secure
[ -e code ] && echo "code already exists: inspect it, do not copy again" || cp -r /d/TG117/Projects/ecomsphere-databricks/s26-pipeline-monitoring/code code
ls code
```

**Expected:** `README.md`, `config`, `databricks.yml`, `notebooks`, `resources`, and `tests`.

4. Run the tests and check the starting state:  
   *The last line counts any `s27` target already in the file.*

```bash
cd /d/TG117/Work/s27-secure/code
python -X utf8 -m unittest discover -s tests 2>&1 | grep -E '^(Ran|OK|FAILED)'
grep -c '^  s27_secure:' databricks.yml
```

**Expected:** `Ran 14 tests`, `OK`, and `0`. If anything differs, do not edit. Use **Start again**.

### Step 2 — Check your sign-in and create two catalogs

**Who:** you.  
**Starting state:** `code` is copied and the 14 tests pass.  
**Why:** the job gets access to one catalog, and the other one proves where it stops.

1. In Git Bash, check the CLI version and your sign-in:  
   *You need `admins` in the list to create the job's account.*

```bash
databricks --version
databricks current-user me -p FREE -o json | python -c 'import json,sys; u=json.load(sys.stdin); print(u["userName"]); print([g["display"] for g in u.get("groups",[])])'
```

**Expected:** `Databricks CLI v0.298.0` or newer, your email address, and a list that includes `admins`. If the sign-in has expired, run `databricks auth login -p FREE`.

2. In your Databricks workspace, select **SQL Editor** in the left sidebar and open a new query.
3. Run these statements with your SQL warehouse, which create the two catalogs:

```sql
CREATE CATALOG IF NOT EXISTS cl_ex_27;
CREATE CATALOG IF NOT EXISTS cl_ex_27_private;
```

   <details>
   <summary><b>Create the catalogs in Catalog Explorer instead</b></summary>

   Use this in place of items 2 and 3.

   1. In the left sidebar, select **Catalog**.
   2. Select **Create catalog**.
   3. Enter `cl_ex_27`, keep the type **Standard**, and keep the storage setting offered.
   4. Select **Create**.
   5. On **Catalog created!**, select **Configure catalog**, add no grants, and save.
      *Opening it with **View catalog** can give all account users `BROWSE`.*
   6. Repeat items 2 to 5 for `cl_ex_27_private`.

   Then run item 4 to check.

   </details>

4. Run this statement, which lists them:

```sql
SHOW CATALOGS LIKE 'cl_ex_27*';
```

**Expected:** two rows, `cl_ex_27` and `cl_ex_27_private`.

---

## Part A — Give the job its own account

### Step 3 — Create the service principal

**Who:** you.  
**Starting state:** no service principal named `ecomsphere-s27-runner` exists.  
**Why:** a job should not depend on one person's account.

1. In Git Bash, create it:  
   *The block creates it only if the name is not there yet.*

```bash
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
[ -n "$APP" ] && echo "already exists" || databricks service-principals create --display-name ecomsphere-s27-runner --active -p FREE -o json > /dev/null
databricks service-principals list -p FREE -o json | python -c 'import json,sys; [print(s["displayName"], s["applicationId"]) for s in json.load(sys.stdin)]'
```

**Expected:** a line with `ecomsphere-s27-runner` and a long ID. That ID is the **application ID**.

   <details>
   <summary><b>Create it in the Databricks UI instead</b></summary>

   1. Select your profile icon, then **Settings**.
   2. Select **Identity and access**.
   3. Next to **Service principals**, select **Manage**.
   4. Select **Add service principal**, then **Add new**.
   5. Enter `ecomsphere-s27-runner` and select **Add**.

   **Expected:** `ecomsphere-s27-runner` in the list. A new one can take a moment to appear in search. Do not create a secret for it.

   </details>

### Step 4 — Allow yourself to use it

**Who:** you, as workspace admin.  
**Starting state:** the service principal exists. You can manage it, but you cannot use it.  
**Why:** Databricks lets you run a job as an account only if you hold **Use** on it.

1. In your workspace, select your profile icon at the top right, then **Settings**.
2. Under **Workspace admin**, select **Identity and access**.
3. Next to **Service principals**, select **Manage**.
4. Select `ecomsphere-s27-runner`, then the **Permissions** tab.

**Expected:** your user is listed with **Manage** only.

5. Select **Grant access**.
6. Choose your own user, choose the permission **Use**, and save.

**Expected:** your row shows both **Manage** and **Use**.

> [!IMPORTANT]
> **Manage** is not enough. Without **Use**, the deploy in Step 6 fails with `must have 'servicePrincipal.user' role`.

### Step 5 — Point today's target at it

**Who:** you.  
**Starting state:** `databricks.yml` has no `s27_secure` target.  
**Why:** the bundle is where you say which account the job runs as.

1. In Git Bash, run this block, which adds a variable and the target to `databricks.yml`:  
   *It stops with a message if the target is already there.*

```bash
cd /d/TG117/Work/s27-secure/code
python - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
text = p.read_text(encoding='utf-8')
if '\n  s27_secure:' in text:
    raise SystemExit('s27_secure already exists: no change')
anchor = '\nvariables:\n'
assert text.count(anchor) == 1, 'unexpected databricks.yml: stop and ask the trainer'
variable = '''  runner_id:
    description: Application ID of the service principal that runs the S27 jobs
    default: not-set
'''
target = '''  s27_secure:
    mode: development
    run_as:
      service_principal_name: ${var.runner_id}
    variables:
      catalog: cl_ex_27
      prefix: ecomsphere17_s27
    presets:
      name_prefix: "[s27 ${workspace.current_user.short_name}] "
'''
text = text.replace(anchor, anchor + variable).rstrip('\n') + '\n' + target
p.write_text(text, encoding='utf-8')
print('databricks.yml updated')
PY
```

**Expected:** `databricks.yml updated`. The file holds no ID: you pass it when you deploy.

| Key in `databricks.yml` | What it does |
|---|---|
| `runner_id` | Receives the application ID at deploy time |
| `run_as.service_principal_name` | Makes the job's tasks run as that account |
| `catalog`, `prefix` | Keep today's data separate |
| `name_prefix` | Marks today's jobs with `[s27 <user>]` |

## Part B — Give access one layer at a time

### Step 6 — Run with no access

**Who:** you.  
**Starting state:** you hold **Use** on the service principal. It has no access to the deployed code or the lab catalogs.  
**Why:** a refusal shows you what is missing, so you grant that and no more.

1. In Git Bash, deploy the target:  
   *`runner_id` is read from your workspace, so you never type the ID.*

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle deploy -t s27_secure -p FREE --var="runner_id=$APP"
```

**Expected:** the output ends with `Deployment complete!`

2. Run batch 1 and keep only the reason for the failure:  
   *The run stops in less than two minutes.*

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle run -t s27_secure -p FREE --var="runner_id=$APP" ecomsphere_pipeline --params batch=1,demo_fail=NO 2>&1 | grep -oE 'Unable to access the notebook "[^"]*"' | sort -u
```

   <details>
   <summary><b>Start and read this run in the UI instead</b></summary>

   1. In the left sidebar, select **Jobs & Pipelines**.
   2. Open the job `[s27 …] ecomsphere-session17-pipeline`.
   3. Select **Run now**.
      *The job's defaults are already `batch=1` and `demo_fail=NO`.*
   4. Open the **Runs** tab, then select the new run's **Start time**.
   5. When the run fails, select the failed task in the graph and read its error.

   **Expected:** the error says it is unable to access the notebook.

   </details>

**Expected:** `Unable to access the notebook "/Workspace/Users/<you>/.bundle/.../notebooks/task"`. The code is in your folder, and the job's account cannot read it.

### Step 7 — Let it read the code

**Who:** you.  
**Starting state:** the run failed because the notebooks cannot be read.  
**Why:** the account needs to read the code it runs, and nothing more.

1. In Git Bash, run this block, which adds permissions to the target:  
   *View access for the job's account, and full control stays with you.*

```bash
cd /d/TG117/Work/s27-secure/code
python - <<'PY'
from pathlib import Path
p = Path('databricks.yml')
text = p.read_text(encoding='utf-8')
if 'level: CAN_VIEW' in text:
    raise SystemExit('permissions already exist: no change')
anchor = '''      service_principal_name: ${var.runner_id}
    variables:
      catalog: cl_ex_27
'''
assert text.count(anchor) == 1, 'unexpected databricks.yml: stop and ask the trainer'
new = '''      service_principal_name: ${var.runner_id}
    permissions:
      - level: CAN_MANAGE
        user_name: ${workspace.current_user.userName}
      - level: CAN_VIEW
        service_principal_name: ${var.runner_id}
    variables:
      catalog: cl_ex_27
'''
p.write_text(text.replace(anchor, new), encoding='utf-8')
print('databricks.yml updated')
PY
```

**Expected:** `databricks.yml updated`.

2. Deploy again:

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle deploy -t s27_secure -p FREE --var="runner_id=$APP"
```

**Expected:** `Deployment complete!`

3. Run batch 1 again and keep only the refusal:

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle run -t s27_secure -p FREE --var="runner_id=$APP" ecomsphere_pipeline --params batch=1,demo_fail=NO 2>&1 | grep -oE "does not have [A-Z_ ]+ on Catalog '[^']*'" | sort -u
```

**Expected:** `does not have BROWSE on Catalog 'cl_ex_27'`. The code now runs, and the data says no.

   <details>
   <summary><b>Start and read this run in the UI instead</b></summary>

   1. In the left sidebar, select **Jobs & Pipelines**.
   2. Open the job `[s27 …] ecomsphere-session17-pipeline`.
   3. Select **Run now**.
      *The job's defaults are already `batch=1` and `demo_fail=NO`.*
   4. Open the **Runs** tab, then select the new run's **Start time**.
   5. When the run fails, select the failed task in the graph and read its error.

   **Expected:** a permission error that names the catalog `cl_ex_27`. The missing privilege it names can differ, such as `USE CATALOG`.

   </details>

### Step 8 — Grant the data access the job needs

**Who:** you, as owner of the catalog.  
**Starting state:** the job's account can read the code and has no grant on `cl_ex_27`.  
**Why:** the job must enter the catalog and create its own schemas, and nothing else.

1. In Git Bash, print the application ID and copy it:

```bash
databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next(s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"))'
```

2. In the **SQL Editor**, paste this statement, replace `APPLICATION_ID` with the ID, and run it:  
   *Keep the backticks around the ID.*

```sql
GRANT USE CATALOG, CREATE SCHEMA ON CATALOG cl_ex_27 TO `APPLICATION_ID`;
```

   <details>
   <summary><b>Grant in Catalog Explorer instead</b></summary>

   Use this in place of items 1 and 2. You search by name, so you need no ID.

   1. In the left sidebar, select **Catalog**, then `cl_ex_27`.
   2. Open the **Permissions** tab and select **Grant**.
   3. Select `ecomsphere-s27-runner`.
   4. Select only **USE CATALOG** and **CREATE SCHEMA**, then confirm.

   Then run item 3 to check.

   </details>

3. Run this statement, which lists the grants on the catalog:

```sql
SHOW GRANTS ON CATALOG cl_ex_27;
```

**Expected:** two rows for the application ID: `USE CATALOG` and `CREATE SCHEMA`.

| Privilege | What the job can now do |
|---|---|
| `USE CATALOG` | Enter `cl_ex_27` |
| `CREATE SCHEMA` | Create its own schemas in it, which it then owns |

4. In Git Bash, start batch 1 and do not wait for it:  
   *It takes about 5 minutes.*

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle run -t s27_secure -p FREE --var="runner_id=$APP" --no-wait ecomsphere_pipeline --params batch=1,demo_fail=NO
```

**Expected:** a run URL. Open it.

   <details>
   <summary><b>Start this run in the UI instead</b></summary>

   1. In the left sidebar, select **Jobs & Pipelines**.
   2. Open the job `[s27 …] ecomsphere-session17-pipeline`.
   3. Select **Run now**.
   4. Open the **Runs** tab, then select the new run's **Start time**.

   </details>

<details>
<summary><b>Why not grant ALL PRIVILEGES</b></summary>

It is quicker, and it also lets the account change and grant things the job never needs. If the job's account is misused, the damage is as large as its grants.

</details>

### Step 9 — Check who the job runs as

**Who:** you.  
**Starting state:** run 3 is running.  
**Why:** a file that says `run_as` proves nothing until the workspace shows it.

1. On the run page, open the job by selecting its name, `[s27 …] ecomsphere-session17-pipeline`.
2. In the **Job details** panel on the right, find **Run as**.

**Expected:** `ecomsphere-s27-runner`, not your name.

3. Refresh the run until it shows **Succeeded**.

**Expected:** **Succeeded**, with the two grants and view access only.

---

## Part C — Check who can read what

### Step 10 — Find the owner, then try to read

**Who:** you.  
**Starting state:** run 3 succeeded and created the schemas.  
**Why:** whoever creates a table owns it, and that changes what you can read.

1. In the **SQL Editor**, run this query, which lists each schema and its owner:

```sql
SELECT schema_name, schema_owner
FROM cl_ex_27.information_schema.schemata
ORDER BY schema_name;
```

**Expected:** seven `ecomsphere17_s27_` schemas, each owned by the application ID.

   <details>
   <summary><b>See the owner in Catalog Explorer</b></summary>

   1. In the left sidebar, select **Catalog**, then `cl_ex_27`.
   2. Select the schema `ecomsphere17_s27_gold`.
   3. Find **Owner** in its details.

   **Expected:** the service principal, shown by name or by ID. Do not change it.

   </details>

2. Run this query, which reads the Gold sales table:

```sql
SELECT count(*) AS lines, sum(net_line_amount) AS revenue
FROM cl_ex_27.ecomsphere17_s27_gold.fact_sales_order_item;
```

**Expected:** an error: you do not have `USE SCHEMA`. You are an admin and the catalog is yours, and you still cannot read the data.

### Step 11 — Give a reader Gold only

**Who:** you, as owner of the catalog.  
**Starting state:** you cannot read any of the job's schemas.  
**Why:** people who use reports need Gold, not the raw or cleaned data.

1. In the **SQL Editor**, paste this statement, replace `YOUR_EMAIL` with your sign-in address, and run it:

```sql
GRANT USE SCHEMA, SELECT ON SCHEMA cl_ex_27.ecomsphere17_s27_gold TO `YOUR_EMAIL`;
```

   <details>
   <summary><b>Grant in Catalog Explorer instead</b></summary>

   1. In the left sidebar, select **Catalog**, then `cl_ex_27`, then `ecomsphere17_s27_gold`.
   2. Open the **Permissions** tab and select **Grant**.
   3. Enter your sign-in address. You are playing the analyst.
   4. Select only **USE SCHEMA** and **SELECT**, then confirm.

   </details>

2. Run this query, which reads the Gold sales table again:

```sql
SELECT count(*) AS lines, sum(net_line_amount) AS revenue
FROM cl_ex_27.ecomsphere17_s27_gold.fact_sales_order_item;
```

**Expected:** one row: 2 lines, revenue 220.00.

3. Run this query, which tries to read customer data in Silver:

```sql
SELECT * FROM cl_ex_27.ecomsphere17_s27_silver.silver_customer_profile LIMIT 1;
```

**Expected:** an error: no `USE SCHEMA` on the Silver schema. The grant on Gold opened Gold only.

| What the reader tried | Result |
|---|---|
| Gold, before the grant | Refused |
| Gold, after the grant | 2 lines, 220.00 |
| Silver, after the grant | Refused |

<details>
<summary><b>Why SELECT alone is not enough</b></summary>

To read a table you need three things: `USE CATALOG` on the catalog, `USE SCHEMA` on the schema, and `SELECT` on the table or schema. You already have the first one here, because the catalog is yours. A team grants all three to a group of readers.

</details>

### Step 12 — Check the grants you made

**Who:** you.  
**Starting state:** you can read Gold.  
**Why:** access reviews start by listing who has what.

1. In the **SQL Editor**, run this statement, which lists the grants on Gold:

```sql
SHOW GRANTS ON SCHEMA cl_ex_27.ecomsphere17_s27_gold;
```

**Expected:** `SELECT` and `USE SCHEMA` for your address. You may also see grants inherited from the catalog.

<details>
<summary><b>See the grants in Catalog Explorer</b></summary>

1. In the left sidebar, select **Catalog**, then `cl_ex_27`, then `ecomsphere17_s27_gold`.
2. Open the **Permissions** tab.

**Expected:** your address with `USE SCHEMA` and `SELECT`.

</details>

---

## Part D — Prove the limit

### Step 13 — Prove it cannot work elsewhere

**Who:** you.  
**Starting state:** the job succeeds in `cl_ex_27` and has no grant on `cl_ex_27_private`.  
**Why:** least privilege is proven by a refusal, not by a success.

1. In Git Bash, deploy the same job pointed at the private catalog:  
   *This changes only the deployed job, not the file.*

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle deploy -t s27_secure -p FREE --var="runner_id=$APP" --var="catalog=cl_ex_27_private"
```

**Expected:** `Deployment complete!`

2. Run it and keep only the refusal:

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle run -t s27_secure -p FREE --var="runner_id=$APP" --var="catalog=cl_ex_27_private" ecomsphere_pipeline --params batch=1,demo_fail=NO 2>&1 | grep -oE "does not have [A-Z_ ]+ on Catalog '[^']*'" | sort -u
```

**Expected:** `does not have BROWSE on Catalog 'cl_ex_27_private'`.

   <details>
   <summary><b>Start and read this run in the UI instead</b></summary>

   1. In the left sidebar, select **Jobs & Pipelines**.
   2. Open the job `[s27 …] ecomsphere-session17-pipeline`.
   3. Select **Run now**.
      *The job's defaults are already `batch=1` and `demo_fail=NO`.*
   4. Open the **Runs** tab, then select the new run's **Start time**.
   5. When the run fails, select the failed task in the graph and read its error.

   **Expected:** a permission error that names the catalog `cl_ex_27_private`. Do not grant access to fix it.

   </details>

3. Deploy the normal settings again:  
   *The deployed job must not stay pointed at the private catalog.*

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle deploy -t s27_secure -p FREE --var="runner_id=$APP"
```

**Expected:** `Deployment complete!`

---

## After class

### Step 14 — Clean up

**Who:** you.  
**Starting state:** two jobs, two catalogs, and one service principal.  
**Why:** an unused account with access is a risk.

1. In Git Bash, remove today's jobs and deployed files:  
   *The jobs go before the account they run as.*

```bash
cd /d/TG117/Work/s27-secure/code
APP=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["applicationId"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
databricks bundle destroy -t s27_secure -p FREE --var="runner_id=$APP"
```

2. Read the list of what will be deleted, then type `y`.

**Expected:** `Destroy complete!`. In **Jobs & Pipelines**, the two `[s27 …]` jobs are gone.

> [!CAUTION]
> The next statements delete whole catalogs. Check that the names are `cl_ex_27` and `cl_ex_27_private` before you run them.

3. In the **SQL Editor**, delete today's two catalogs:

```sql
DROP CATALOG IF EXISTS cl_ex_27 CASCADE;
DROP CATALOG IF EXISTS cl_ex_27_private CASCADE;
```

   *Catalog Explorer cannot delete a catalog that still has schemas, so use SQL.*

4. In Git Bash, delete the service principal:  
   *The block deletes only the account with today's name.*

```bash
SP_ID=$(databricks service-principals list -p FREE -o json | python -c 'import json,sys; print(next((s["id"] for s in json.load(sys.stdin) if s["displayName"]=="ecomsphere-s27-runner"), ""))' | tr -d '\r')
[ -n "$SP_ID" ] && databricks service-principals delete "$SP_ID" -p FREE && echo "service principal deleted" || echo "no service principal with that name"
```

**Expected:** `service principal deleted`.

   <details>
   <summary><b>Remove it in the Databricks UI instead</b></summary>

   1. Select your profile icon, then **Settings**, then **Identity and access**.
   2. Next to **Service principals**, select **Manage**.
   3. Select only `ecomsphere-s27-runner`.
   4. Select **Delete**, then **Delete** again to confirm.

   **Expected:** it is no longer in the list.

   </details>

### Start again

1. If the jobs exist, run items 1 and 2 of Step 14.
2. Run items 3 and 4 of Step 14.
3. Use a new folder, `/d/TG117/Work/s27-secure-2`, in Step 1 and in every later `cd`.

## Check your understanding

1. You created a service principal and you have **Manage** on it. Why does the deploy still fail?
2. A catalog owner gets an error on a table that a job created. What is missing?
3. A reader has `SELECT` on a schema and still cannot query it. What else do they need?

<details>
<summary><b>Answers</b></summary>

1. Running a job as the account needs **Use**. **Manage** does not include it.
2. `USE SCHEMA` and `SELECT`. The job's account owns what it created.
3. `USE CATALOG` on the catalog and `USE SCHEMA` on the schema.

</details>

## FAQ

<details>
<summary><b>Why not grant to each person?</b></summary>

A team grants to a group, such as `sales_readers`, and then adds or removes people in the group. Setting up and syncing groups is done at account level, which Free Edition does not give you.

</details>

<details>
<summary><b>Where do passwords and keys go?</b></summary>

In a Databricks secret scope, or in the secret store of your CI tool. Never in a file or a notebook. This job reads no outside system, so it needs no secret today.

</details>

<details>
<summary><b>How does GitHub Actions sign in without my token?</b></summary>

With a credential that belongs to a service principal, an OAuth secret or workload identity federation. Then the deployment does not depend on your account. Federation is set up at account level.

</details>

<details>
<summary><b>Can I hide a column, such as email, from some readers?</b></summary>

Unity Catalog has column masks and row filters. They are not part of today's exercise and were not tested on Free Edition.

</details>

## References

- [Specify a run identity for a bundle](https://docs.databricks.com/aws/en/dev-tools/bundles/run-as)
- [Service principals](https://docs.databricks.com/aws/en/admin/users-groups/service-principals)
- [Roles for service principals](https://docs.databricks.com/aws/en/security/auth/access-control/service-principal-acl)
- [Unity Catalog privileges](https://docs.databricks.com/aws/en/data-governance/unity-catalog/manage-privileges/privileges)
- [Bundle permissions](https://docs.databricks.com/aws/en/dev-tools/bundles/permissions)
