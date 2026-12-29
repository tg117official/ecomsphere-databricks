# Session 32 — Operations and Working Life

**EcomSphere | Data engineering interviews | 60 minutes**

> **About this case study:** EcomSphere is an educational project presented as a realistic industry application. Production timings, resources, service objectives, tickets, team roles and incidents are teaching scenarios. The repository implements a smaller working slice. Use this scenario to learn professional responsibilities; distinguish it from your personal employment and measured results.

## Learning path

| Time | Main questions |
|---|---|
| 0–15 min | Q25, Q26, Q27 — orchestration and recovery |
| 15–28 min | Q29, Q30 — incidents and monitoring |
| 28–40 min | Q31, Q33 — delivery and security |
| 40–60 min | Q34, Q36, Q40 — industry working life |

All remaining questions are valuable follow-up and mock interview practice. This session is discussion-based; there is no requirement to deploy or reset anything.

**Project references:** Paths to application modules below are relative to `s28-release-management-rollback/code/` in the supplied repository. The root CI workflow is `.github/workflows/s19-ci.yml`. The Session 29 release instructions describe the later S29 CI, validation and release workflows. The Session 27 security exercise demonstrates execution identity. Logical schema names such as `meta` use a catalog and an environment-specific prefix at deployment.

---

## Q25. How is the job orchestrated?

Databricks Jobs controls the order of pipeline operations, along with dependencies, parallel execution, retries and failure handling.

An orchestration task does not need to contain all the processing code. It can call a Python module that performs its assigned responsibility.

### Production job flow

```mermaid
flowchart TD
    A["02:00 schedule"] --> B["setup: verify resources and progress"]
    B --> C["ingest_relational"]
    B --> D["ingest_files"]
    C --> E["select_datasets: task value"]
    D --> E
    E --> F["validate_datasets: For Each"]
    F --> G["quality_and_silver"]
    G --> H["gold_modeling"]
    H --> I["reconciliation"]
    I --> J["finalize: commit progress"]
    J --> K{"has_rejects?"}
    K -->|Yes| L["quarantine_report"]
    K -->|No| M["Finish"]
    L --> M
    G -. "Example failure" .-> N["record_failure"]
    I -. "Example failure" .-> N
```

Both ingress tasks can run together. Validation, quality and Gold depend on successful upstream work. The failure handler is configured to observe failures across the core tasks, not only the two examples shown. In the supplied job a source-generation task prepares exercise inputs before the two ingestion branches; real source systems replace that preparation.

### How is the execution controlled?

| Mechanism | What it means in EcomSphere |
|---|---|
| Bundle variable | Select the catalog and namespace during deployment |
| Job parameter | Runtime input, such as an approved backfill boundary; the example code uses a fixture batch and failure switch |
| Task value | A small result from one task passed to another task, such as a dataset list or reject count |
| For Each | Run the same validation for each dataset in the list |
| Run-if | Define when a downstream task is allowed to execute based on upstream results |
| Concurrency | Limit how many instances of the job may run at the same time |
| Queue | Hold another trigger until the configured job concurrency allows it |

Example: `select_datasets` publishes a list such as customer, orders and order_event_log. The For Each validation task receives each name and checks that dataset independently. After Silver, a reject count can control whether a quarantine report runs.

The production schedule runs daily without a manual numbered batch. Relational state comes from the committed source watermark and file state from the checkpoint. Concurrency 1 prevents overlapping runs of this writer job; other jobs still require coordination if they can write the same data.

**Project connection:** `resources/jobs.yml`, `databricks.yml`, `notebooks/task.py`, `notebooks/runtime_task.py`, `notebooks/ecomsphere/runtime.py`. In the supplied job, the schedule is paused and the timing configuration is for rehearsal; the case study uses the 02:00 IST daily schedule.

---

## Q26. What is the difference between retry, repair, rerun and rollback?

| Action | Example problem | What happens |
|---|---|---|
| Retry | A temporary source connection timeout | The failed task is attempted again according to policy |
| Repair | Reconciliation fails while upstream writes are correct and reusable | Rerun unsuccessful tasks and required dependencies in the same job run, if safe |
| Fresh rerun | The failed input window must be processed again | Start a new job run using the correct durable progress |
| Code rollback | A newly released transformation contains a bug | Deploy the previously approved compatible code version |
| Data recovery | Incorrect data has already been written | Correct or rebuild affected data, or restore a verified table version when appropriate |

