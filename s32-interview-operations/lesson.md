# Session 32 — Operations and Working Life

**EcomSphere interview preparation · 60 minutes**

> [!IMPORTANT]
> This is a training project. Lab results are real. Production volumes, compute and service targets are planning estimates. Claim only work you did yourself.

For each technical answer, give the **decision, reason, evidence and limitation**.

## Session flow

| Time | Topic | Questions |
|---|---|---|
| 0–20 min | Orchestration, recovery and monitoring | Q25–Q30 |
| 20–30 min | Release and security | Q31–Q33 |
| 30–45 min | The working day and team work | Q34–Q39 |
| 45–60 min | Stories, reviews and testing | Q40–Q44 |

## Project facts used in these answers

| Point | Lab (observed) | Full design (estimate) |
|---|---|---|
| Sources | 6 relational datasets, 1 JSON feed | 12 relational tables, 3 JSON feeds |
| Data a day | A few test rows | 12.03 million observations, 9.82 GB raw |
| Peak day | Not tested | 5 times normal |
| Run | About 9 minutes, serverless | 75 minutes planned, from 02:00 |
| Data due | No target | 06:00 IST |
| Final result | 4 orders, 440.00 revenue | Not measured |

---

## D. Orchestration, release and production support

### Q25. How is the job orchestrated?

Databricks Jobs controls the dependency graph: setup, parallel ingestion, select/validate, Silver, Gold, reconcile and finalize. It passes small task values to For Each/condition tasks and controls retry and failure handling. Python entry points route to reusable modules; tables persist the business data.

| Mechanism | Example |
|---|---|
| Bundle variable | Catalog/prefix selected at deployment |
| Job parameter | Fixture batch or teaching failure switch at run time |
| Task value | Dataset array or reject count passed between tasks |
| Concurrency / queue | One active writer run for the lab job |
| Run-if | Failure audit runs after applicable upstream failure |

Production removes manual fixture selection and uses durable source progress. A scheduled run should not rely on an operator entering batch 1, 2 or 3.

### Q26. What is the difference between retry, repair, rerun and rollback?

| Action | Purpose |
|---|---|
| Retry | Repeat a failed task under the job's retry policy. |
| Repair | Rerun unsuccessful tasks and required dependencies in the same multi-task job run, when safe. |
| Fresh rerun | Start another job run from the correct durable processing position. |
| Code rollback | Redeploy an earlier application version. |
| Data recovery | Correct/rebuild data or restore a verified table version where appropriate. |

Repair is not always safe: tasks may have partial writes or incompatible configuration changes. Inspect written data and checkpoint state first. Run 4 was a **fresh rerun**, not a Repair Run. [D7]

### Q27. The job fails after Gold has already changed. How do you recover?

Use the actual Run 2 → Run 3 → Run 4 sequence. Run 2 failed at reconciliation after writing 330.00 to Gold; the committed watermark stayed at Batch 1. Run 3 refused the next batch. Run 4 reran the pending work and committed Batch 2 without duplicate Bronze writes.

A multi-task job is not one transaction for all tables. Each Delta write may have committed. A successful code rollback alone does not undo those writes. Inspect job logs, load control, watermark, quarantine and Delta history before deciding whether to repair, rerun or recover the data.

### Q28. How would you avoid publishing incorrect Gold output?

The lab shows why this matters: Gold changed before reconciliation. In production, build a new candidate output in isolated staging or a versioned publication model, verify it, then update the consumer-facing approved version or pointer. Retain the last approved version until publication succeeds. Design recovery for both the publication state and watermark; do not assume separate table operations become atomic together.

### Q29. The daily job fails at 04:00; the report is due at 06:00. What do you do?

There are 120 minutes left. A full normal replay is budgeted at 75 minutes, leaving 45 minutes for diagnosis, coordination and publication, **if** its input is ready and the benchmark holds. On a peak day, a three-hour replay cannot finish by 06:00.

- Check the failed task, the last approved output and durable progress.
- Identify the affected business outputs and classify the failure.
- Inform on-call/incident owner and affected users early; provide a next update time, not a fabricated ETA.
- Choose the smallest safe repair or rerun after fixing the cause.
- Verify quality and reconciled metrics before declaring recovery.
- Document the incident, impact, root cause and preventive work.

