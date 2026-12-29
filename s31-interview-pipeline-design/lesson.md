# Session 31 — Pipeline Design and Coding Concepts

**EcomSphere | Data engineering interviews | 60 minutes**

> **About this case study:** EcomSphere is an educational project presented as a realistic industry application. Production workload, infrastructure and scenarios are teaching assumptions. The repository implements a smaller working slice; the production design extends it. Do not present assumptions as measured commercial results or claim work you did not personally perform.

## Learning path

| Time | Main questions |
|---|---|
| 0–18 min | Q13, Q14, Q15 — initial and incremental ingestion |
| 18–35 min | Q16, Q20, Q21 — files, quality and join grain |
| 35–47 min | Q22, Q23 — dimensional modeling and history |
| 47–60 min | Q45, Q52 — SQL and SCD2 |

The remaining questions and coding examples are additional interview practice. The original question numbers are retained so all 52 questions can still be tracked.

**Project references:** Open `s28-release-management-rollback/code/` for the application files referenced below. Table names are logical names (for example, `bronze.bronze_customer`). When running read-only examples in your workspace, substitute your catalog and prefixed schema. Example rows in this document are teaching examples and are not claims about the current contents of your workspace.

---

## Q13. How would you load the first two years of history?

EcomSphere needs historical sales and customer data before its daily incremental pipeline can begin.

Daily raw input is 9.82 GB. At that rate, two years of daily inputs are equivalent to 7.169 TB. This is a useful sizing reference, but the database may retain only the latest state of a record. The actual historical extract must be estimated from the available source data.

### Steps

1. **Agree the starting and ending date.** Confirm which datasets have two years of retained data and which business keys identify records.
2. **Capture a consistent cutoff.** Record the source-side snapshot or change position. The database team must help define how data can be read consistently while the application remains live.
3. **Split the historical extraction.** For example, load month by month or use bounded key ranges. Parallel reads are allowed only within the source database's connection and load limits.
4. **Write to Bronze and validate.** Retain source records; compare counts and totals for each extraction range.
5. **Catch up on changes.** Records created or updated during the historical load must be included using the agreed CDC mechanism.
6. **Start the regular schedule.** Commit the appropriate incremental position only after validation and catch-up are complete.

```mermaid
flowchart TD
    A["Agree historical period and source cutoff"] --> B["Read historical data in controlled chunks"]
    B --> C["Bronze: write and validate"]
    A --> D["Retain changes after cutoff"]
    D --> E["CDC catch-up: process the changes"]
    C --> E
    E --> F["Deduplicate overlaps + reconcile"]
    F --> G["Save committed watermark"]
    G --> H["Daily incremental job"]
```

**Initial sizing:** A 16-worker benchmark over 24–48 hours is a starting plan, not a guarantee. If the actual input were 7.169 TB, the raw transfer alone would require roughly 83 MB/s over 24 hours or 41.5 MB/s over 48 hours. Transformations and validation add time.

**Important:** A history table containing only current rows cannot recreate every past change. Where full change history is required, arrange a retained transaction log or another historical change feed.

**Project connection:** `ingestion.py`, `meta.cdc_watermark`, `meta.load_control`, source schema contracts. The full historical backfill would use the same principles with a dedicated backfill process.

---

## Q14. How do you load only changed relational records?

Query-based CDC reads rows selected using a source update timestamp, such as `updated_at`. A **watermark** is the last successfully committed extraction position.

### Example — UTC timestamps

The scheduled run is at 02:00 IST, equivalent to 20:30 UTC on the previous calendar day. Use UTC consistently for control values.

| Control value | Timestamp |
|---|---|
| Last successful watermark | 12 Aug, 20:30 UTC |
| Overlap | 30 minutes |
| Lower extraction boundary | 12 Aug, 20:00 UTC |
| New fixed upper boundary | 13 Aug, 20:30 UTC |

