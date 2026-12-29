# Session 31 — Pipeline Design and Coding Concepts

**EcomSphere interview preparation · 60 minutes**

> [!IMPORTANT]
> This is a training project. Lab results are real. Production volumes, compute and service targets are planning estimates. Claim only work you did yourself.

For each technical answer, give the **decision, reason, evidence and limitation**.

## Session flow

| Time | Topic | Questions |
|---|---|---|
| 0–18 min | Loading data | Q13–Q19 |
| 18–36 min | Quality, grain and history | Q20–Q24 |
| 36–48 min | SQL concepts | Q45–Q48 |
| 48–60 min | PySpark, Python and SCD2 concepts | Q49–Q52 |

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

## C. Ingestion, reliability and modeling

### Q13. How would you load the first two years of history?

Agree on a consistent source cut-off, retention and business keys. Extract historical chunks by time/key using controlled parallel reads; stage and validate each chunk. Coordinate CDC catch-up around the snapshot so no changes are lost, deduplicate overlaps, reconcile source counts and amounts, then initialize the incremental position only after validation.

The earlier idea of roughly 16 workers over 1–2 days is a benchmark starting point, not a measured duration. If actual retained history happened to equal 7.169 TB, moving that volume in 24–48 hours alone needs roughly 83–41 MB/s average raw throughput before processing and joins. Check source availability and connection limits; do not assume parallel JDBC alone delivers that.

### Q14. How do you load only changed relational records?

Read the last committed timestamp, subtract the overlap, and fix a source-side upper bound for the new extraction. Read changed rows within that range, attach lineage and merge into Bronze. Advance the durable watermark only after processing checks pass.

A **watermark** is the saved extraction position. The lab uses UTC and a 30-minute overlap. Production should use a consistent timestamp precision/timezone and a stable ordering or snapshot strategy.

**Follow-up:** Query-based CDC misses intermediate changes overwritten between two reads and may miss hard deletes. Use source soft-delete flags, a deletion feed or log-based CDC when those requirements matter.

### Q15. What makes the load idempotent? What about late arrivals?

Idempotency means a repeat does not produce unwanted extra business effects. The lab Bronze merge checks the business key, logical batch and record hash before inserting. Silver picks the newest record and Gold is rebuilt at its defined grain. Run 4 read 15 rows but inserted none; Run 6 read one but inserted none.

In production, use durable source event/version identity and consistent window handling rather than asking an operator to select a fixture batch. Late records beyond the overlap can be missed; monitor source/control totals and perform a bounded backfill or reconcile against another authoritative change feed.

### Q16. How do you ingest files and handle schema drift?

Auto Loader discovers new files and retains its stream progress in a checkpoint. Use a separate checkpoint for each independent feed. Review changes in schema tracking, rescued data and invalid records; distinguish a compatible new column from breaking type or contract changes. Update Silver intentionally after reviewing requirements.

File arrival does not have to trigger the entire pipeline. EcomSphere's proposed daily schedule can poll for new files and relational changes together. Changing or deleting a checkpoint may make old files visible again; any replay needs a duplicate-safe target and explicit plan. [D5]

### Q17. How do you protect Azure SQL from a heavy Spark extraction?

Agree with the database owner on indexed timestamp filters, query window, connection count, read replica where available and extraction schedule. Use predicate pushdown (execute safe filters in the source), select required columns and avoid unrestricted parallel connections.

Spark JDBC's `numPartitions` caps per-operation concurrent JDBC connections. The `lowerBound` and `upperBound` options determine partition strides, not a data filter; use an actual WHERE clause for an extraction window. Account for multiple parallel datasets when agreeing total connection limits. [D6]

### Q18. How do you add a new source to a metadata-driven pipeline?

1. Agree the schema, key, change sequence, freshness target and DQ contract.
2. Add source configuration and schema or connector support.
3. Implement necessary validation and Silver/Gold transformation logic.
4. Test initial extraction, incremental changes, retries, deletes and drift.
5. Register ownership, permissions, lineage, alerts and the recovery procedure.

Metadata makes common load behavior configurable. It does not mean any entirely new source or new business definition needs zero code.

### Q19. What if columns change, source data arrives late, or a source is unavailable?

Classify the change: additive, incompatible or missing data. Retain raw input and errors where possible, alert the owners and decide whether the dependent product can safely publish. Do not advance the relevant source position past unread data. Keep the prior approved output visible if publication would be incorrect. Resume from the agreed checkpoint/window after fixing the source.

Full-design example: if product catalog JSON arrives late, sales may or may not be publishable using the previous approved product data. The product owner must define that dependency and permitted staleness.

### Q20. How do you ensure data quality?

| Category | Example |
|---|---|
| Completeness | Order ID is mandatory. |
| Referential integrity | The item belongs to a trusted order and variant. |
| Domain and range | Quantity and money must meet business rules. |
| Reconciliation | Order amounts match calculated line/discount/tax/shipping totals within the approved tolerance. |
| Freshness and volume | Data arrived by the agreed time and volume is reasonable for that business day. |