### Q30. What do you monitor? What are SLA, SLO, freshness and backlog?

| Term | Meaning in this project |
|---|---|
| SLA (Service Level Agreement) | An agreed commitment with the consumer; the example delivery deadline is 06:00 IST. |
| SLO (Service Level Objective) | An internal measurable reliability target; for example, at least 99% of scheduled daily outputs available by 06:00 IST over a defined rolling year. This percentage is illustrative, not an actual EcomSphere agreement. |
| Freshness | How current the latest available approved data is compared with its expected source period. |
| Backlog | Work waiting to be processed, such as unprocessed files or changes. |
| Latency | Time from source event/extraction to approved availability, with clearly defined start/end. |
| DQ metrics | Checked, passed, rejected and reconciled records/amounts. |

The 03:15 normal and 05:00 peak finish times are operational planning targets, not measured reliability percentages.

Monitor failures, task durations, outdated watermark, missing files, row-count deviations, reject rates, unknown dimension keys, freshness and cost. Job notifications support failure and duration monitoring; audit/control tables provide business-level evidence. Production users with access can also inspect relevant Databricks system tables and file state. [D4, D8]

### Q31. How does code reach production? What if a bad release passes unit tests?

Branch → PR → CI → reviewed merge → deploy selected commit to Test → run → verify actual output → approve release → deploy via bundle. The lab validated v1 on Test and tagged the released job with its commit SHA. Unit tests do not prove that real output in a workspace is correct.

Use protected branches, approval gates and production deployment identities in the proposed industry process. The rehearsal configured a CI workflow but had no PR run in that repository. Test validation and release did run.

### Q32. How do you handle a production release, rollback and data correction?

Keep immutable version identifiers, deployment approvals, runbooks and a known-good release. Stop affected schedules/publication if necessary, validate the previous code against the current data/schema, redeploy it, then repair data explicitly. A compatible schema migration might be needed before rolling code back. Run reconciliation and check the approved business output.

### Q33. How do you secure data and credentials across environments?

- Separate Dev/Test/Production objects and preferably appropriate workspace isolation; never point Test at production data by accident.
- Distinguish authentication (who connects), execution identity (`run_as`) and authorization (what the identity may do).
- Use least privilege, groups, Unity Catalog grants and controlled secrets or workload identity. Do not put credentials in the repository.
- Limit access to Bronze personal data; analysts normally use approved Gold data. Apply access restrictions, masking where appropriate, and approved retention/deletion processes.
- Verify that test analysts cannot access data outside their scope. The lab release target uses the configured training identity; a service-principal arrangement is a production design choice.

---

## E. How a data engineer works

This is an example of how a team might run the full design. Roles and timings differ between companies. It is not a record of work you have done.

### A typical normal working day

| Time (IST) | Activity | Evidence or output |
|---|---|---|
| 02:00–03:15 | Scheduled batch runs automatically; on-call handles alerts if necessary | Jobs, control/audit records, monitoring |
| By 06:00 | Approved reporting data must be ready | Freshness and publication record |
| 09:00–09:20 | Review overnight outcome, freshness, quarantine, alerts, handover and ticket priorities | Daily health check, incident notes |
| 09:30–09:45 | Stand-up: yesterday's progress, today's plan, blockers | Team updates, owner/ETA |
| 09:45–12:30 | Investigate a defect or build a planned feature | SQL analysis, PySpark changes, tests |
| 13:30–15:00 | Validate changes in Dev/Test; review source/downstream impacts | Test run, DQ proof, code review |
| 15:00–16:00 | Coordinate requirements/UAT or review another engineer's PR | Acceptance criteria, PR feedback |
| 16:00–17:30 | Merge/release when approved, documentation, backlog, handover | Release SHA, runbook, ticket status |

The 02:00 schedule is automated; a 09:00 engineer's routine does not replace overnight on-call ownership. A 04:00 incident is handled by the assigned on-call/support process, not by waiting until the morning. Release timing is illustrative and must follow change windows and approvals.