```mermaid
flowchart LR
    A["12 Aug 20:00<br/>Lower boundary"] --> B["12 Aug 20:30<br/>Previous watermark"]
    B --> C["13 Aug 20:30<br/>New upper boundary"]
    A --> D["Read the full window, including overlap"]
    B --> D
    C --> D
    D --> E["Bronze MERGE"]
    E --> F{"Checks pass?"}
    F -->|Yes| G["Commit new watermark"]
    F -->|No| H["Retain previous watermark"]
```

| Record | Updated at (UTC) | Read? |
|---|---|---|
| O101 | 12 Aug 19:55 | No, before lower bound |
| O102 | 12 Aug 20:15 | Yes, inside overlap |
| O103 | 13 Aug 10:05 | Yes, new change |
| O104 | 13 Aug 20:35 | No, after upper bound; next run |

### Processing sequence

1. Read the previous successful timestamp from the control table.
2. Subtract the overlap to allow a small amount of late data to be read again.
3. Fix the upper boundary once for this extraction window.
4. Apply both boundaries to the source query.
5. Write observed versions to Bronze with their source timestamps and lineage.
6. After processing and required checks succeed, commit the new watermark.

**Follow-up — what if a record changes three times before the next extraction?** A query against a current-state table may see only the last update. A log-based CDC solution is needed if every change or a hard deletion must be captured. A source soft-delete flag or a separate deletion feed can also communicate deletions.

**Project connection:** `meta.cdc_watermark` stores `last_watermark_ts_utc`, `overlap_minutes` and `last_successful_run_id`. `ingestion.py` applies the bounds; `operations.py` finalizes successful progress. The file stream uses its own checkpoint, not this relational watermark.

---

## Q15. What makes the load idempotent? What about late arrivals?

**Idempotency** means processing the same input again does not produce an additional unwanted business effect.

### Example — repeated work

An order item OI101 has quantity 2 and a line amount of 200. The pipeline reads the same source version twice because the first attempt failed after ingestion.

| Step | Source records read | New matching versions inserted | Trusted item count |
|---|---:|---:|---:|
| First attempt | 1 | 1 | 1 |
| Repeat same version | 1 | 0 | 1 |

Revenue remains 200, not 400.

```mermaid
flowchart TD
    A["Incoming observed version"] --> B{"Is this version already in Bronze?"}
    B -->|No| C["Insert raw version"]
    B -->|Yes| D["Skip duplicate version"]
    C --> E["Silver selects correct latest business record"]
    D --> E
    E --> F["Gold updates at one row per order item"]
```

Three different safeguards are needed:

- **Bronze:** Check source identity and version information before inserting a repeated version.
- **Silver:** Choose the correct business state by business key and source sequence. Preserve valid history where required.
- **Gold:** Merge or recompute affected business keys and summary dates instead of adding revenue again.

The repository uses a business key, logical extraction identifier and record hash in its insert-only Bronze merge. A **record hash** is a fingerprint of record values. In a production connector, use reliable source version/event identity and stable extraction windows; a newly generated run ID alone cannot detect all duplicates across different runs.

### What if a record arrives late?

If a source record appears within the 30-minute overlap, it can be picked up again. If it appears with an update timestamp older than the lower boundary, normal extraction may miss it. Detect gaps using reconciliation, source counts or a dependable change feed. Arrange a bounded backfill of the affected interval and verify Gold again.

**Project connection:** `ingestion.py` insert-only MERGE; `silver.py` latest views; `gold.py` sales grain; `meta.load_control` read/write counts and `meta.cdc_watermark`.

---

## Q16. How do you ingest files and handle schema drift?

The event log, product catalog and customer reviews arrive as JSON files in ADLS Gen2. Auto Loader detects new files, and a scheduled run processes available files.

```mermaid
flowchart LR
    A["ADLS JSON folder"] --> B["Auto Loader"]
    B --> C["Bronze Delta tables"]
    B <--> D["Stream checkpoint"]
    B <--> E["Schema tracking location"]
    C --> F["Silver validation"]
    F -->|Valid| G["Trusted data"]
    F -->|Invalid| H["Quarantine"]
```

### How the file ingestion remembers progress