The lab applies a selected subset of the 50-rule catalog. It quarantined O004 because the total was 999 instead of 110 and rejected its dependent OI004 line. After correction both passed, current rejects became zero, and history remained.

**Follow-up:** Does one invalid record always fail the pipeline? No universal rule. Some defects are isolated and tracked; others require stopping publication. Business-defined thresholds, critical rules and completeness requirements decide. A zero-record load may be valid for some sources but suspicious for others.

### Q21. How do you stop one order from being counted multiple times?

Declare the sales grain: one row per order item. O001 had two payments and two shipments. A direct join could produce 2 × 2 = 4 rows with a total of 440 rather than the true 110. The lab selects one payment and one shipment context before joining. Use the correct business selection (or aggregate separately) and verify one output row per line.

```mermaid
flowchart LR
    A["One order line: 110"] --> B["2 payments × 2 shipments"]
    B --> C["4 rows: 440, wrong"]
    A --> D["Reduce each side to expected grain"]
    D --> E["1 row: 110, correct"]
```

Separate payment or shipment fact models may be needed if every transaction/event must remain available. Selecting one latest context for sales is not the same as retaining every payment attempt.

### Q22. How did you model Gold and preserve history?

A dimension describes an entity, a fact measures a business event, and grain defines one row's meaning. The star schema is the canonical model; OBT and marts reuse the facts. The full design plans 7 dimensions and 4 facts, but the lab implemented a customer dimension and sales fact plus OBT and daily mart.

We use SCD Type 2 for tracked customer attributes. The business key remains C001, but each version has a distinct surrogate key and effective interval. A sale uses the dimension version valid at its order time. O001 retained the old email, O003 the new email.

For 912.5 million potential two-year item rows, do not blindly rebuild all Gold daily. Identify affected orders, dimension versions and mart dates, then merge or recompute the affected portion. Historical corrections can require updating facts or aggregates for older dates.

### Q23. How do you handle late-arriving dimensions or dimension changes that arrive out of order?

Use a controlled unknown member (such as -1) or delay affected records according to business rules; retain the natural key so it can be resolved later. For a late historical change, recompute impacted effective intervals and fact key mappings, ensuring there are no overlapping versions and exactly one correct current version.

This is a production design extension, not a claim that the lab covers every late-SCD case.

### Q24. How do you ensure all business reports use the same measure?

Keep the authoritative revenue definition at the fact grain. Reconcile the Silver sales lines, fact, OBT and marts by row count, amount, currency and relevant reporting dates. In the lab all four contain the equivalent of four lines and 440.00 revenue.

If a stakeholder changes “revenue” to mean paid orders excluding refunds, obtain an agreed definition, date/currency treatment and test examples before changing code.

---

## F. SQL, PySpark and Python concepts

The code under each answer is for later reading. Nothing is run in this session.

### Q45. How do you get the latest record for each customer?

**Answer:** Number the rows within each `customer_id`, newest `updated_at` first, and keep row number 1. Add a second sort column so that ties always resolve the same way.

<details>
<summary><b>Reference (optional)</b></summary>

```sql
WITH ranked AS (
  SELECT customer_id, email, updated_at, cdc_run_id,
         ROW_NUMBER() OVER (
           PARTITION BY customer_id
           ORDER BY updated_at DESC, cdc_run_id DESC
         ) AS rn
  FROM cl_ex_29.ecomsphere17_s29_bronze.bronze_customer
)
SELECT customer_id, email, updated_at
FROM ranked
WHERE rn = 1
ORDER BY customer_id;
```

Expected: two customer keys, with C001's latest raw email. Bronze values still contain their original whitespace/case. This ordering works for the fixture; a real feed needs an agreed deterministic source sequence/tie-breaker for identical timestamps.

</details>

### Q46. How do you find out whether a table's grain is broken?

**Answer:** Group by the column that should be unique, here `order_item_id`, and look for a count above 1. Also check that no expected rows are missing, because uniqueness does not show completeness.

<details>
<summary><b>Reference (optional)</b></summary>

```sql
SELECT order_item_id, COUNT(*) AS copies
FROM cl_ex_29.ecomsphere17_s29_silver.silver_order_line
GROUP BY order_item_id
HAVING COUNT(*) > 1;
```

Expected: zero rows after Run 6. Separately validate that no required order lines are missing; uniqueness alone does not establish completeness.

</details>

### Q47. How do you rank orders by sales?

**Answer:** First total the lines to one row per order, then apply a ranking window on revenue. `DENSE_RANK` keeps ties with no gaps. `ROW_NUMBER` returns a single row per position.

<details>
<summary><b>Reference (optional)</b></summary>

```sql
WITH sales AS (
  SELECT order_id, SUM(net_line_amount) AS revenue
  FROM cl_ex_29.ecomsphere17_s29_gold.fact_sales_order_item
  GROUP BY order_id
), ranked AS (
  SELECT order_id, revenue,
         DENSE_RANK() OVER (ORDER BY revenue DESC) AS sales_rank
  FROM sales
)
SELECT order_id, revenue
FROM ranked
WHERE sales_rank = 1
ORDER BY order_id;
```