### How to choose the action

```mermaid
flowchart TD
    A["Job or data problem"] --> B{"Temporary task failure?"}
    B -->|Yes| C["Retry if safe"]
    B -->|No| D{"Written outputs correct and reusable?"}
    D -->|Yes| E["Consider repair run"]
    D -->|No| F{"Released code is faulty?"}
    F -->|Yes| G["Stop impact; roll back/fix code"]
    F -->|No| H["Correct input/state"]
    G --> I["Recover affected data, then rerun safely"]
    H --> I
    E --> J["Reconcile"]
    C --> J
    I --> J
```

A repair can be unsafe if an earlier task wrote incorrect data or a code/configuration change invalidates its output. Inspect the data and processing state first. A code rollback does not automatically undo committed Delta writes.

**Project connection:** Retry and failure rules in `resources/jobs.yml`; Jobs run output; `operations.py`, `meta.load_control`, `meta.cdc_watermark` and Delta history.

---

## Q27. The job fails after Gold has already changed. How do you recover?

### Scenario

Yesterday's approved data contained 4,000,000 worth of sales revenue for the reporting window. During today's refresh, a Gold table write completes, but reconciliation finds an unexpected difference. The job fails before the relational watermark is committed.

| State | Before the run | At failure |
|---|---|---|
| Last approved sales output | 4,000,000 | Still the old approved reference, if publication is gated |
| Gold candidate table | Prior version | New version exists; not yet verified |
| Relational watermark | Previous successful position | Still previous successful position |
| Job | Previous success | Reconciliation failed |

The exact numbers above are illustrative. The key point is that one table can be successfully written before the entire pipeline fails.

```mermaid
flowchart LR
    A["Bronze written"] --> B["Silver written"]
    B --> C["Gold write commits"]
    C --> D["Reconciliation FAILS"]
    D --> E["Watermark not advanced"]
    D --> F["Inspect writes and audit"]
    F --> G["Correct problem"]
    G --> H["Repair or rerun pending window"]
    H --> I["Reconcile and finalize"]
```

### Recovery procedure

1. Identify the failed task and specific mismatch.
2. Check the current committed watermark and pending extraction window.
3. Inspect read/write counts, quarantine and Delta table history.
4. Restrict access to incorrect outputs or retain the last approved publication if available.
5. Fix the underlying problem; choose a repair only if upstream data is reusable. Otherwise start a fresh duplicate-safe rerun.
6. Validate Silver, fact, OBT and marts by grain and measures before approving output.
7. Commit progress and record successful recovery.

**Why do we not advance the watermark immediately after ingestion?** If later processing fails, the next run might otherwise skip input that has not been fully validated. File checkpoints are separate: already ingested files must remain recoverable from Bronze.

**Project connection:** `operations.py` functions `reconcile`, `finalize` and `record_failure`; `meta.cdc_watermark`, `meta.load_control`, `governance.pipeline_run_audit`, Delta `DESCRIBE HISTORY`. The release exercise demonstrated writes before finalization; recovery used a fresh rerun. Separate table commits are not a single multi-table transaction.

---

## Q28. How would you avoid publishing incorrect Gold output?

A job can write its Gold fact and marts successfully, then fail a quality check. If dashboards immediately read those tables, the business may see incorrect results.

### Proposed controlled publication design

```mermaid
flowchart TD
    A["Current approved version V1"] --> B["Consumers read V1"]
    C["Build candidate version V2"] --> D["Check counts, grain and amounts"]
    D -->|Fail| E["Block V2; keep V1"]
    D -->|Pass| F["Update approved publication reference"]
    F --> G["Consumers read approved V2"]
```

1. Prepare candidate outputs separately, or maintain a versioned publication model.
2. Check keys, completeness, quality, freshness and business measures across all related outputs.
3. Publish the validated version through a controlled consumer-facing reference.
4. Retain the previous approved version according to the recovery policy.
5. Ensure failed publication can be resumed safely and its state reconciles with source progress.