| File | First run | Next scheduled run |
|---|---|---|
| events_001.json | Process | Skip previously processed immutable file |
| events_002.json | Process | Skip previously processed immutable file |
| events_003.json | Not yet present | Process |

Use a separate durable checkpoint for each feed. The **checkpoint** records stream progress; the **schema location** stores schema tracking information when the reader uses schema evolution. Both serve different purposes. Files should be immutable; event-level duplicates still require business-key or event-ID handling.

### What if the JSON structure changes?

**Schema drift:** An incoming record has fields or field types different from the expected contract.

| Incoming change | Possible action |
|---|---|
| New optional field `device_type` | Preserve raw value; review whether the business needs it in Silver |
| Rating changes from integer to free text | Validate; rescue or quarantine incompatible data, and agree the new contract with the source owner |
| Mandatory order ID missing | Critical validation failure; retain record and reason |

The current event adapter reads the raw text, parses expected fields and preserves the JSON payload. The full production JSON feeds can use schema tracking and rescued-data handling as appropriate; do not assume the text adapter automatically evolves all structured columns.

Deleting a checkpoint is not a normal retry. It may cause old files to be discovered again. A controlled replay needs duplicate-safe targets, authorization and validation.

**Project connection:** `ingestion.py` function `ingest_events`; landing and checkpoint volumes; `bronze.bronze_order_event_log`; `silver.py` for validation.

---

## Q17. How do you protect Azure SQL from a heavy Spark extraction?

The application database serves real customers. Analytical ingestion should not create so many connections or scans that orders cannot be placed normally.

### Steps

- Use a source timestamp such as `updated_at` and agree useful database indexes with the database administrator.
- Read only the columns and time range required.
- Limit JDBC parallelism and schedule large history loads during approved periods.
- Consider a read replica where the source architecture permits it.
- Monitor database load and coordinate throttling with the source owner.

**Example:** If a database allows eight concurrent extraction connections, two simultaneous reads using four connections each could consume the agreed budget. Three such reads could exceed it. Consider all active reads, not just one Spark task.

In Spark JDBC, `numPartitions` limits the parallel connections for an individual read/write operation. The `lowerBound` and `upperBound` options define partition strides; they do not filter source rows by themselves. Use an explicit source WHERE condition for the extraction boundary.

**Project connection:** The relational extraction window in `ingestion.py`, dataset configuration, and production JDBC adapter design. The source owner/DBA provides the permitted connection and load limits.

---

## Q18. How do you add a new source to a metadata-driven pipeline?

A metadata-driven pipeline reads configuration to decide which dataset to process and how.

Instead of creating a separate job for every new table, reuse common ingestion and validation logic where possible.

### Example — add a warehouse dataset

| Configuration field | Example |
|---|---|
| source_object | warehouse |
| target_object | bronze_warehouse |
| source_type | JDBC (production adapter) |
| business_key | warehouse_id |
| sequence_column | updated_at |
| load_type | incremental |
| is_active | true |

```mermaid
flowchart TD
    A["meta.pipeline_config"] --> B["Read active datasets"]
    B --> C{"Source type"}
    C -->|Relational| D["Relational ingestion adapter"]
    C -->|JSON| E["File ingestion adapter"]
    D --> F["Bronze"]
    E --> F
    F --> G["Quality rules and Silver"]
    G --> H["Gold and reporting changes if needed"]
```

### What the engineer does

1. Agree the source schema, primary key, updates/deletes and delivery contract.
2. Add or update the dataset configuration and registered schema.
3. Extend the adapter if the source type is not supported.
4. Add quality rules and any new business joins or Gold models.
5. Test initial load, incremental data, replay, invalid records and permissions.
6. Register ownership and monitoring; release after approval.

A configuration row by itself does not create every required transformation. The repository validates datasets against known contracts; the JDBC adapter and warehouse contract must exist before the proposed configuration is accepted.

**Project connection:** `meta.pipeline_config`, `contracts.py`, `config/schema_contracts.json`, `config/dq_rule_catalog.json`, `setup.py`, `ingestion.py` and `runtime.py`.