### Common roles

| Role | What they usually own |
|---|---|
| Data engineer | Source integration, transformations, jobs, tests, quality, recovery and documentation |
| Source application owner / DBA | OLTP schema, change semantics, access and extraction load limits |
| Business analyst / product owner | Business definitions, priority, acceptance and data availability needs |
| BI / analytics engineer | Semantic model, dashboards, report validation and consumer requirements |
| QA / test engineer | Test scenarios, acceptance evidence, regression and defect tracking |
| Platform / cloud engineer | Networking, identities, policies, quotas, compute, cost and deployment foundation |
| Data steward / security owner | Data classification, access, privacy and retention policy |
| On-call / support engineer | Incident response and coordination; responsibilities may rotate |
| Tech lead / architect | Design reviews, standards, trade-offs, risks and technical decisions |

Small teams may combine these roles. Do not assume every project has a separate person for each.

```mermaid
flowchart LR
    R["Business request"] --> T["Ticket + acceptance criteria"]
    T --> D["Design + impact review"]
    D --> C["Branch, code, tests"]
    C --> P["Pull request + review"]
    P --> V["Test deployment + validation"]
    V --> U["Business acceptance / approval"]
    U --> L["Release + monitoring"]
    L --> N["Close ticket + documentation"]
```

### Q34. How does your working day start?

In an industry scenario, I would first check the production run status, published freshness, errors and any overnight incident. Then I review rejects and source changes that require action, communicate blockers, join the stand-up and start the highest-priority ticket. I also maintain code reviews, tests and documentation. I distinguish operational support from planned feature development.

### Q35. What happens during sprint planning, stand-up and retrospective?

- **Backlog:** prioritized work waiting to be addressed.
- **Sprint:** a planned period for a team to deliver an agreed set of tasks, for example two weeks. The actual cadence varies.
- **Ticket:** a work item with context, priority, owner and acceptance criteria (for example, in Jira or Azure Boards).
- **Stand-up:** share progress, next step and blockers; not a long technical debugging meeting.
- **Retrospective:** discuss what worked, what did not, and how to improve the way of working.

Example stand-up: “Yesterday I added the order total rule and tested the existing cases. Today I will validate the correction path in Test. I am waiting for the source owner to confirm the treatment of shipping amounts.”

### Q36. A stakeholder asks for a new metric. How do you turn this into real work?

**Example ticket (illustrative):** ECOM-214 — Fulfilment completion rate in the Gold mart.

| Field | Example |
|---|---|
| Request | Operations wants daily delivered orders divided by eligible shipped orders for an agreed cohort. |
| Clarify | Cohort date, partial shipments, cancellation handling, duplicate shipment events, denominator zero, late delivery and timezone. |
| Impact | Shipment source, Silver shipment context, a Gold fulfilment summary, downstream dashboards and tests. |
| Acceptance criteria | Approved metric definition; one order counted once; zero-input case defined; test fixtures reconcile; late completion updates the affected period; no regression of sales totals; report deadline retained. |
| Delivery path | Design review → branch/change → unit and integration tests → PR → Test/UAT → approved release → monitor. |

**UAT (User Acceptance Testing)** means business users confirm that the result meets the requirement, not just that the code runs.

This is a hypothetical feature, not a deployed mart in the teaching slice.

### Q37. How do you collaborate when a source system changes its schema?

Ask the source owner for the contract, effective date and migration path. Identify dependent tables and reports through lineage/configuration. Agree compatibility and a Test sample, review the change with downstream users, implement the migration and verify old/new records. Coordinate the release window and document rollback/recovery.

### Q38. How do you communicate during a production incident?

Give concise, factual updates covering impact, current state, ownership, workaround and next update time.

**Illustrative 04:10 update:** “Daily sales refresh is delayed because reconciliation failed. The last approved dataset remains available in the proposed gated design. We are checking the affected order records and committed source position; next update at 04:30 IST. The 06:00 target is at risk.”

Do not claim the gated behavior exists in the current lab. In the lab, Run 2 changed Gold before reconciliation. In a real deployment without a gate, alert consumers that unapproved output may be visible.

