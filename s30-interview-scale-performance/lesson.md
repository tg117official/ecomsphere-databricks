# Session 30 — Project, Scale and Performance

**EcomSphere interview preparation · 60 minutes**

> [!IMPORTANT]
> This is a training project. Lab results are real. Production volumes, compute and service targets are planning estimates. Claim only work you did yourself.

For each technical answer, give the **decision, reason, evidence and limitation**.

## Session flow

| Time | Topic | Questions |
|---|---|---|
| 0–8 min | Project facts | — |
| 8–28 min | Project and data volume | Q1–Q5 |
| 28–45 min | Compute, run time and peak days | Q6–Q8 |
| 45–60 min | Debugging, optimization and cost | Q9–Q12 |

## Know your project facts

### Profile A — What was implemented and observed in the lab

| Area | Recorded lab implementation |
|---|---|
| Sources | Six simulated relational Delta datasets: customer, orders, order_item, product_variant, payment, shipment; one JSON order_event_log feed. |
| Source connectivity | Local Databricks-managed source tables and a volume. No live Azure SQL or real ADLS source integration was demonstrated by these fixture runs. |
| Ingestion | Query-based timestamp CDC simulation, 30-minute overlap, insert-only Bronze merge, Auto Loader with a checkpoint. |
| Business outputs | Silver trusted customer, order-line and event tables; quality audit; customer SCD2 dimension, sales fact, OBT and daily sales mart. |
| Control | Configuration, watermark, load control, quarantine and pipeline run audit. |
| Compute | Serverless notebook job tasks in the training lab. No benchmark with a 4–8-worker classic cluster. |
| Delivery | Separate Test and release targets in an isolated lab workspace; 14 application tests; v1 validated and released. The S29 CI workflow was configured but no PR triggered it in this rehearsal repository. |
| Schedule | Paused; the six fixture runs were started using explicit batches. |
| Final report | 4 sales lines, 4 orders, 440.00 revenue, average 110.00; 2 customers, 3 dimension versions; 3 events; 0 current rejects. |
| Recovery evidence | Run 4 read 15 relational rows and inserted 0 new Bronze rows; Run 6 read 1 and inserted 0. |

**Recorded six runs**

| Run | Fixture batch | Recorded outcome | Gold revenue after run | Last committed batch |
|---:|---:|---|---:|---:|
| 1 | 1 | Success | 220.00 | 1 |
| 2 | 2 | Reconciliation failed deliberately | 330.00 | 1 |
| 3 | 3 | Setup refused unfinished Batch 2 | 330.00 | 1 |
| 4 | 2 | Success on a fresh rerun; 2 current rejects | 330.00 | 2 |
| 5 | 3 | Success; order corrected | 440.00 | 3 |
| 6 | 3 | Success; duplicate replay did not inflate sales | 440.00 | 3 |

The recorded run durations were about 9, 10, 1.5, 9, 9 and 9 minutes respectively. They reflect this small serverless rehearsal, including orchestration overhead. They are not throughput benchmarks for the proposed production workload.

The release is identified by the job's `release_sha` tag and GitHub commit status `release-validation`.

### Profile B — A consistent proposed production design

**Full architecture:** 12 relational tables from an OLTP database such as Azure SQL and 3 JSON feeds in ADLS Gen2. Bronze has 15 source-aligned tables; Silver has 6 conformed business tables plus a quality audit table; Gold has 7 dimensions, 4 facts, 1 OBT and 7 summary marts. Supporting control, quarantine and governance tables are separate. These are the full schema-guide counts, not the deployed lab counts.

```mermaid
flowchart LR
    R["Azure SQL: 12 source tables"] --> C["Timestamp CDC / JDBC"]
    F["ADLS: 3 JSON feeds"] --> A["Auto Loader"]
    C --> B["Bronze: 15 raw tables"]
    A --> B
    B --> Q{"Quality and latest version"}
    Q -->|Trusted| S["Silver: 6 business + 1 audit"]
    Q -->|Rejected| X["Quarantine"]
    S --> G["Gold: 7 dimensions + 4 facts"]
    G --> O["OBT"]
    G --> M["7 marts"]
    M --> P["Controlled publication"]
```

The proposed publication gate is an improvement beyond the lab, where individual Gold writes can become visible before finalization.

### Production assumptions — one source of truth