---

## Q19. What if columns change, source data arrives late, or a source is unavailable?

Do not treat all source issues in the same way. First identify the business impact.

| Situation | Example | Action |
|---|---|---|
| Optional column added | Catalog sends a new description | Preserve incoming data, agree whether Silver needs the column |
| Breaking change | Order ID changes type | Stop affected processing if required; agree a migration and test it |
| File arrives late | Today's product feed is delayed | Check whether approved previous product details may be used under the business contract |
| Source unavailable | Azure SQL cannot be reached | Retry within policy, notify owner, preserve unread source progress |
| Data incomplete | Missing order items for a reporting date | Block affected publication if reporting would be misleading |

If a required source has not arrived, publishing today's output as complete would mislead users. Use the last approved output with its freshness date where the agreement allows, and share the delay with consumers.

**Project connection:** Source contracts and quality rules, file lineage, `meta.cdc_watermark`, `meta.load_control`, quarantine and job failure handling.

---

## Q20. How do you ensure data quality?

A successful Spark execution does not mean that the data is correct.

### Quality rules in EcomSphere

| Check | Example |
|---|---|
| Completeness | Every order must have an order ID |
| Reference integrity | An order item must belong to a valid order and variant |
| Range | Quantity must be positive; review rating must be 1–5 |
| Standardization | Trim whitespace; normalize email and codes |
| Reconciliation | Order total must match the approved calculation |
| Freshness and volume | Required input arrives on time and counts are reasonable |

### Example — invalid order and dependent item

| Order | Expected order amount | Source amount | Result |
|---|---:|---:|---|
| O101 | 110 | 110 | Pass |
| O104 | 110 | 999 | Reject — order total |

The item of O104 may have valid quantity and price but still depends on an invalid order.

```mermaid
flowchart TD
    A["Bronze orders + items"] --> B["Validate order total"]
    B -->|O101 valid| C["Trusted order"]
    B -->|O104 invalid| D["Quarantine order: amount error"]
    C --> E["Validate item reference"]
    D --> F["Quarantine dependent O104 item"]
    E --> G["Silver trusted sales"]
    G --> H["Gold fact and marts"]
    F --> I["Source correction and controlled reprocessing"]
```

### What happens to rejected data?

1. Store the raw record, key and failure reason.
2. Count rejects by rule and dataset.
3. Alert the responsible owner if the agreed severity or threshold is exceeded.
4. Correct the data at the source where possible.
5. Reprocess the corrected version and verify both current rejects and sales.

A warning can allow a record with a flag. A critical rejection prevents it from entering the trusted output; a severe completeness or reconciliation failure may stop publication entirely. **Zero rejects alone does not prove quality:** missing input can also cause zero rejects.

**Project connection:** `silver.py`, `config/dq_rule_catalog.json`, `quarantine.current_rejects`, `quarantine.reject_history`, `silver.silver_data_quality_audit`, `operations.py`.

---

## Q21. How do you prevent duplicate sales when joining orders, payments and shipments?

The sales fact has **one row per order item**. The meaning of one row is called its **grain**.

An order may legitimately have several items, several payment attempts or several shipments. Joining all of them directly can create duplicate sales lines.

### Input example

| Order item | Order | Line amount |
|---|---|---:|
| OI101 | O101 | 110 |

| Payment ID | Order | Status |
|---|---|---|
| P1 | O101 | Failed |
| P2 | O101 | Successful |

| Shipment ID | Order | Status |
|---|---|---|
| S1 | O101 | In transit |
| S2 | O101 | Delivered |

### Incorrect direct join

| Item | Payment | Shipment | Sales amount |
|---|---|---|---:|
| OI101 | P1 | S1 | 110 |
| OI101 | P1 | S2 | 110 |
| OI101 | P2 | S1 | 110 |
| OI101 | P2 | S2 | 110 |
| **4 rows** | | | **440** |

### Correct grain-safe design

```mermaid
flowchart LR
    A["Order item: 1 row, 110"] --> B["Join all attempts and shipments"] --> C["4 rows, 440 incorrect"]
    A --> D["Reduce payment and shipment context to one per order"] --> E["1 row, 110 correct"]
```

