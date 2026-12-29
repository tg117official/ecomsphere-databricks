# Session 30 — Project, Scale and Performance

**EcomSphere | Data engineering interviews | 60 minutes**

> **About this case study:** EcomSphere is an educational project presented as a realistic industry data platform. Its production architecture, volumes, compute, storage, timings and team processes are agreed teaching assumptions, not measured commercial results. The repository implements a smaller working slice of this design. Use the production scenario to learn and justify decisions; describe only the work you actually performed when asked about personal experience.

## Learning path

| Time | Main questions |
|---|---|
| 0–15 min | Q1, Q3, Q4 — project, sources and workload |
| 15–30 min | Q5, Q6 — storage and compute |
| 30–45 min | Q7, Q8 — schedule and peak load |
| 45–60 min | Q9, Q10 — troubleshooting and optimization |

Q2, Q11 and Q12 are additional interview practice. All 12 questions are included and can be read independently.

**Where to look in the repository:** File paths below refer to the application snapshot in `s28-release-management-rollback/code/` unless otherwise stated. Session 29 documents the later release exercise. Table names use logical schemas such as `meta` and `gold`; the deployed schema names include your environment prefix.

---

## Q1. Can you explain your project in two minutes?

### Interview answer

EcomSphere is an e-commerce data platform built using Azure and Databricks. It brings together orders, payments, shipments, customer details, product information, stock levels and customer feedback.

The purpose is to provide reliable data for business teams to make decisions. Instead of querying the application database directly, data is collected, cleaned and organized into analytical tables.

### How the project works

```mermaid
flowchart TD
    A["Azure SQL: 12 business tables"] --> B["Relational ingestion: JDBC + CDC"]
    C["ADLS Gen2: 3 JSON feeds"] --> D["File ingestion: Auto Loader"]
    B --> E["Bronze: 15 source-aligned tables"]
    D --> E
    E --> F["Quality checks and transformations"]
    F -->|Valid data| G["Silver: trusted business entities"]
    F -->|Invalid data| H["Quarantine: record + failure reason"]
    G --> I["Gold: star schema"]
    I --> J["One Big Table and summary marts"]
    J --> K["Reconcile and publish approved data"]
    K --> L["Business dashboards and analysis"]
```

| Layer | Main responsibility | Full project design |
|---|---|---|
| Bronze | Preserve source records and their history | 15 tables |
| Silver | Validate, clean and integrate business data | 6 business tables + 1 quality audit |
| Gold | Prepare data for reporting | 7 dimensions, 4 facts, 1 One Big Table (OBT), 7 marts |
| Support | Track progress, quality, failures and access | Meta, Quarantine, Governance |

- **CDC (Change Data Capture):** Find new or changed source records instead of loading an entire relational table every day.
- **OBT (One Big Table):** A wide analytical table that combines related fact and dimension attributes for convenient reporting.
- **Mart:** A reporting table designed for a particular business question, such as daily sales.

### Business value

- Sales analysts compare revenue by product and date.
- Operations teams monitor delayed shipments and stock availability.
- Marketing teams study customer activity and reviews.
- Data engineers can investigate a wrong number by tracing it back to the original source.

**Project connection:** `resources/jobs.yml` describes the pipeline tasks; `notebooks/ecomsphere/ingestion.py`, `silver.py` and `gold.py` implement the core stages. The full design is described in the EcomSphere schema guide.

---

## Q2. What was your role and what did you personally contribute?

### Interview answer

A data engineer on EcomSphere is responsible for bringing data from sources, preparing trusted business tables, maintaining automated jobs, and making sure the data is correct and available on time.

### What this role includes

| Responsibility | Example in EcomSphere |
|---|---|
| Source ingestion | Implement incremental extraction of orders and file ingestion of events |
| Data quality | Validate order totals and detect missing customer or product references |
| Data modeling | Build sales facts at order-item level and maintain customer history |
| Automation | Configure job dependencies, retry rules and scheduling |
| Delivery | Test changes, review pull requests and deploy approved versions |
| Support | Investigate failed runs, reconcile data and communicate delays |