| Metric | Normal day | Peak sale scenario (5×) |
|---|---:|---:|
| New orders | 500,000 | 2.5 million |
| New order lines | 1.25 million | 6.25 million |
| Input observations (new or changed rows/events) | 12.03 million | 60.15 million |
| Fresh raw logical input | 9.82 GB (~10 GB) | 49.10 GB (~50 GB) |
| Schedule | 02:00 IST daily | 02:00 IST daily |
| Planned runtime | 75 minutes | Up to 180 minutes |
| Planned completion | 03:15 | 05:00 |
| Data availability target | 06:00 IST | 06:00 IST |
| Time left after planned finish | 165 minutes | 60 minutes |
| Classic job cluster proposal | 1 driver, 4–8 workers | 1 driver, 4–16 workers |
| Example per node | 8 vCPU, 32 GiB RAM | Same node size |

Peak numbers are a stress-test assumption that every source scales 5×, not a forecast of actual sale-day traffic. Runtime and compute settings are starting targets for benchmarking, not guarantees. No production SLA, inventory size, cloud invoice or measured performance is claimed.

**Units:** MB, GB and TB below use decimal units (1 TB = 1,000 GB). RAM uses GiB, the unit in the Azure VM size documentation. Clock times in the design are IST; control timestamps should be stored consistently in UTC.

#### Where the 12.03 million records and 9.82 GB come from

| Source or source group | Input observations/day | Raw payload/day |
|---|---:|---:|
| orders | 1,500,000 | 750 MB |
| order_item | 1,500,000 | 525 MB |
| payment | 750,000 | 300 MB |
| shipment | 1,250,000 | 500 MB |
| inventory_level | 2,000,000 | 400 MB |
| Other 7 OLTP tables | 180,000 | 70 MB |
| **Relational subtotal (12 tables)** | **7,180,000** | **2,545 MB** |
| order event log (JSON) | 4,000,000 | 4,800 MB |
| product catalog (JSON) | 800,000 | 2,400 MB |
| customer review (JSON) | 50,000 | 75 MB |
| **File subtotal (3 feeds)** | **4,850,000** | **7,275 MB** |
| **Total** | **12,030,000** | **9,820 MB** |

An observation is one input record considered for the fresh daily load; it is not necessarily a newly created business entity. The 1.5 million order observations are 500,000 newly created orders plus approximately 1 million existing orders changed since the previous extraction. The 1.5 million order-item observations consist of 1.25 million new items plus 250,000 changed items. Additional reads from an overlap or retry are measured separately. Query-based CDC may observe only the latest state of a row that changed multiple times between extractions.

#### Annual growth and history — calculate, don't guess

| Measure | Calculation | Normal-day estimate |
|---|---|---:|
| Raw input observations per year | 12.03m × 365 | 4.391 billion |
| Raw input bytes per year | 9.82 GB × 365 | 3.584 TB |
| Two-year raw-input equivalent | 9.82 GB × 730 | 7.169 TB |
| New sales fact candidates per year | 1.25m × 365 | 456.25 million |
| Two-year new item candidates | 1.25m × 730 | 912.5 million |

This is a normal-day extrapolation, excluding peak days. The fact numbers are candidates before cancellations, deletes, rejects or other business eligibility. An initial historical extract is **not** necessarily the same size as accumulated CDC observations. The source must actually retain the requested history.

**Example storage budget (illustrative only):**

| Component | Assumption | Estimated retained size |
|---|---|---:|
| Raw landing | 90 days × 9.82 GB/day, assuming all raw input is staged uncompressed | 0.884 TB |
| Bronze | 365 days × 9.82 GB/day × 50% stored-size factor | 1.792 TB |
| Silver order lines | 912.5m × 250 compressed bytes/row | 0.228 TB |
| Gold sales fact | 912.5m × 200 compressed bytes/row | 0.183 TB |
| Gold sales OBT | 912.5m × 400 compressed bytes/row | 0.365 TB |
| **Subtotal for these five components** | Before other tables and versions | **3.452 TB** |

This is not an all-in storage forecast. Dimensions, other facts, marts, inventory snapshots, file formats, logs, checkpoints, Delta history, intermediate files and retention may change it substantially. Treat 50% compression and per-row sizes as assumptions to validate with representative files. An extra 30% headroom on the listed subtotal would make it about 4.49 TB, still excluding unmodeled components. A durable replay/archive policy must preserve whatever history is required; a two-year analytical retention policy does not imply two years of Bronze retention. Confirm retention with business, security and recovery owners before deleting anything.

> The earlier “2 TB per year across all layers” estimate is not defensible without measurements. Approximately 1.8 TB is the illustrative annual Bronze size at 50% of raw bytes, before other layers.