Example: The daily sales mart must agree with the sales fact and OBT. If the amount differs, the previous approved data remains accessible with its actual freshness date; the business is informed of the delayed refresh.

A publication reference may point to approved versions or a release manifest. It needs a design that prevents consumers from seeing a mixture of old and new tables; separate SQL table operations do not automatically become atomic.

**Project connection:** `gold.py`, `operations.py` reconciliation and finalize. The supplied Gold writes precede reconciliation without a separate publication gate. Controlled publication is a production enhancement addressing that risk.

---

## Q29. The daily job fails at 04:00; the report is due at 06:00. What do you do?

The reporting deadline is 06:00 IST. A normal complete run is budgeted at 75 minutes, while a peak run is budgeted at 180 minutes.

| Time | Action |
|---|---|
| 04:00 | Alert received; on-call engineer opens the failed run |
| 04:10 | Share initial impact and next update time |
| 04:30 | Investigate mismatch and select recovery approach |
| Before 06:00 | Validate and publish if safe; otherwise communicate missed deadline and freshness |

At 04:00, 120 minutes remain. A normal full rerun of 75 minutes can leave 45 minutes for investigation and other delays. If the fix is ready at 04:30, a 75-minute rerun would finish at 05:45, leaving 15 minutes of headroom. On a peak day, a full three-hour rerun is not feasible within the remaining time.

### How to respond

1. Check that the issue is understood: a missed source file, failed Spark job, rejected data or wrong business total are different problems.
2. Find the affected tables and whether consumers are seeing yesterday's approved data or unapproved data.
3. Give the incident owner and business consumers an early update.
4. Fix the cause and choose the smallest safe recovery operation.
5. Reconcile the recovered result. Do not skip critical checks merely to meet the deadline.
6. Update the incident ticket with outcome, impact and follow-up actions.

If the deadline cannot be met, report that honestly. The last approved data may still be useful if its date is clearly visible and the business permits stale data.

**Project connection:** Databricks failure/duration notifications, job output, `governance.pipeline_run_audit`, `meta.load_control`, watermark and quarantine. Overnight incidents are handled by the assigned on-call/support owner, not postponed until a day-shift engineer arrives.

---

## Q30. What do you monitor? What are SLA, SLO, freshness and backlog?

### Service expectations

| Term | Simple explanation | EcomSphere example |
|---|---|---|
| SLA — Service Level Agreement | Agreed service commitment to consumers | Daily reporting available by 06:00 IST |
| SLO — Service Level Objective | A measurable target for service reliability | At least 99% of scheduled daily outputs available by 06:00 over a rolling year |
| Freshness | How recent the approved data is | Is today's expected period available? |
| Latency | How long data takes to become available | From source cutoff to approved publication |
| Backlog | Data/work not yet processed | 20 new files waiting for ingestion |

The 99% SLO is an illustrative internal target. For example, 362 on-time outputs out of 365 gives about 99.18%. Normal and peak expected finish times (03:15 and 05:00) are planning targets, not reliability percentages.

### Monitoring table

| What we monitor | Where to check | Why it matters |
|---|---|---|
| Job or task failures | Jobs UI and notifications | Detect execution problems |
| Duration increase | Jobs history, Spark UI | Identify bottlenecks or deadline risk |
| Source counts, read/written rows | `meta.load_control` | Detect missing or duplicated ingestion |
| Last committed source time | `meta.cdc_watermark` | Confirm relational processing progress |
| Waiting files | Auto Loader and stream metrics | Detect a file backlog |
| Reject counts and reasons | Quarantine and quality audit | Detect source/quality problems |
| Published date, fact/mart totals | Gold and approved publication record | Protect reporting correctness and freshness |
| Run status, error | `governance.pipeline_run_audit` | Evidence for investigation |
| Cost | Job/billing monitoring | Track spending per workload |

```mermaid
flowchart TD
    A["Scheduled job"] --> B["Run and task monitoring"]
    A --> C["Control + audit tables"]
    A --> D["Data quality + report checks"]
    B --> E["Alert / investigation"]
    C --> E
    D --> E
    E --> F["Owner resolves or escalates"]
```

A green job is not enough. A successful job may have processed zero records when new data was expected. Monitoring must include both technical execution and business completeness.