The recorded fixture has four 110.00 orders, so all four tie for rank 1. `DENSE_RANK` gives consecutive ranks without gaps. `ROW_NUMBER` would choose a single row if you filter to 1, and needs a deterministic tie-breaker.

</details>

### Q48. How do you find customers who ordered in every month of a year?

**Answer:** Filter to that year, group by customer, and keep those with 12 distinct months. Agree first whether cancelled orders count and which time zone applies.

<details>
<summary><b>Reference (optional)</b></summary>

```sql
SELECT customer_id
FROM cl_ex_29.ecomsphere17_s29_source.orders
WHERE order_date >= DATE '2026-01-01'
  AND order_date <  DATE '2027-01-01'
GROUP BY customer_id
HAVING COUNT(DISTINCT MONTH(order_date)) = 12;
```

On the fixture, expect zero rows. For real history, define whether cancelled orders count, and use a calendar/timezone appropriate to the business. Filtering to one year avoids counting January of another year as the same period.

</details>

### Q49. How would you get the latest version by key in PySpark?

**Answer:** Use a window partitioned by the business key and ordered newest first, add `row_number`, and filter to 1. The work runs only at an action, and the sort can cause a shuffle.

<details>
<summary><b>Reference (optional)</b></summary>

```python
from pyspark.sql import functions as F, Window

bronze = spark.table("cl_ex_29.ecomsphere17_s29_bronze.bronze_customer")
# One ordered group per business key.
w = Window.partitionBy("customer_id").orderBy(
    F.col("updated_at").desc(), F.col("cdc_run_id").desc()
)
# Retain the newest observed version without modifying Bronze.
latest = (bronze.withColumn("rn", F.row_number().over(w))
          .filter(F.col("rn") == 1)
          .drop("rn"))
latest.select("customer_id", "email", "updated_at").show(truncate=False)
```

Expected: two rows. Spark transformations are generally lazy; an action such as `show()` triggers execution. Partitioned sorting can require shuffle, so avoid claiming this is always cheap.

</details>

### Q50. How do you find order lines with no matching order?

**Answer:** Use a left anti join from the lines to the order keys. It shows only missing orders. To find lines whose order was rejected, join against the trusted orders instead.

<details>
<summary><b>Reference (optional)</b></summary>

```python
from pyspark.sql import functions as F

items = spark.table("cl_ex_29.ecomsphere17_s29_source.order_item")
orders = spark.table("cl_ex_29.ecomsphere17_s29_source.orders")
# Remove null order keys from the right-side reference.
keys = orders.select("order_id").where(F.col("order_id").isNotNull()).distinct()
# A left anti join keeps the item only when no matching key exists.
orphans = items.join(keys, "order_id", "left_anti")
orphans.select("order_item_id", "order_id").show()
```

This checks source existence, not trusted status. In the lab, O004 existed but was invalid; checking against the trusted-order set is required to detect that particular DQ dependency. After correction, no such fixture orphan is expected. Explain this difference in an interview.

</details>

### Q51. How would you count rejected records by rule?

**Answer:** Group by the failed rule and count. A small list can be counted in plain Python. Large data should be aggregated in Spark, not collected to the driver.

<details>
<summary><b>Reference (optional)</b></summary>

```python
from collections import Counter

rejects = [
    {"key": "O004", "rule": "DQ36_ORDER_TOTAL"},
    {"key": "OI004", "rule": "ORDER_ITEM_ORDER_REFERENCE"},
]
# Count each rejection reason in this small example.
counts = Counter(row["rule"] for row in rejects)
print(dict(counts))
```

Result: one DQ36 order-total failure and one order-reference failure. For distributed production data, aggregate in Spark instead of collecting the entire quarantine table into Python.

</details>

### Q52. How would you keep history when a customer's email changes?

**Answer:** Pick the latest source version, compare the tracked columns, close the current row and insert a new one with a new surrogate key. A repeat of the same data must create nothing.

<details>
<summary><b>Reference (optional)</b></summary>

1. Deduplicate source records by business key and source sequence.
2. Compare tracked attributes against the current dimension version (a null-safe comparison or controlled hash helps).
3. For a genuine change, close the old effective interval and insert a new version with a distinct surrogate key.
4. For an unchanged replay, do not create another version.
5. Maintain historical joins by effective interval; test new, changed, duplicate, deleted, late and conflicting records.
6. A naïve MERGE with one matching source row may close the current record without also inserting the new version in the intended way. Design the staged input/multiple operations carefully and make recovery safe.

In the small lab the dimension is rebuilt from trusted history. An incremental SCD2 MERGE is a proposed production design, not a claim that the lab used that approach. The exact technique depends on handling out-of-order changes and transaction requirements.

</details>

---

## Official documentation

- [D5] [Azure Databricks Auto Loader FAQ](https://learn.microsoft.com/azure/databricks/ingestion/auto-loader/faq) and [schema configuration](https://learn.microsoft.com/azure/databricks/ingestion/auto-loader/schema).
- [D6] [Apache Spark JDBC options](https://spark.apache.org/docs/latest/sql-data-sources-jdbc.html).