When answering about **your contribution**, choose two or three tasks you actually implemented or tested. Explain the problem, your action and the result. If the interviewer asks about teamwork, explain the role you performed and how you would work with other people in the production scenario. Do not invent an employer, client or years of experience.

**Project connection:** The ingestion, Silver and Gold modules, automated tests in `tests/`, and Jobs configuration are the places where these responsibilities turn into working code.

---

## Q3. What are your source systems, and why use different ingestion techniques?

EcomSphere has two types of sources.

| Source | Business data | Extraction method |
|---|---|---|
| Azure SQL database | brand, category, warehouse, customer, customer_address, product, product_variant, inventory_level, orders, order_item, payment, shipment | JDBC with timestamp-based incremental extraction |
| Azure Data Lake Storage (ADLS Gen2) | product catalog, customer reviews, order event logs | Auto Loader for incoming JSON files |

### Why two methods?

**Relational data — Azure SQL**

1. Customers place orders through the e-commerce application.
2. The application inserts or updates records in the database.
3. Databricks uses JDBC (Java Database Connectivity) to read records whose source update timestamp falls within the required window.
4. The original values and load information are stored in Bronze.

**File data — ADLS Gen2**

1. Partner and application systems send JSON files to the data lake.
2. Auto Loader discovers new files.
3. It remembers processed files using a **checkpoint**, a durable record of processing progress.
4. The raw data and file name are retained in Bronze.

Both routes run as part of a scheduled pipeline at 02:00 IST. A file does not need to trigger the full pipeline as soon as it arrives.

**Why not run reports on Azure SQL?** OLTP (Online Transaction Processing) systems handle application transactions, such as placing an order. OLAP (Online Analytical Processing) systems handle large reporting queries. Separating these workloads helps protect the customer-facing application.

**Project connection:** `meta.pipeline_config`, `contracts.py`, `ingestion.py`. The application demonstrates the extraction logic on source Delta tables and the event-feed adapter; the production SQL and ADLS connectors follow the same control model.

---

## Q4. What data volumes do you handle?

### Normal-day workload

| Source or group | New or changed records per day | Raw data per day |
|---|---:|---:|
| orders | 1,500,000 | 750 MB |
| order_item | 1,500,000 | 525 MB |
| payment | 750,000 | 300 MB |
| shipment | 1,250,000 | 500 MB |
| inventory_level | 2,000,000 | 400 MB |
| Other seven relational tables | 180,000 | 70 MB |
| **Relational subtotal** | **7,180,000** | **2,545 MB** |
| Order event JSON | 4,000,000 | 4,800 MB |
| Product catalog JSON | 800,000 | 2,400 MB |
| Customer review JSON | 50,000 | 75 MB |
| **JSON subtotal** | **4,850,000** | **7,275 MB** |
| **Daily total** | **12,030,000** | **9,820 MB (9.82 GB)** |

These are fresh input observations, meaning records considered for the daily extraction, not necessarily newly created business entities. Overlap reads and retries are tracked separately.

### Why 1.5 million order records for only 500,000 new orders?

An existing order can change after it is placed, for example when its payment or delivery status changes.

| Source records selected today | Count |
|---|---:|
| New orders | 500,000 |
| Existing orders updated today | 1,000,000 |
| **Total order observations** | **1,500,000** |

Similarly, 1.25 million new order items and 250,000 changed order items make 1.5 million order-item observations. Do not call all these observations new orders or new sales.

### Average record size and peak volume

10 GB is an approximate figure for the fresh raw payload. JSON event and catalog records are often larger than narrow relational records, which explains why JSON represents more bytes despite fewer records.

```mermaid
flowchart LR
    A["Daily RDBMS: 7.18m records / 2.545 GB"] --> C["Total: 12.03m / 9.82 GB"]
    B["Daily JSON: 4.85m records / 7.275 GB"] --> C
    C --> D["Peak test: 5x = 60.15m / 49.10 GB"]
```

**Project connection:** `meta.load_control` contains `records_read`, `records_written`, extraction boundaries and dataset names. These counts help compare expected and actual ingestion. File lineage in Bronze and streaming progress help monitor JSON intake.