**Project connection:** `resources/jobs.yml` notifications and duration health rule, `operations.py` audits, control and quarantine tables. A production freshness/publication check is added to the monitoring design.

---

## Q31. How does code reach production? What if a bad release passes unit tests?

A data engineer does not normally edit production notebook code directly. The team maintains a Git repository, tests changes, and deploys approved versions.

```mermaid
flowchart TD
    A["Ticket / requirement"] --> B["Feature branch + code"]
    B --> C["Pull request"]
    C --> D["CI: run automated tests"]
    D -->|Fail| B
    D -->|Pass + review| E["Merge to main"]
    E --> F["Pick exact commit SHA"]
    F --> G["Bundle deploy to Test"]
    G --> H["Test job + data reconciliation"]
    H -->|Fail| I["Fix and revalidate"]
    H -->|Pass| J["Approval + release gate"]
    J --> K["Bundle deploy approved version"]
    K --> L["Monitor production"]
```

### What the terms mean

| Term | Purpose |
|---|---|
| Git branch | Separate workspace for a change |
| Pull request (PR) | Request to merge changes, with review and test evidence |
| CI — Continuous Integration | Automatically verify that code changes meet checks |
| CD — Continuous Delivery/Deployment | Automate the path to deploying tested code; approval can be required |
| Commit SHA | Unique identifier for the exact Git version |
| Databricks bundle | Configuration that deploys code and job definitions to a selected environment |
| Release gate | Condition that prevents an unverified version from being deployed |
| UAT — User Acceptance Testing | Business owner checks that the output meets the requirement |

### Example — new order-total rule

A unit test may pass for one amount value, but the job could still reject thousands of valid orders because the full calculation does not match the tax or shipping policy.

Therefore:

- Unit tests check isolated logic.
- Test workspace deployment checks that modules, tables and environment configuration work together.
- Reconciliation checks actual data counts, amounts and grain.
- Business acceptance confirms the intended rule.

Release the same commit that passed Test, rather than an untested newer commit. The release record and deployed job tag should identify that commit.

**Project connection:** `.github/workflows/s19-ci.yml`; Session 29 CI/validation/release workflows described in its lesson (`s29-ci.yml`, `s29-validate.yml`, `s29-release.yml`); `tests/`, `databricks.yml`, `resources/jobs.yml`. Validation status `release-validation` marks the selected commit; job tag `release_sha` identifies the deployed version in the release exercise.

---

## Q32. How do you handle a production release, rollback and data correction?

### Example

| Version | Change |
|---|---|
| v1 | Correct order amount logic |
| v2 | Changes discount handling; wrong sales totals appear |

### Release recovery

```mermaid
flowchart TD
    A["v2 released"] --> B["Incorrect data detected"]
    B --> C["Stop affected runs / publication as approved"]
    C --> D["Check release SHA and affected tables/dates"]
    D --> E["Verify v1 compatible with current schema"]
    E --> F["Redeploy v1 or approved hotfix"]
    F --> G["Recover affected data"]
    G --> H["Validate counts, amounts and freshness"]
    H --> I["Resume schedule / approved publication"]
```

**Code rollback:** Return the application to an earlier approved compatible version.

**Data recovery:** Fix records already written by the bad version. Options include targeted reprocessing, rebuilding affected dates, compensating changes, or restoring a verified Delta version if consistent with the other affected tables.

Do not blindly restore every table or rewind a watermark. You might remove legitimate data processed after the bad release. Review dependencies, approved retention and source recoverability; document exactly what changed. A schema migration may need to be reversed or handled before older code can run safely.

**Project connection:** Git release tags and `release_sha`, bundle deployment, `DESCRIBE HISTORY`, `meta.cdc_watermark`, `operations.py`, reconciliation outputs. The release-management exercise demonstrates redeploying a known version; data correction remains a separate step.

---

## Q33. How do you secure data and credentials across environments?

The principle is **least privilege:** grant only the permissions a person or application needs to perform its work.

```mermaid
flowchart TD
    A["GitHub deployment identity"] --> B["Deploy approved code / job"]
    B --> C["Databricks job execution identity"]
    C --> D["Unity Catalog authorization"]
    D --> E["Read permitted sources"]
    D --> F["Write permitted Bronze / Silver / Gold"]
    G["Analyst group"] --> H["Read approved Gold only"]
```