Choose the payment and shipment context based on an agreed business rule, or aggregate the required context to order level before joining. Keep detailed payment or shipment events separately if the business needs every attempt.

Check that `order_item_id` remains unique and compare revenue before and after the join. **Order count is different from item count:** count distinct `order_id` when the metric is number of orders.

**Project connection:** `silver.py` chooses safe payment/shipment context; `silver.silver_order_line`; `gold.fact_sales_order_item`; `operations.py` checks grain and sums.

---

## Q22. How did you model Gold and preserve history?

The Gold star schema is the main analytical model. The OBT and summary marts reuse the same trusted sales measures.

### Star schema — sales fact

```mermaid
flowchart TD
    C["dim_customer"] --> F["fact_sales_order_item<br/>1 row per order item"]
    P["dim_product"] --> F
    D["dim_date"] --> F
    CH["dim_channel"] --> F
    PM["dim_payment_method"] --> F
    OS["dim_order_status"] --> F
    W["dim_warehouse"] --> F
    F --> O["ecommerce_sales_obt"]
    F --> M["Sales summary marts"]
```

- **Fact:** A table containing measures for a business event, such as sales quantity or revenue.
- **Dimension:** Descriptive information such as customer, product or date.
- **Surrogate key:** An analytical key identifying a particular dimension record or version.
- **Grain:** What one row represents.

The full Gold design has seven dimensions, four facts (sales order item, inventory snapshot, customer review and order event), one OBT and seven summary marts. The same pattern applies across the models.

### Example — customer changes city

| Customer key | Customer ID | City | Effective from | Effective to | Current |
|---|---|---|---|---|---|
| 101 | C001 | Nashik | 01 Aug | 15 Aug | No |
| 102 | C001 | Pune | 15 Aug | — | Yes |

Use half-open effective intervals: from date inclusive, to date exclusive. On 15 Aug the new version applies.

| Order | Order date | Dimension key | Historical city |
|---|---|---:|---|
| O101 | 10 Aug | 101 | Nashik |
| O102 | 20 Aug | 102 | Pune |

This technique is **SCD Type 2 (Slowly Changing Dimension Type 2)**. Instead of overwriting a tracked attribute, preserve the earlier version and create a new one. Historical sales retain the correct dimension reference.

At 1.25 million new item candidates per day, two years can contain up to 912.5 million item candidates. The design updates affected rows, dimensions and reporting dates rather than relying on a full daily rebuild at that scale.

**Project connection:** `gold.py`: `build_customer_dimension`, `build_sales_fact`, `build_serving`; `gold.dim_customer`, `gold.fact_sales_order_item`, `gold.ecommerce_sales_obt`, `gold.mart_daily_sales`. The reference code rebuilds its small outputs; incremental Gold is the production design.

---

## Q23. How do you handle late-arriving dimensions or out-of-order changes?

There are two different problems.

### Case 1 — fact arrives before the dimension

A sale for customer C005 arrives, but the customer dimension is not available yet.

| Order | Customer ID | Dimension lookup |
|---|---|---|
| O200 | C005 | No match |

If the business allows it, use an unknown dimension member such as key -1 temporarily. Keep the natural key (C005) in traceable source or staging data so the correct version can be resolved when it arrives. Alternatively, delay or quarantine the fact if the relationship is critical.

```mermaid
flowchart LR
    A["Order O200 arrives"] --> B{"Customer version known?"}
    B -->|Yes| C["Use valid customer key"]
    B -->|No| D["Hold or use approved unknown member"]
    D --> E["Customer arrives"]
    E --> F["Resolve order to valid historical version"]
```

### Case 2 — dimension update arrives out of order

We first know a customer moved from Nashik to Pune on 20 Aug. Later, the source sends a missed update to Mumbai effective from 10 Aug.

| History before late update | Effective interval |
|---|---|
| Nashik | 1–20 Aug |
| Pune | 20 Aug onward |