**Follow-up:** Why can records read exceed records written? A replay or CDC overlap may read the same source record again. Duplicate-safe ingestion can avoid inserting another copy of the same version.

---

## Q5. How much data is stored and how far back do you load?

The business wants **two years of analytical history**. Older data may be moved to an archive according to the agreed retention policy.

### Step 1 — Estimate how much raw data arrives

All storage sizes use decimal units: 1 TB = 1,000 GB.

| Period | Calculation | Raw input equivalent |
|---|---|---:|
| One day | 9.82 GB | 9.82 GB |
| One year | 9.82 × 365 | 3.584 TB |
| Two years | 9.82 × 730 | 7.169 TB |

This is the accumulated daily input, not necessarily the exact size of an initial historical database extract. The database may store current states instead of every past update.

At 1.25 million new order items a day, there can be up to 456.25 million new sales fact candidates in one year and 912.5 million in two years, before exclusions for invalid or ineligible records.

### Step 2 — Decide how much history each layer needs

| Storage area | Retention and sizing basis | Estimated size |
|---|---|---:|
| Raw staging | 90 days of all inputs (assume secure export staging for SQL) | 0.884 TB |
| Online Bronze | 365 days, at 50% of raw input size | 1.792 TB |
| Older Bronze archive | Previous 365 days, same estimated stored-size factor | 1.792 TB |
| Silver order lines | Two-year candidate count × 250 stored bytes | 0.228 TB |
| Gold sales fact | Two-year candidate count × 200 stored bytes | 0.183 TB |
| Gold sales OBT | Two-year candidate count × 400 stored bytes | 0.365 TB |
| Other Silver and Gold tables, marts, quarantine and control data | Initial planning allowance; includes inventory, events, reviews and dimensions | 0.900 TB |
| **Estimated data subtotal** | | **6.144 TB** |
| **30% working headroom** | Extra space for Delta versions, intermediate work and growth | **1.843 TB** |
| **Initial capacity budget** | | **About 8 TB** |

The earlier five-component subtotal of 3.452 TB did not include the older archive, other tables or working space. The broader budget above adds those allowances. Compression, bytes per row, other-table allowance and headroom are planning inputs, not measured storage. Separate disaster-recovery copies and cloud replication are outside this estimate. Recheck the budget using actual table sizes and retention before committing to capacity.

### Step 3 — Understand why each layer consumes storage

```mermaid
flowchart TD
    A["Daily raw input: 9.82 GB"] --> B["Raw staging: 90 days"]
    B --> C["Bronze: online 365 days"]
    C --> D["Older archive: previous 365 days"]
    C --> E["Silver: trusted data"]
    E --> F["Gold: facts, dimensions, OBT, marts"]
    E --> G["Quarantine and audit"]
```

Even when data is compressed, maintaining several copies at different grains, history and Delta versions requires storage. A retention policy must protect required replay and time travel before old files are removed.

**Project connection:** Gold tables are built in `gold.py`; the support metadata and table layouts are defined in `contracts.py` and `setup.py`. Storage and retention are governed centrally in the production design.

---

## Q6. What compute would you choose, and why?

For EcomSphere, start with a classic Databricks job compute configuration sized to the expected join and merge work. Measure it against representative normal and peak inputs before treating it as a production benchmark.

| Setting | Proposed normal setting |
|---|---|
| VM type | Azure Standard_D8ds_v5 or an equivalent available SKU |
| Per node | 8 vCPU, 32 GiB RAM |
| Driver | 1 |
| Workers | Autoscale from 4 to 8 |
| Peak test worker range | 4 to 16 |

### What does a cluster actually do?

```mermaid
flowchart TD
    A["Driver: creates Spark execution plan"] --> B["Worker 1: executor tasks"]
    A --> C["Worker 2: executor tasks"]
    A --> D["Worker 3: executor tasks"]
    A --> E["Worker 4 and more: executor tasks"]
    B --> F["Distributed read / join / write"]
    C --> F
    D --> F
    E --> F
    F --> G["Delta tables"]
```