### Three important identities/permissions

| Concept | Meaning |
|---|---|
| Authentication | Prove who is connecting |
| Execution identity (`run_as`) | The identity under which the job runs |
| Authorization | What that identity is allowed to read, write or manage |

A service principal is an identity for an application rather than an individual engineer. A GitHub deployment identity may be different from the identity running a Databricks job.

### Example access design

| Identity | Allowed responsibility |
|---|---|
| Dev engineer | Develop and test in authorized Dev data; no unrestricted production changes |
| Deployment identity | Deploy approved job/configuration to designated workspace |
| Pipeline service principal | Read required sources and write designated production objects |
| Analyst group | Read approved Gold views/tables; not raw customer email/phone |
| Security/data steward | Review grants, classification and retention according to role |

Separate Dev, Test and Production data, preferably using suitable workspace/catalog boundaries. Use approved secret storage or workload identity; never put client secrets or tokens into Git. Unity Catalog manages data-object privileges such as access to catalogs, schemas and tables. Workspace/job permissions are separate from data grants.

Check privileges and inheritance. Permission to run a job is not the same as direct access to every table; the run identity must hold the required data grants.

**Project connection:** `databricks.yml` targets and deployment settings; Session 27 `run_as` configuration and Unity Catalog permissions; job permissions and environment-specific catalog/prefix. Review actual grants through the authorized administrative process.

---

## Q34. How does your working day start as a data engineer?

An engineer has two main responsibilities: keep existing pipelines healthy and develop planned changes. The production job runs independently of the engineer's day shift.

### EcomSphere working day

| Time (IST) | Activity | Practical output |
|---|---|---|
| 02:00–03:15 | Normal scheduled load | Job completes; on-call responds if alerted |
| By 06:00 | Data must be available | Confirm freshness and reconciled reporting |
| 09:00–09:20 | Health check and overnight handover | Review alerts, failure status, reject counts and open incidents |
| 09:30–09:45 | Team stand-up | Progress, today's task, blockers |
| 09:45–12:30 | Development or defect investigation | SQL analysis, PySpark changes, tests |
| 13:30–15:00 | Test changed logic | Results and regression evidence |
| 15:00–16:00 | Collaborate or review PR | Business decisions and review comments |
| 16:00–17:30 | Approved release, documentation and handover | Release record and updated ticket |

This is an example of a team day, not a fixed schedule every company follows. Change windows, support rotation and team priorities determine actual timing.

### What is checked at 09:00?

- Did the 02:00 job finish successfully?
- Did the dashboard receive the approved data by 06:00?
- Do counts, totals and freshness look correct?
- Are there unresolved alerts or rejected records assigned to the source team?
- Is any issue blocking today's planned work?

### Who does the engineer interact with?

| Role | Typical collaboration |
|---|---|
| Source owner / DBA | Source change contracts, database load, data access |
| Business analyst / product owner | Metric definitions, priorities, acceptance |
| BI engineer / analyst | Dashboard measures, reconciliation, consumer impact |
| QA engineer | Test coverage, expected and actual results |
| Platform engineer | Compute policy, networking, identities and release foundation |
| Security / data steward | Access, sensitive data and retention |
| Tech lead | Design review, risk decisions and technical direction |
| On-call / support | Incident ownership, escalation and handover |

Small teams may combine multiple roles. The day-shift engineer reviews the overnight handover; assigned support handles urgent overnight incidents.

**Project connection:** Jobs history, audit/control tables, quarantine, GitHub PRs, tests, release evidence and the work-tracking system (Jira or Azure Boards in the scenario).

---

## Q35. What happens during sprint planning, stand-up and retrospective?

Industry teams organize work so that development, defects and urgent incidents have clear ownership.

| Term | What happens | EcomSphere example |
|---|---|---|
| Backlog | List of prioritized work waiting to be done | Add fulfilment metric, fix incorrect revenue, improve file processing |
| Sprint | A planned delivery period, often one or two weeks | Deliver selected Gold changes and monitoring improvements |
| Sprint planning | Team agrees the goal, selected work, effort and dependencies | Confirm who develops the mart, who validates it, and source dependencies |
| Ticket | Individual work item with description, owner and acceptance criteria | ECOM-214: add fulfilment completion rate |
| Stand-up | Short update on progress, next work and blockers | Explain yesterday's progress and what is blocked |
| Retrospective | Review what worked and improve team processes | Add a regression case after a recurring order issue |