| Corrected history | Effective interval |
|---|---|
| Nashik | 1–10 Aug |
| Mumbai | 10–20 Aug |
| Pune | 20 Aug onward |

Correct the affected intervals and fact references for orders between 10 and 20 Aug. Ensure the dimension has no overlapping intervals and only the correct current row.

**Project connection:** `gold.dim_customer`, sales fact dimension key, `gold.py`, reconciliation in `operations.py`. The supplied reconciliation rejects unresolved unknown customer keys; an unknown-fact policy is a deliberate production design extension, not an automatic behavior.

---

## Q24. How do you ensure all business reports use the same measure?

Use the canonical sales fact and a single agreed revenue definition. Do not independently recreate revenue logic in every dashboard.

### Example reconciliation for one reporting date

| Serving layer | Sales lines | Revenue |
|---|---:|---:|
| Trusted Silver sales | 4 | 440 |
| Gold sales fact | 4 | 440 |
| Gold OBT | 4 | 440 |
| Daily mart (sum of item count and revenue) | 4 | 440 |

```mermaid
flowchart LR
    A["Silver trusted lines"] --> B["Gold fact: canonical measures"]
    B --> C["OBT"]
    B --> D["Summary marts"]
    C --> E["Reconcile count and total"]
    D --> E
    B --> E
```

Compare values for the same reporting dates, eligibility rules and currency. A matching total is not sufficient by itself: check business keys, duplicate grain and completeness as well.

If the business wants revenue excluding refunds or only paid orders, agree the new definition with the owner, add test cases and update the canonical measure. Do not silently change a dashboard's interpretation.

**Project connection:** `silver_order_line`, `fact_sales_order_item`, `ecommerce_sales_obt`, `mart_daily_sales`, and `operations.py` function `metrics`.

---

# Coding interview practice

The questions below include example records and readable solutions. The SQL and PySpark snippets use logical schema names: adapt them to your authorized catalog/schema before executing. The examples are read-only or local in-memory code. No production data changes are required.

## Q45. How do you get the latest record for each customer using SQL?

### Sample Bronze records

| customer_id | email | updated_at | cdc_run_id |
|---|---|---|---|
| C001 | old@example.com | 2026-08-01 | batch_001 |
| C001 | new@example.com | 2026-08-15 | batch_002 |
| C002 | rohan@example.com | 2026-08-03 | batch_001 |

### Steps and solution

1. Group rows into separate customer partitions using `PARTITION BY`.
2. Sort each customer's observations newest first.
3. Assign row numbers starting at 1 within each group.
4. Retain only row number 1.

```sql
WITH ranked AS (
  SELECT customer_id, email, updated_at,
         ROW_NUMBER() OVER (
           PARTITION BY customer_id
           ORDER BY updated_at DESC, cdc_run_id DESC, record_hash DESC
         ) AS rn
  FROM bronze.bronze_customer
)
SELECT customer_id, email, updated_at
FROM ranked
WHERE rn = 1
ORDER BY customer_id;
```

| customer_id | email | Result |
|---|---|---|
| C001 | new@example.com | Newer version |
| C002 | rohan@example.com | Only version |

The extraction identifier and hash help make this example's ordering repeatable. A hash does not determine the true business order of conflicting updates with identical timestamps. For production, use a source change sequence or an explicit conflict resolution rule.

**Project connection:** `silver.py` latest views; `bronze.bronze_customer`; source update timestamp and ingestion lineage.

---

## Q46. How do you find out whether a table's grain is broken?

The trusted sales table must have exactly one row per order item.

| order_item_id | Example count |
|---|---:|
| OI101 | 2 |
| OI102 | 1 |
| OI103 | 1 |

Group by the key that should be unique. Keep only groups with more than one record.

```sql
SELECT order_item_id, COUNT(*) AS copies
FROM silver.silver_order_line
GROUP BY order_item_id
HAVING COUNT(*) > 1;
```

Expected result for the example: OI101, 2. For healthy data the query returns no rows. Also check for missing expected items and null keys: a unique output can still be incomplete.

