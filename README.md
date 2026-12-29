# shed

shed reads Databricks billing and job exports and estimates how much of the
bill could move to DuckDB or Polars, and what that change would save at list
price.

It is a read-only scanner. It does not rewrite jobs and it does not write to a
Databricks workspace.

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
5. Classifies each workload as a DuckDB candidate or not, with a reason.
6. Writes a terminal summary and a finance report: `shed-summary.json`,
   `shed-candidates.json`, `shed-report.md` and `shed-report.html`.

`shed demo` and `shed scan` both write the Markdown and HTML finance report.
A controller can read annual list-price spend, addressable spend, the savings
range, and the top 10 jobs from those files.

`shed-candidates.json` is the input contract for a rewrite engine. It follows
schema `shed.candidates.v1`. Print the schema with `shed schema`. The schema
file is `schema/shed.candidates.v1.json`.

## Example

```
shed demo
```

This runs the scanner on the synthetic fixtures shipped with the package.
Those fixtures follow the documented system table schemas. They are invented.
They are not taken from a real account.

On the shipped fixtures, with the default assumptions, the summary is:

```
shed scan
observation: 2026-01-01 to 2026-03-31 (90 days)
annual list-price spend: $31,334.03
addressable annual spend: $9,196.78 (29.4%)
estimated annual savings: low $6,033.45  likely $7,219.70  high $7,931.45

assumptions:
  size limit: 100 GB per run (low range uses 50 GB)
  DuckDB runtime multiplier low/likely/high: 2.00 / 1.25 / 0.80
  target instance: 16 vCPU, 64 GiB RAM, on-demand equivalent at $1.00 per hour

top 10 candidates by likely savings:
  1. q-finance-close  job_id=-  sql_serverless  input=2.00 GB  annual=$3,066.00  save=$2,913.92
  2. hourly_customer_features  job_id=1002  jobs_serverless  input=4.00 GB  annual=$2,299.50  save=$1,843.25
  3. nightly_orders_mart  job_id=1001  jobs  input=12.00 GB  annual=$2,626.78  save=$1,714.28
  4. inventory_snapshot  job_id=1011  jobs  input=18.00 GB  annual=$1,204.50  save=$748.25
```

Scan your own exports:

```
shed scan --exports ./exports --out ./shed-out
```

Live, read-only:

```
export DATABRICKS_HOST=https://<workspace>
export DATABRICKS_TOKEN=...
export DATABRICKS_WAREHOUSE_ID=...
shed scan --live --days 365 --out ./shed-out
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

**Candidate rules.** A workload is a candidate only when all of the following
hold:

- it is a job or a recurring query (at least two runs in the window)
- compute is jobs, serverless jobs, SQL, or a job that happens to use
  all-purpose compute
- input size is known and at most 100 GB per run
- no continuous trigger and no streaming APIs in the SQL
- no UDF or ML markers in the SQL, notebook path or job name
- SQL shows Delta or Parquet reads, or Unity Catalog table reads, and does
  not show JDBC, Kafka or similar sources
- the workload is not a Lakeflow pipeline, model serving endpoint, or GPU job
- query history (or equivalent SQL text) is present

Anything else is excluded, and the report states why.

**Savings.** For a candidate, replacement cost is annual wall-clock hours
times a DuckDB runtime multiplier times the target instance hourly price.
Savings are current annual list-price spend minus replacement cost, floored
at zero.

Default assumptions, all configurable on the command line and printed in
every report:

| Name | Default | Role |
| --- | --- | --- |
| `runtime_multiplier_low` | 2.00 | used for the low savings figure |
| `runtime_multiplier_likely` | 1.25 | used for the likely savings figure |
| `runtime_multiplier_high` | 0.80 | used for the high savings figure |
| `target_hourly_usd` | 1.00 | replacement instance price |
| `size_limit_gb` | 100 | candidate cap |
| `size_limit_low_gb` | 50 | cap for the low savings figure |

The low range includes only candidates at or under 50 GB per run and uses
the 2.00 multiplier. The likely and high ranges use every candidate under
100 GB.

## Limits

- Dollars are Databricks list prices. Negotiated discounts, credits and
  support fees are not applied.
- `system.billing.usage` does not include the cloud VM invoice. Current
  spend in the report is DBU list price only.
- Jobs that ran on all-purpose compute often have no `job_id` in usage
  metadata. That spend is left in an excluded bucket unless a job id is
  present.
- Query history `statement_text` is `<REDACTED>` without the right
  privileges. Redacted text cannot confirm Delta reads, so the workload is
  excluded.
- Input size is unknown without query history. Unknown size is an exclusion.
- The scanner does not open notebooks, measure shuffle, or run DuckDB
  against production tables. A candidate is a shortlist, not a proof of
  parity.
- Live mode needs a SQL warehouse that can read the system tables. shed
  does not create warehouses, tables or jobs.

## Licence

Apache License 2.0. See `LICENSE`.