### Example daily stand-up

- **Yesterday:** Added an order total validation and tested the existing cases.
- **Today:** Validate the corrected order in Test and update the quality audit tests.
- **Blocker:** Waiting for the source owner to confirm the handling of shipping amounts.

A stand-up is not a lengthy troubleshooting meeting. Discuss detailed debugging with the relevant people afterward. Real teams may use Scrum, Kanban or a different planning model; the aim is shared priorities and accountability.

**Project connection:** Development tickets link to Git changes, pull requests, test results and EcomSphere module ownership.

---

## Q36. A stakeholder asks for a new metric. How do you turn this into real work?

### Business requirement

The fulfilment manager wants to know what percentage of shipped orders have been fully delivered.

For an agreed group of orders shipped on the same day:

- 1,000 eligible shipped orders.
- 850 fully delivered.
- Fulfilment completion rate = 850 ÷ 1,000 × 100 = **85%**.

This is a cohort-based measure: a **cohort** is a group defined by a common event/date, here the shipment date assigned to the eligible order.

If an order has several shipments, do not count each shipment as a separate order. Agree what “fully delivered” means, how the order's shipment date is assigned, and how partial deliveries and cancellations are treated.

### Example Jira ticket — ECOM-214

| Field | Example |
|---|---|
| Summary | Add daily fulfilment completion rate |
| Business owner | Fulfilment manager |
| Data needed | Orders, shipments, shipment status events |
| Target | `gold.mart_order_fulfillment` |
| Acceptance criteria | Approved eligible/delivered definition, each order counted once, late delivery updates historical cohort, zero denominator returns agreed result, sales unaffected |
| Owner | Assigned data engineer |
| Evidence | Test job, sample calculation, approved UAT and release version |

If no eligible orders exist, a percentage with denominator zero is undefined; agree whether to show null / not applicable rather than silently report zero.

### From requirement to release

```mermaid
flowchart TD
    A["Business request"] --> B["Clarify metric and dates"]
    B --> C["Ticket + acceptance criteria"]
    C --> D["Identify source, Silver and Gold impact"]
    D --> E["Develop on feature branch"]
    E --> F["Unit / integration / regression tests"]
    F --> G["PR and review"]
    G --> H["Test deployment + UAT"]
    H --> I["Approved release"]
    I --> J["Monitor and close ticket"]
```

### Acceptance examples

| Scenario | Expected |
|---|---|
| 1,000 eligible orders, 850 fully delivered | 85% |
| Duplicate shipment/event for an order | No duplicate order count |
| Order fully delivered the next day | Update the correct shipment-date cohort |
| No eligible orders | Null/not applicable according to contract |

**Project connection:** shipment and order data, Silver fulfilment context, planned `gold.mart_order_fulfillment`, quality rules, `gold.py`, tests and delivery workflows. The complete fulfilment mart is part of the full design; this ticket illustrates how such a feature is delivered.

---

## Q37. How do you collaborate when a source system changes its schema?

Example: the source team plans to replace an order status code with a new set of values.

### Steps

1. Ask the source owner for the new contract, sample records and effective date.
2. Identify affected ingestion, Silver mapping, facts and reports. **Lineage** shows how data flows between these objects.
3. Agree how old and new values are represented and whether both formats overlap during the transition.
4. Implement a compatible change in a development branch and add quality and regression tests.
5. Deploy to Test, verify both old and new records and get downstream approval.
6. Coordinate the release date and rollback/recovery procedure.

Do not automatically accept every change just because Bronze can store an extra field. The meaning of the data must stay correct.

**Project connection:** `contracts.py`, `config/schema_contracts.json`, `config/dq_rule_catalog.json`, `silver.py`, Gold status dimension design, dataset lineage and affected reports.

---

## Q38. How do you communicate during a production incident?

A good update explains the business impact, current known state, action, ownership and the time of the next update. It does not invent a completion time.