---

## A. Project, business requirements and scale

### Q1. Can you explain your project in two minutes?

**Answer:** EcomSphere is an e-commerce lakehouse designed to provide trusted sales, fulfilment, inventory and customer reporting. The full design combines relational data and JSON feeds. Bronze retains source observations, Silver applies quality checks and resolves current trusted records, and Gold creates dimensional models, a wide sales table and summary marts.

In my training implementation, I exercised the six relational datasets and event feed, incremental ingestion, quality rules, customer history, orchestration, CI/CD and production-failure scenarios using Databricks. I can demonstrate the real six-run results. The full production design is sized using the separate estimates in Profile B.

### Q2. What was your role and what did you personally contribute?

Choose only the work you actually completed: for example, defining source keys, implementing an ingestion task, writing quality checks, testing recovery, configuring job dependencies or preparing the release workflow. Explain one implementation and one result in detail.

**Follow-up:** If the interviewer asks about your team, distinguish individual training work from real collaborative experience. A hypothetical team structure cannot be described as an employer or client project.

### Q3. What are your source systems, and why use different ingestion techniques?

| Proposed source | Contents | Method |
|---|---|---|
| Azure SQL / OLTP (12) | brand, category, warehouse, customer, customer_address, product, product_variant, inventory_level, orders, order_item, payment, shipment | Filtered JDBC extraction of observed changes, or log-based CDC where required |
| ADLS Gen2 / JSON (3) | product catalog, customer reviews, order event logs | Auto Loader with durable schema tracking and checkpoints |

**OLTP** processes day-to-day business transactions. **OLAP** supports analytical queries and aggregations. Reading analytics directly from the transactional database can burden operational workloads.

In the lab these sources are simulated by Delta tables and a managed volume.

### Q4. What data volumes do you handle?

The proposed design processes approximately 12.03 million input observations (9.82 GB raw) on a normal day. It expects 500,000 new orders and 1.25 million new items. It is tested conceptually against a 5× peak scenario of 60.15 million observations and 49.10 GB. The fixture runs are much smaller; do not present the estimates as measured volumes.

**Follow-up:** Why do order observations exceed new orders? Existing order records can also update. The daily source extract can include old business keys with newer values.

### Q5. How much data is stored and how far back do you load?

Use the annual and retained-storage calculations in Profile B. A two-year historical requirement means we need to establish source availability, business retention and replay requirements. A normal-day raw-input equivalent is about 7.17 TB; it is not proof that the initial extract is exactly 7.17 TB. Size the actual backfill from source counts and representative extracts.

**Follow-up:** Business ownership matters. The business must define whether cancelled, refunded or deleted orders are represented in the sales fact, rather than the engineer simply treating every new source row as revenue.

---

## B. Resources, Spark and performance

### Q6. What compute would you choose, and why?

The observed lab used serverless job notebooks. In the proposed Azure production design, I would benchmark classic job compute as one candidate: one driver and 4–8 autoscaling workers, each with 8 vCPU and 32 GiB (for example, Standard_D8ds_v5 if available in the chosen region [D1]).

| Scenario | Worker capacity | Total capacity including driver |
|---|---|---|
| Normal minimum, 4 workers | 32 vCPU, 128 GiB | 40 vCPU, 160 GiB |
| Normal maximum, 8 workers | 64 vCPU, 256 GiB | 72 vCPU, 288 GiB |
| Peak maximum, 16 workers | 128 vCPU, 512 GiB | 136 vCPU, 544 GiB |

A driver coordinates the work. Workers run distributed Spark tasks. These capacities are nominal VM capacities; Spark executors have less usable memory because the runtime and OS need resources too.

Choose job compute or serverless based on workload, network/source compatibility, permissions, startup overhead, control and measured cost. Do not use a fixed worker-count claim for serverless. Benchmark Photon with and without it. It may improve execution time but cost savings depend on the workload and pricing.

### Q7. How long does the pipeline take?

The proposed 75-minute normal-day critical path is a budget, with parallel ingestion routes counted once. It does not add two parallel tasks together.

| Stage | Normal target | Peak budget |
|---|---:|---:|
| Startup and setup | 5 min | 5 min |
| Ingestion (longer parallel branch) | 15 min | 35 min |
| Silver and DQ | 25 min | 60 min |
| Gold | 25 min | 70 min |
| Reconciliation, finalize and publication | 5 min | 10 min |
| **Total** | **75 min** | **180 min** |