- **Driver:** Coordinates the Spark job and schedules tasks; it should not hold all the data.
- **Worker:** A machine that runs the distributed work.
- **Executor:** A process on a worker that processes tasks and may cache data.
- **Partition:** A portion of the data that Spark can process independently.
- **Autoscaling:** Adds or removes workers within the configured limits as demand changes.

### How much compute is this?

| Configuration | Workers only | Driver + workers |
|---|---|---|
| 4 workers | 32 vCPU / 128 GiB | 40 vCPU / 160 GiB |
| 8 workers | 64 vCPU / 256 GiB | 72 vCPU / 288 GiB |
| 16 workers | 128 vCPU / 512 GiB | 136 vCPU / 544 GiB |

These are VM capacities; some memory is reserved for the OS and Spark runtime.

### Why not choose only by the daily 9.82 GB input?

- Bronze ingestion reads new or changed records.
- Silver joins orders with items, payments and shipments and validates their relationships.
- Gold resolves history and updates affected sales rows and reporting dates.
- These operations may read retained data and shuffle records between workers. A large historical scan is different from reading just today's files.

### How do we validate the choice?

Run equivalent data on different node counts. Compare runtime, CPU use, memory/spill, Spark task distribution, correctness, source load and actual cost. More workers are useful when work can be divided across them. If the source database is the bottleneck, more workers may not help.

**Project connection:** `resources/jobs.yml` defines the application job. Classic compute is the proposed production sizing model; the supplied notebook job uses serverless tasks. Serverless manages compute for you, so a fixed worker count does not describe its allocation. Use Jobs and Spark UI metrics to compare execution.

---

## Q7. How long does the pipeline take?

The pipeline is scheduled daily at **02:00 IST**. The planned normal run takes 75 minutes and the peak-day budget is 180 minutes. Business reporting must be available by **06:00 IST**.

| Stage | Normal day | Peak day |
|---|---:|---:|
| Setup and startup | 5 min | 5 min |
| Ingestion (longer parallel route) | 15 min | 35 min |
| Silver and quality | 25 min | 60 min |
| Gold modeling | 25 min | 70 min |
| Reconciliation, finalize and publication | 5 min | 10 min |
| **Total** | **75 min** | **180 min** |

```mermaid
flowchart TD
    A["02:00 Start"]
    A --> B["Setup: 5 min"]
    B --> C["Relational ingestion"]
    B --> D["File ingestion"]
    C --> E["Both complete: 02:20"]
    D --> E
    E --> F["Silver + DQ: until 02:45"]
    F --> G["Gold: until 03:10"]
    G --> H["Reconcile + publish: until 03:15"]
    H --> I["03:15 to 06:00: 165 min remaining"]
```

The 15-minute ingestion allowance is the longer of the two parallel routes, including its coordination. If one takes 10 minutes and the other 15 minutes, their parallel elapsed time is about 15 minutes, not 25.

| Scenario | Planned finish | Time remaining until deadline |
|---|---|---:|
| Normal run | 03:15 | 165 min |
| Peak run | 05:00 | 60 min |

On a normal day, repeating the whole 75-minute run can still leave 90 minutes for other delay. On a peak day, repeating a three-hour job cannot meet the deadline. Safe recovery from the affected stage becomes important.

**Project connection:** `resources/jobs.yml` contains task dependencies and scheduling. Jobs run history provides task durations; `governance.pipeline_run_audit` and `meta.load_control` capture start/end times and status.

---

## Q8. What happens on a sale day?

A major sale means more orders, payments, stock changes and customer events. Test a scenario where all source input observations grow five times.

| Metric | Normal day | 5× peak scenario |
|---|---:|---:|
| New orders | 500,000 | 2.5 million |
| New order items | 1.25 million | 6.25 million |
| Input observations | 12.03 million | 60.15 million |
| Raw input | 9.82 GB | 49.10 GB |
| Workers | 4–8 | 4–16 |
| Runtime budget | 75 min | 180 min |
| Finish | 03:15 | 05:00 |
| Reporting deadline | 06:00 | 06:00 |

### How the team prepares