### Example message at 04:10 IST

> Today's sales refresh is delayed due to a reconciliation failure. The reporting deadline of 06:00 IST may be affected. The team is checking the order-item counts and source processing position. Yesterday’s approved sales report remains available. Today’s refresh has not been approved for publication. The next update will be at 04:30 IST.

This message assumes the team has verified that the last approved version remains available. If new unverified Gold data is visible, state that risk and coordinate the approved restriction or warning instead. State which consumers/reports are affected and who is coordinating recovery.

### Whom to notify?

- On-call or incident owner.
- Business/reporting owner and affected consumers.
- Source or platform owner when investigation points to their system.
- Tech lead where approval or escalation is needed.

Use the incident channel or ticket; keep detailed logs and sensitive payloads out of general messages. After recovery, state what was validated, the available data date and any remaining limitation.

**Project connection:** Jobs failure notifications, `governance.pipeline_run_audit`, load control, Gold reconciliation and incident ticket evidence.

---

## Q39. What happens after an incident is resolved?

The work is not complete when a job becomes green. Confirm the data and prevent the same problem from repeating.

### Root Cause Analysis (RCA)

An RCA explains what happened, why it happened, how it was resolved and what will reduce recurrence.

| RCA field | Example — duplicate sales |
|---|---|
| Incident | Daily revenue higher than expected |
| Impact | Affected sales date and dashboards |
| Immediate cause | Order item joined to multiple payment and shipment records |
| Root cause | Join grain was not protected; regression test missing |
| Recovery | Fix the join; reprocess affected orders; reconcile all reporting outputs |
| Validation | One row per order item; revenue restored to expected amount |
| Prevention | Add grain test, amount reconciliation and alert |
| Owner / due date | Assign corrective work and follow-up date |

### Resolution checklist

1. Verify correctness and freshness.
2. Notify affected users.
3. Record timeline, impact and recovery evidence.
4. Assign preventive actions with owners.
5. Close or update tickets only after agreed acceptance.

**Project connection:** `silver.py`, `operations.py`, automated regression tests, audit tables and release history. Use data evidence, not only a success status.

---

## Q40. What was the biggest challenge you faced?

Use the **STAR** method to structure a clear answer.

| Part | Meaning |
|---|---|
| Situation | What was the business or technical problem? |
| Task | What had to be achieved? |
| Action | What steps did you perform? |
| Result | How did you verify the outcome? |

### Project example — incorrect revenue after joining data

| STAR | Interview explanation |
|---|---|
| Situation | An order had two payments and two shipments. A direct join could multiply a 110 sales line into four rows, showing 440. |
| Task | Preserve exactly one sales fact row per order item. |
| Action | Investigate the rows, reduce payment and shipment context to one agreed value per order, check uniqueness and reconcile the totals. |
| Result | One row and 110 correct sales amount instead of four rows and 440. Add a grain regression test to prevent recurrence. |

Other project stories include recovering a failed run without advancing its previous watermark, isolating an invalid order and its dependent item, and proving a replay does not duplicate sales.

Choose a story you actually worked through. If asked about commercial experience, distinguish project practice from employment experience. The interviewer may ask to inspect the code or test behind your answer.

**Project connection:** `silver_order_line`, `silver.py`, `fact_sales_order_item`, `operations.py` and fixture/reconciliation tests.

---

## Q41. What do you do when two stakeholders disagree on revenue?

Example: finance wants revenue from paid orders excluding refunds, while sales wants order value at placement time.

Both can be valid business measures, but they must not be called the same thing without agreement.

1. Write the two definitions with concrete examples.
2. Identify the accountable business owner and agree the correct reporting metric(s).
3. Define date, order status, refund, tax, discount and currency treatment.
4. Decide whether there should be separate clearly named measures.
5. Implement the change in the canonical model; add tests and get business approval.
6. Validate downstream facts, OBTs and marts against the approved definitions.

**Project connection:** `gold.fact_sales_order_item`, `gold.ecommerce_sales_obt`, `mart_daily_sales`, `gold.py` and reconciliation logic.

---

## Q42. Which improvements would you prioritize and why?

Prioritize production risk and business impact rather than selecting tools because they are new.