At 02:00, 75 minutes ends at 03:15; a full rerun takes another 75 minutes, leaving 90 minutes for investigation and other delay before 06:00. A 180-minute peak run ends at 05:00, leaving 60 minutes, not enough for another full three-hour run.

Why can 10 GB require 75 minutes? The cost of a load includes extraction, setup, joins, data-quality reconciliation and merging against large retained tables, not just reading today's bytes.

### Q8. What happens on a sale day?

Test the 5× inputs before the period. Try the proposed 4–16 worker range and check whether smaller changes in layout, join strategy or source extraction improve the bottleneck. The goal is completion by 05:00, leaving one hour before the 06:00 target.

If a source database can support only a limited number of concurrent connections, extra workers cannot safely exceed that limit. Load testing, source-owner approval, alert thresholds and a recovery plan are required.

### Q9. A normal-day job takes three hours instead of 75 minutes. How do you debug it?

1. Check job and task durations against recent successful runs; identify the longest task.
2. Compare input observations, file counts, data freshness and configuration changes in load control.
3. Inspect the Spark UI/query profile: stage time, task distribution, shuffle size, spill, CPU and memory.
4. Inspect the execution plan for missing filters, large joins, skew or inefficient scans.
5. Identify the constraint (source, driver, executor, disk, network, storage or query plan).
6. Change one thing, run equivalent inputs, then compare duration, correctness and cost. [D2]

**Follow-up:** If one task is doing much more work than others, adding many workers may only increase idle capacity.

### Q10. How do you optimize large Delta tables and Spark joins?

| Problem | Candidate action |
|---|---|
| Large scan on Gold orders | Push filters early, select needed columns, inspect pruning/data skipping; consider liquid clustering after workload testing. |
| Thousands of small files | Review file sizes and write pattern; compact via supported `OPTIMIZE` or managed optimization. |
| Shuffle-heavy joins | Verify join cardinality and filter; broadcast a genuinely small side when appropriate. |
| Skewed key | Look for a few slow tasks; evaluate AQE, pre-aggregation or carefully designed salting. |
| Executor spill | Reduce input width, improve partitioning or consider more memory per worker. |
| Driver out of memory | Avoid collecting large datasets to the driver. Keep distributed computation distributed. |

**AQE (Adaptive Query Execution)** adjusts certain execution decisions using runtime statistics. **Shuffle** redistributes data across partitions, often for joins and grouping. **Skew** means some partitions contain disproportionately more work. **Spill** moves intermediate data to disk under memory pressure.

`OPTIMIZE` improves physical layout; `VACUUM` removes eligible old data files. They serve different purposes. Retention must preserve the required time travel and recovery window. Liquid clustering is a layout choice, not a reason to combine incompatible clustering and Z-order settings. [D2, D3]

### Q11. How do you control Databricks costs?

Tag workloads, measure cost per successful load, process only changes, avoid unnecessary scans and idle compute, and benchmark node sizes/autoscale. A data engineer works with the platform team to review compute quotas and spending.

Example for the proposed normal classic job: average 6 workers plus 1 driver for 1.25 hours = 8.75 VM-node-hours if all seven nodes are present for that duration. Actual autoscaling and start/stop times change the number. VM-node-hours are not DBUs or a bill. Include compute usage, cloud resources, storage, I/O and applicable pricing. When available and authorized, use `system.billing.usage` and job cost/performance system tables. [D4]

### Q12. Why Delta Lake instead of just Parquet? Which runtime did you use?

Parquet is a columnar file format. Delta adds a transaction log and table semantics, enabling changes, reliable table commits, MERGE and version history. A Delta table commonly stores its data in Parquet files, plus transaction-log information.

Know the actual runtime/compute type of your workspace rather than invent a version. In a classic cluster, verify the configured Databricks Runtime, Spark version and Python version; on serverless, check the environment/runtime information available to you. Report the version you actually used. Never infer the lab's version from a proposed VM type.

---

## Official documentation

- [D1] [Azure Ddsv5 VM sizes](https://learn.microsoft.com/azure/virtual-machines/sizes/general-purpose/ddsv5-series).
- [D2] [Spark UI: investigate skew and spill](https://docs.databricks.com/aws/en/optimizations/spark-ui-guide/long-spark-stage-page).
- [D3] [Azure Databricks data skipping and table layout](https://learn.microsoft.com/azure/databricks/delta/data-skipping).
- [D4] [Azure Databricks: monitor job costs and performance](https://learn.microsoft.com/azure/databricks/admin/system-tables/jobs-cost).