1. Test peak-size data in a safe environment before the sale.
2. Identify stages that grow disproportionately with data volume.
3. Increase the worker maximum only if the processing benefits.
4. Agree SQL connection limits with the database team.
5. Check file layout, skewed joins and affected Gold partitions or clustering ranges.
6. Set appropriate alerts and prepare a recovery plan.

Adding twice as many workers does not guarantee twice the processing speed. Database read limits, file sizes and unequal work distribution can still slow the job.

**Project connection:** Job compute policy, `resources/jobs.yml`, Spark UI, `meta.load_control` and monitoring. The fivefold load is a stress-test scenario used to justify these decisions.

---

## Q9. A normal-day job takes three hours instead of 75 minutes. How do you debug it?

The first step is not to increase cluster size. Find the stage that is responsible for the delay.

### Example investigation

| Stage | Normal | Slow run |
|---|---:|---:|
| Setup | 5 min | 5 min |
| Ingestion | 15 min | 15 min |
| Silver | 25 min | 130 min |
| Gold | 25 min | 25 min |
| Reconciliation | 5 min | 5 min |
| **Total** | **75 min** | **180 min** |

This example isolates Silver: it is responsible for all 105 extra minutes.

```mermaid
flowchart TD
    A["Run takes 180 min instead of 75"] --> B["Jobs UI: compare task durations"]
    B --> C["Silver is slow"]
    C --> D["Compare input rows, files, and recent code"]
    D --> E["Spark UI: stages and task metrics"]
    E --> F{"What is the bottleneck?"}
    F -->|"One or few long tasks"| G["Investigate skew"]
    F -->|"Spill or memory pressure"| H["Reduce data width or improve memory"]
    F -->|"Large scan or shuffle"| I["Inspect filters, joins and layout"]
    G --> J["Change one thing; test equivalent input"]
    H --> J
    I --> J
    J --> K["Compare duration, cost and correct output"]
```

### What to look for

- **Shuffle:** Spark moves data between workers for operations such as joins and grouping. Too much movement can be slow.
- **Skew:** A few partitions receive much more data than the others. One slow task can delay the entire stage.
- **Spill:** Spark writes intermediate data to disk when it cannot fit in memory.
- **Execution plan:** The operations Spark intends to perform; check it for unnecessary joins, full scans or missing filters.

After finding the cause, fix it in Dev/Test, compare equivalent input and validate output before release. Keep the incident owner informed when the deadline is at risk.

**Project connection:** Jobs UI, Spark UI, `meta.load_control`, `governance.pipeline_run_audit`, `silver.py` and the deployed release SHA. Query plans and metrics narrow down the exact operation.

---

## Q10. How do you optimize large Delta tables and Spark joins?

Optimization starts by identifying the problem rather than applying every available feature.

### Example — data skew

One popular product can have far more order items than other products. A join or aggregation grouped by that product can place much of the work on one partition.

| Partition | Example rows before adjustment | Work distribution |
|---|---:|---|
| P1 | 900,000 | Very heavy |
| P2 | 40,000 | Small |
| P3 | 30,000 | Small |
| P4 | 30,000 | Small |

```mermaid
flowchart LR
    A["Large join input"] --> P1["P1: 900,000"]
    A --> P2["P2: 40,000"]
    A --> P3["P3: 30,000"]
    A --> P4["P4: 30,000"]
    P1 --> B["Stage waits for slow task"]
    P2 --> B
    P3 --> B
    P4 --> B
```

Adding workers alone does not automatically split the oversized partition. First investigate key distribution and join logic.

| Problem observed | Action to investigate |
|---|---|
| Full scans on large Delta tables | Read required columns and filter relevant dates early; evaluate data skipping and liquid clustering |
| Many small files | Compact files with supported `OPTIMIZE` or managed optimization |
| Large shuffle | Filter early, ensure join keys are correct, broadcast a truly small table when appropriate |
| Skewed joins | Examine AQE, pre-aggregate where valid, or use carefully designed salting |
| Excessive spill | Reduce columns and data sizes per task, improve partitioning, or choose more memory |
| Driver runs out of memory | Avoid `collect()` on millions of records |

**Terms:**