### Q39. What happens after an incident is resolved?

Validate data and freshness, notify users, close or update the incident ticket, and produce a root-cause analysis (RCA) proportional to impact. Record:

- Timeline and affected datasets/users.
- Trigger and underlying cause (not only “Spark failed”).
- Recovery actions and validation evidence.
- Prevention: tests, alerts, data contracts, resilience, owner and due date.

For Run 2, the teaching failure was intentional, so it demonstrates recovery mechanics rather than an actual commercial outage. A corresponding real design risk is publication of unapproved data. An action would be implementing and testing the publication gate.

### Q40. What was the biggest challenge you faced?

Use STAR: **Situation → Task → Action → Result**. These are lab-grounded story options; adapt only to work you performed.

| Story | Situation and task | Action | Recorded result |
|---|---|---|---|
| Grain protection | Multiple payments and shipments can duplicate a sales line. | Compare direct join with grain-safe Silver logic. | 4 rows / 440.00 vs 1 row / 110.00 for O001. |
| Recoverable failure | A failed run had written Gold. | Inspect history, audit and committed watermark; rerun pending input. | 330.00 visible after failure; progress committed only on Run 4. |
| DQ dependency | An order total is invalid and a related line appears valid. | Quarantine target order and dependent item; trace reasons; accept corrected version. | 2 current rejects become 0; sales increase from 330.00 to 440.00. |
| Replay | Reprocessing the same input risks double counting. | Compare source read count, Bronze insert count and final mart. | Run 4 read 15 and wrote 0; Run 6 final revenue remained 440.00. |

### Q41. What do you do when two stakeholders disagree on revenue?

Document the competing definitions and concrete examples. Identify the accountable business owner; agree which definition is the official measure or whether two distinct measures are required. Record acceptance criteria and naming clearly, implement tests and confirm reconciliation across affected outputs. Never quietly change a KPI.

### Q42. Which improvements would you prioritize and why?

| Priority | Improvement | Reason |
|---|---|---|
| 1 | Controlled publication of validated outputs | Prevent consumers seeing unapproved writes. |
| 2 | Real source connectors, CDC contract and recovery | Meet actual source semantics, including hard-delete requirements where needed. |
| 3 | Incremental Gold and realistic benchmark | Avoid full rebuilding of hundreds of millions of rows. |
| 4 | Freshness, volume, quality and cost monitoring | Detect issues early and investigate efficiently. |
| 5 | Security and governed lifecycle hardening | Controlled permissions, retention and recovery. |

Priorities depend on business risk. The lab is intentionally small. Do not claim these enhancements are already implemented.

### Q43. How do you review a teammate's data pipeline PR?

Check correctness, grain, duplicate/retry behavior, source filters, schema compatibility, quality handling, performance, credentials, logs, test coverage, naming, impact on downstream consumers and recovery. Ask for reproducible evidence rather than approving based only on style. Keep review discussions specific and respectful.

### Q44. How do you test a data pipeline before release?

| Test | Example |
|---|---|
| Unit | A validation function handles a missing ID or invalid amount. |
| Integration | Real Test workspace job writes Delta tables and produces the expected mart. |
| Regression | The existing three data outcomes remain correct after a change. |
| Contract | Source columns, types, keys and freshness match the agreement. |
| Recovery | Inject a failure and verify rerun, watermark and duplicate safety. |
| Performance | Representative normal/peak inputs, measured runtime/cost and source impact. |
| UAT | Business owner approves the metric and report result. |

The lab's automated tests and controlled fixture checks are useful, but do not prove large-scale performance or enterprise SLA compliance.

---

## Official documentation

- [D4] [Azure Databricks: monitor job costs and performance](https://learn.microsoft.com/azure/databricks/admin/system-tables/jobs-cost).
- [D7] [Databricks job repair and failure troubleshooting](https://docs.databricks.com/aws/en/jobs/repair-job-failures).
- [D8] [Azure Databricks Auto Loader observability](https://learn.microsoft.com/azure/databricks/ingestion/cloud-object-storage/auto-loader/observability).