**Project connection:** `operations.py` compares total row counts with distinct item counts and reconciles Silver with Gold.

---

## Q47. How do you rank orders by sales?

Sales fact is at order-item level, so first sum by order.

| Order | Item revenue |
|---|---:|
| O101 | 80 |
| O101 | 30 |
| O102 | 110 |
| O103 | 90 |

### Solution

```sql
WITH sales AS (
  SELECT order_id, SUM(net_line_amount) AS revenue
  FROM gold.fact_sales_order_item
  GROUP BY order_id
), ranked AS (
  SELECT order_id, revenue,
         DENSE_RANK() OVER (ORDER BY revenue DESC) AS sales_rank
  FROM sales
)
SELECT order_id, revenue, sales_rank
FROM ranked
ORDER BY sales_rank, order_id;
```

| Order | Total revenue | Dense rank |
|---|---:|---:|
| O101 | 110 | 1 |
| O102 | 110 | 1 |
| O103 | 90 | 2 |

- `DENSE_RANK`: Tied values share rank; next rank has no gap.
- `RANK`: Tied values share rank; next rank can have a gap (1, 1, 3).
- `ROW_NUMBER`: Gives each row a different number; add a tie-breaker where needed.

**Project connection:** `gold.fact_sales_order_item`; group using the correct grain before ranking.

---

## Q48. How do you find customers who ordered in every month of a year?

We want customers who have at least one eligible order in each of the 12 months of 2026.

| Customer | Distinct order months | Result |
|---|---:|---|
| C001 | 12 | Included |
| C002 | 11 | Excluded |
| C003 | 12 (multiple orders in some months) | Included |

```sql
SELECT customer_id
FROM source.orders
WHERE order_date >= DATE '2026-01-01'
  AND order_date <  DATE '2027-01-01'
GROUP BY customer_id
HAVING COUNT(DISTINCT MONTH(order_date)) = 12;
```

The date filter restricts the analysis to one year. Counting distinct months ensures multiple orders in January are still counted as one active month. For official reporting, use the trusted eligible order population with the agreed cancellation/refund policy and business timezone.

**Project connection:** Customer and order business keys; order date; Gold date dimension and reporting definitions.

---

## Q49. How would you get the latest version by key in PySpark?

Choose the latest observed version for each customer using the PySpark DataFrame API.

| customer_id | observed version | Row number after sorting |
|---|---|---:|
| C001 | latest | 1 |
| C001 | older | 2 |
| C002 | latest | 1 |

```python
from pyspark.sql import functions as F, Window

bronze = spark.table("bronze.bronze_customer")

# Group observations by customer; order the most recent first.
w = Window.partitionBy("customer_id").orderBy(
    F.col("updated_at").desc(),
    F.col("cdc_run_id").desc(),
    F.col("record_hash").desc(),
)

# Number each customer's versions and retain the latest.
latest = (bronze.withColumn("rn", F.row_number().over(w))
          .filter(F.col("rn") == 1)
          .drop("rn"))

# Display the result; this action triggers execution.
latest.select("customer_id", "email", "updated_at").show()
```

Spark may need a shuffle and sort to group the customer's observations. Transformations such as `withColumn` and `filter` describe the work; an action such as `show` causes execution. Use a reliable source order when timestamps tie; the extra fields above only provide a repeatable ordering for the example.

**Project connection:** `silver.py` selects current records; Bronze history is retained unchanged.

---

## Q50. How do you find order lines with no matching order?

A left anti join returns rows on the left for which no matching key exists on the right.

| Item | Order ID |
|---|---|
| OI101 | O101 |
| OI102 | O102 |
| OI999 | O999 |

| Existing order IDs |
|---|
| O101 |
| O102 |

```python
from pyspark.sql import functions as F

items = spark.table("source.order_item")
orders = spark.table("source.orders")

# Keep only distinct, non-null order reference keys.
keys = orders.select("order_id").where(
    F.col("order_id").isNotNull()
).distinct()

# Keep item rows with no matching source order.
orphans = items.join(keys, "order_id", "left_anti")
orphans.select("order_item_id", "order_id").show()
```

