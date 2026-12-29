# shed

shed reads Databricks billing and job exports and estimates how much of the
annualised bill is addressable waste. It routes each workload to DuckDB,
ClickHouse, or keep on Spark, and writes a one-page executive savings report.

It is a read-only scanner. It does not rewrite jobs and it does not write to a
Databricks workspace.

Reads system tables only; zero business data leaves your VPC.

## Install

Python 3.11, 3.12 or 3.13.

```
pip install .
```

or

```
uv pip install .
```

The `shed` command is then on `PATH`.

## What it does

1. Reads exported system tables as CSV or Parquet, using the documented
   schemas for:
   `system.billing.usage`, `system.billing.list_prices`,
   `system.lakeflow.jobs`, `system.lakeflow.job_run_timeline`,
   `system.compute.clusters`, and `system.query.history` when present.
2. Optionally reads the same tables live through the Databricks SQL Statement
   Execution API. The token comes from `DATABRICKS_TOKEN`. The host and
   warehouse come from `DATABRICKS_HOST` and `DATABRICKS_WAREHOUSE_ID`. Live
   mode issues `SELECT` statements only.
3. Prices each usage row from `list_prices`, including retractions and
   restatements.
4. Groups spend by job or recurring SQL query.
5. Routes each workload:
   - **DuckDB candidates**: single-node batch jobs under 50 GB that burn
     disproportionate DBU or cluster spin-up cost.
   - **ClickHouse candidates**: high-concurrency BI and SQL warehouse serving
     queries.
   - **Keep on Spark**: large distributed shuffles, streaming, Python UDFs,
     and other Spark-only work.
6. Writes a terminal summary, `shed-summary.json`, `shed-candidates.json`,
   and a one-page executive report as `shed-report.md` and `shed-report.html`.

`shed demo`, `shed scan` and `shed report` all write the Markdown and HTML
executive report. Pass `--html` to write that HTML file, or `--html PATH` to
choose the path. A CTO or Head of Data can read annual list-price spend,
addressable waste, the routing split, the conservative / likely / high savings
range, and the top 10 highest-waste jobs from those files.

`shed-candidates.json` is the input contract for a rewrite engine. It follows
schema `shed.candidates.v1`. Print the schema with `shed schema`. The schema
file is `schema/shed.candidates.v1.json`.

## Example

```
shed demo --html
shed report --html
```

This runs the scanner on the synthetic fixtures shipped with the package.
Those fixtures follow the documented system table schemas. They are invented.
They are not taken from a real account.

On the shipped fixtures, with the default assumptions, the summary is:

```
shed executive savings report
observation: 2026-01-01 to 2026-03-31 (90 days)
annual Databricks spend: $31,334.03
addressable waste: $9,196.78 (29.4%)
  DuckDB candidates: $7,524.42
  ClickHouse candidates: $1,672.36
  Keep on Spark: $22,137.25
annual savings: conservative $5,923.95  likely $7,146.70  high $7,880.35
privacy: Reads system tables only; zero business data leaves your VPC.
```

Scan your own exports:

```
shed scan --exports ./exports --out ./shed-out --html
shed report --exports ./exports --out ./shed-out --html
```

Live, read-only:

```
export DATABRICKS_HOST=https://<workspace>
export DATABRICKS_TOKEN=...
export DATABRICKS_WAREHOUSE_ID=...
shed scan --live --days 365 --out ./shed-out --html
shed report --live --days 365 --out ./shed-out --html
```

## How it estimates

**List price.** For each usage row, shed looks up the `list_prices` record
whose `sku_name` and `cloud` match and whose `[price_start_time, price_end_time)`
covers `usage_start_time`. It uses `pricing.effective_list.default` when that
key is present, otherwise `pricing.default`. Dollars equal `usage_quantity`
times that price. `RETRACTION` rows carry negative quantity, so a sum over
`record_type` yields the corrected quantity.

**Annual spend.** Observed dollars are multiplied by `365 / observed_days`,
where `observed_days` is the inclusive span of `usage_date` in the export.

**Input size.** The maximum `read_bytes` in query history for that job or
query, treated as the input size of one run.

**Routing rules.**

Keep on Spark when any of the following hold: streaming, Python UDF or ML,
GPU, DLT, JDBC or similar sources, unknown input size, input over 50 GB,
shuffle over 50 GB, missing SQL text, non-recurring work, or interactive
all-purpose spend without a job id.

ClickHouse when the workload is a SQL warehouse serving query (`SELECT` or a
dashboard id) and it is high-concurrency (at least 24 runs in the window, or
a dashboard id).

DuckDB when the workload is a recurring single-node batch job under 50 GB,
reads Delta or Parquet, and shows disproportionate cost: wall-clock at most
4 hours per run, or at least 0.50 DBU per GB per run.

**Savings.** For a DuckDB candidate, replacement cost is annual wall-clock
hours times a DuckDB runtime multiplier times the target instance hourly
price. For a ClickHouse candidate, replacement cost is annual query hours
times a ClickHouse runtime multiplier times the ClickHouse hourly price.
Savings are current annual list-price spend minus replacement cost, floored
at zero. Workloads kept on Spark contribute zero savings.

Default assumptions, all configurable on the command line and printed in
every report:

| Name | Default | Role |
| --- | --- | --- |
| `runtime_multiplier_low` | 2.00 | DuckDB conservative case |
| `runtime_multiplier_likely` | 1.25 | DuckDB likely case |
| `runtime_multiplier_high` | 0.80 | DuckDB high case |
| `target_hourly_usd` | 1.00 | DuckDB replacement instance price |
| `clickhouse_hourly_usd` | 0.50 | ClickHouse replacement price |
| `size_limit_gb` | 50 | DuckDB candidate cap |
| `shuffle_limit_gb` | 50 | shuffle cap before keep on Spark |

The conservative, likely and high ranges use those multipliers on the same
movable set.

## Limits

- Dollars are Databricks list prices. Negotiated discounts, credits and
  support fees are not applied.
- `system.billing.usage` does not include the cloud VM invoice. Current
  spend in the report is DBU list price only.
- Jobs that ran on all-purpose compute often have no `job_id` in usage
  metadata. That spend stays on Spark unless a job id is present.
- Query history `statement_text` is `<REDACTED>` without the right
  privileges. Redacted text cannot confirm Delta reads, so the workload
  stays on Spark.
- Input size is unknown without query history. Unknown size stays on Spark.
- The scanner does not open notebooks, rewrite jobs, or run DuckDB or
  ClickHouse against production tables. A route is a shortlist, not a proof
  of parity.
- Live mode needs a SQL warehouse that can read the system tables. shed
  does not create warehouses, tables or jobs.
- Live and export modes read system tables only. shed does not send table
  contents to an external service.

## Licence

Apache License 2.0. See `LICENSE`.