| Priority | Improvement | Business reason |
|---|---|---|
| 1 | Controlled publication | Prevent dashboards reading incorrect candidates |
| 2 | Reliable CDC contract, including delete/history requirements | Prevent missed changes and support safe replay |
| 3 | Incremental Gold strategy and load benchmark | Avoid rebuilding hundreds of millions of rows daily |
| 4 | Freshness, quality, duration and cost alerts | Detect problems before users report them |
| 5 | Governance, retention and recovery hardening | Reduce access risks and protect required history |

These are improvement areas in the EcomSphere design. Depending on actual production risks, security or source reliability may become the highest priority; do not claim any of these enhancements have already been proved at scale.

**Project connection:** Gold publication and reconciliation, ingestion adapter, control tables, release and monitoring configuration, Unity Catalog.

---

## Q43. How do you review a teammate's data pipeline pull request?

A pull request review is not only about Python formatting. The engineer must identify whether the change could produce wrong data or break a production load.

### Example checklist — changing the sales join

| Check | Question |
|---|---|
| Business logic | Does the change follow the agreed rule? |
| Grain | Can multiple payments or shipments duplicate an item? |
| Incremental processing | Does it work for updated data as well as new data? |
| Replay | Can a retry duplicate revenue? |
| Schema | Will old and new records remain compatible? |
| Quality and tests | Are valid, invalid and boundary cases covered? |
| Performance | Could it cause a full historical scan or unnecessary shuffle? |
| Security and logs | Are credentials or raw personal data exposed? |
| Recovery | What if the new code fails after a write? |

Ask for small input/output examples, relevant test runs and reconciliation evidence. If a defect is found, comment on the affected line or test and request a change. Approve when the team's quality and review requirements are met.

**Project connection:** GitHub PR, `tests/test_fixtures.py`, `tests/test_reconciliation.py`, `tests/test_orchestration.py`, `tests/test_runtime.py`, `silver.py`, `gold.py`.

---

## Q44. How do you test a data pipeline before release?

Different tests answer different questions.

| Test type | What it proves | EcomSphere example |
|---|---|---|
| Unit | An isolated rule/function behaves correctly | Given a missing key or invalid total, return the expected failure |
| Contract | Data shape and semantics match agreed source requirements | Verify keys, columns, types and required input |
| Integration | Several components work together | Run the full Test job and check resulting Delta tables |
| Regression | Existing correct behavior remains correct | Verify sales grain, all expected outcomes and previous bugs |
| Recovery | Processing can resume safely after failure | Inject a failure and verify progress, duplicates and recovered total |
| Performance | Representative load can meet the target | Measure normal 9.82 GB and peak 49.10 GB scenarios and source impact |
| UAT | Business owner accepts the outcome | Check new fulfilment rate matches its approved definition |

```mermaid
flowchart LR
    A["Code change"] --> B["Unit + contract checks"]
    B --> C["Test job: integration"]
    C --> D["Regression + recovery"]
    D --> E["Performance when needed"]
    E --> F["Business acceptance / release approval"]
```

For an integration test, a successful job is necessary but not sufficient. Confirm the actual rows, keys, amounts and expected rejects. A small automated test suite cannot establish that the production workload meets its SLA.

**Project connection:** Automated tests in `tests/`, CI workflow; Session 29 Test validation, `operations.py` reconciliation, release-validation commit status and job release SHA.

---

## Practical industry preparation

1. **Daily health check:** Explain which job, control tables and reporting checks you would inspect after the scheduled load.
2. **Incident simulation:** For the 04:00 failed run, write a short incident update, choose the recovery method, and draft a preventive action.
3. **Feature delivery:** For ECOM-214, write three acceptance tests and explain the journey from business request to approved release.
4. **Mock interview:** In two minutes, explain one genuine challenge using STAR and identify the code or data that supports your answer.

## Technical references

- [Databricks repair job failures](https://docs.databricks.com/aws/en/jobs/repair-job-failures)
- [Azure Databricks job cost and performance monitoring](https://learn.microsoft.com/azure/databricks/admin/system-tables/jobs-cost)
- [Auto Loader observability](https://learn.microsoft.com/azure/databricks/ingestion/cloud-object-storage/auto-loader/observability)