Expected example: OI999 with O999. An existing order can still be rejected by quality rules. To find items with no *trusted* order, use the approved order-key set instead of raw source keys. A null order ID also needs a mandatory-key quality check.

**Project connection:** `silver.py` reference validation; quarantine rejects the affected item with the reason.

---

## Q51. How would you count rejected records by rule?

Support engineers need to see which rules cause most failures.

| Source key | Failed rule |
|---|---|
| O104 | DQ36_ORDER_TOTAL |
| OI104 | ORDER_ITEM_ORDER_REFERENCE |
| O105 | DQ36_ORDER_TOTAL |

For a small Python list:

```python
from collections import Counter

rejects = [
    {"key": "O104", "rule": "DQ36_ORDER_TOTAL"},
    {"key": "OI104", "rule": "ORDER_ITEM_ORDER_REFERENCE"},
    {"key": "O105", "rule": "DQ36_ORDER_TOTAL"},
]

# Count each rule without modifying the original records.
counts = Counter(row["rule"] for row in rejects)
print(dict(counts))
```

Expected result:

```text
{'DQ36_ORDER_TOTAL': 2, 'ORDER_ITEM_ORDER_REFERENCE': 1}
```

For millions of quarantined records, group and count in Spark. Do not collect all rows into driver memory. If a field contains several failure codes, split or normalize the codes according to the stored format before counting per rule.

**Project connection:** `quarantine.current_rejects`, `quarantine.reject_history`, `runtime.py` rejection summary, `silver_data_quality_audit`.

---

## Q52. How would you keep history when a customer's email changes?

### Current dimension

| customer_key | customer_id | email | from | to | current |
|---|---|---|---|---|---|
| 101 | C001 | old@example.com | 01 Aug | — | Yes |

### Incoming source change

| customer_id | email | effective date |
|---|---|---|
| C001 | new@example.com | 15 Aug |

### Expected dimension after SCD2

| customer_key | customer_id | email | from | to (exclusive) | current |
|---|---|---|---|---|---|
| 101 | C001 | old@example.com | 01 Aug | 15 Aug | No |
| 102 | C001 | new@example.com | 15 Aug | — | Yes |

```mermaid
flowchart TD
    A["Incoming customer version"] --> B["Find current dimension version"]
    B --> C{"Tracked attributes changed?"}
    C -->|No| D["No new version on replay"]
    C -->|Yes| E["Close old effective interval"]
    E --> F["Insert new version with new surrogate key"]
    F --> G["Join facts to version valid on order date"]
```

### Implementation approach

1. Deduplicate observations by customer key and reliable source sequence.
2. Compare tracked attributes (for example, using null-safe comparison).
3. Close the old interval and insert a new version.
4. Use the order timestamp to link sales to the correct customer version.
5. Test new customers, unchanged records, genuine changes, duplicates, deletion policy and late updates.

A naïve Delta MERGE with one matching row does not automatically update the old row *and* insert the new row for that same match. Design the staged input or controlled update/insert strategy carefully and test partial-failure recovery. If several changes for one customer occur in the input, preserve the required sequence of historical versions rather than blindly discarding intermediate events.

**Project connection:** `gold.py` function `build_customer_dimension`; `dim_customer`; historical fact join in `build_sales_fact`. The existing implementation constructs intervals from trusted history; a scalable incremental MERGE strategy is a design extension.

---

## Practice without notes

- Explain the difference between a relational watermark and a file checkpoint.
- Draw a before/after example of a duplicated sales join.
- Explain SCD Type 2 using one customer's two versions.
- Solve Q45 and Q49 without looking at the code.

## Technical references

- [Auto Loader FAQ](https://learn.microsoft.com/azure/databricks/ingestion/auto-loader/faq)
- [Auto Loader schema configuration](https://learn.microsoft.com/azure/databricks/ingestion/auto-loader/schema)
- [Spark JDBC options](https://spark.apache.org/docs/latest/sql-data-sources-jdbc.html)