- **Broadcast join:** Sends a small input to executors so the large input does not need a full shuffle for that join.
- **AQE (Adaptive Query Execution):** Spark can adjust some decisions, including skew handling, after seeing execution statistics.
- **Salting:** Adds a controlled extra key to distribute a badly skewed join or grouping. It must preserve correct results.
- **Data skipping:** Uses file information to avoid reading files unlikely to contain matching rows.
- **Liquid clustering:** Organizes data around chosen access patterns; choose layout after evaluating queries.
- **OPTIMIZE:** Improves physical file layout. **VACUUM** removes eligible old files; it is not a substitute for file compaction or a reason to shorten the required recovery history.

**Project connection:** `silver.py` joins transactional entities; `gold.py` creates analytical tables. Use Spark query plans, stage metrics and Delta table statistics to inspect these operations. At scale, update affected data rather than blindly rebuilding every table.

---

## Q11. How do you control Databricks costs?

Cost optimization means meeting the reporting deadline and quality goals without paying for unnecessary work.

1. Load only new/changed data; do not repeatedly extract all history.
2. Schedule the workload and avoid compute running unused.
3. Use a tested autoscale range rather than an arbitrarily large cluster.
4. Read only the required data, avoid duplicate processing and optimize expensive joins.
5. Monitor actual cost by job, environment and successful data load.
6. Test Photon (Databricks' optimized execution engine) if suitable; compare total cost, not just execution time.

### Simple compute calculation

A normal 75-minute run is 1.25 hours. If the classic cluster averages 6 workers and 1 driver present throughout the run:

```text
7 nodes × 1.25 hours = 8.75 VM-node-hours
```

VM-node-hours are a planning quantity, not a cloud bill. Databricks usage units (DBUs), actual VM usage, storage, networking and pricing all matter. Autoscaling and startup change the actual usage.

**Project connection:** Job tags, authorized billing system tables such as `system.billing.usage`, Jobs run duration and the load counts in `meta.load_control`.

---

## Q12. Why Delta Lake instead of just Parquet? Which runtime did you use?

Parquet is a columnar file format. Delta Lake uses data files and a transaction log to manage a reliable table.

```mermaid
flowchart LR
    A["Delta table"] --> B["Parquet data files"]
    A --> C["_delta_log: transactions and table versions"]
    C --> D["Read consistent version"]
    C --> E["MERGE and history"]
```

| Requirement in EcomSphere | Why Delta helps |
|---|---|
| Insert source versions without duplicate writes | Use MERGE with a defined match condition |
| Update trusted records | Use table mutations and controlled transformations |
| Investigate changes after job failure | Inspect table history and available earlier versions |
| Preserve a consistent table state | Delta commits table changes as transactions |

A Delta table transaction does not automatically make every table in the whole pipeline one transaction.

### What is Databricks Runtime?

It is the software environment used to execute a workload, including Spark and compatible libraries. Select a supported runtime or serverless environment compatible with your libraries, required features and testing policy. Verify the actual configured version in the workspace; the supplied job does not specify a classic runtime version. Do not confuse the Azure VM SKU with the runtime version.

**Project connection:** `ingestion.py` uses Delta MERGE; `operations.py` validates output; Jobs compute settings identify the execution environment. `DESCRIBE HISTORY` helps investigate Delta writes.

---

## Quick interview practice

- Explain why 12.03 million input records do not represent 12.03 million new orders.
- Explain why the 8 TB capacity budget is not a measured storage total.
- If ingestion is fast but one Silver task is slow, what would you inspect first?
- On a peak day, how much recovery time is available before 06:00?

## Technical references

- [Azure Ddsv5 VM sizes](https://learn.microsoft.com/azure/virtual-machines/sizes/general-purpose/ddsv5-series)
- [Databricks Spark UI troubleshooting](https://docs.databricks.com/aws/en/optimizations/spark-ui-guide/long-spark-stage-page)
- [Data skipping and table layout](https://learn.microsoft.com/azure/databricks/delta/data-skipping)
- [Job cost and performance monitoring](https://learn.microsoft.com/azure/databricks/admin/system-tables/jobs-cost)
