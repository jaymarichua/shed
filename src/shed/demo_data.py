"""Synthetic Databricks system-table exports. No real account data."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb

WORKSPACE = "1111111111111111"
ACCOUNT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
CLOUD = "AWS"
START = date(2026, 1, 1)
DAYS = 90  # 2026-01-01 through 2026-03-31 inclusive

PRICES = [
    ("PREMIUM_JOBS_COMPUTE", "0.15"),
    ("PREMIUM_JOBS_SERVERLESS_COMPUTE", "0.35"),
    ("PREMIUM_ALL_PURPOSE_COMPUTE", "0.55"),
    ("PREMIUM_SQL_PRO_COMPUTE", "0.55"),
    ("PREMIUM_SERVERLESS_SQL_COMPUTE", "0.70"),
    ("PREMIUM_DLT_CORE_COMPUTE", "0.20"),
    ("PREMIUM_JOBS_COMPUTE_PHOTON", "0.15"),
]


def _ts(d: date, hour: int, minute: int = 0) -> str:
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=UTC).isoformat()


def _days() -> list[date]:
    return [START + timedelta(days=i) for i in range(DAYS)]


def generate_demo_exports(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    usage: list[dict[str, Any]] = []
    jobs: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    clusters: list[dict[str, Any]] = []
    history: list[dict[str, Any]] = []
    prices: list[dict[str, Any]] = []

    for sku, price in PRICES:
        prices.append(
            {
                "price_start_time": "2024-01-01T00:00:00+00:00",
                "price_end_time": None,
                "account_id": ACCOUNT,
                "sku_name": sku,
                "cloud": CLOUD,
                "currency_code": "USD",
                "usage_unit": "DBU",
                "pricing": {"default": price, "effective_list": {"default": price}},
            }
        )

    job_defs = [
        {
            "job_id": "1001",
            "name": "nightly_orders_mart",
            "cluster_id": "cls-jobs-1",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "48.0",
            "hours": 2,
            "trigger": "PERIODIC",
            "sql": (
                "INSERT INTO mart.orders_daily "
                "SELECT o.order_id, o.amount FROM sales.orders o "
                "JOIN sales.customers c ON o.customer_id = c.customer_id"
            ),
            "read_bytes": 12_000_000_000,
            "notebook": "/Repos/analytics/nightly_orders_mart",
            "workers": 2,
            "node": "m6i.xlarge",
        },
        {
            "job_id": "1002",
            "name": "hourly_customer_features",
            "cluster_id": "cls-srv-1",
            "sku": "PREMIUM_JOBS_SERVERLESS_COMPUTE",
            "origin": "JOBS",
            "serverless": True,
            "dbus": "18.0",
            "hours": 1,
            "trigger": "PERIODIC",
            "sql": "CREATE TABLE features.customer_daily AS SELECT * FROM delta.`s3://lake/customers`",
            "read_bytes": 4_000_000_000,
            "notebook": "/Repos/analytics/hourly_customer_features",
            "workers": 0,
            "node": None,
        },
        {
            "job_id": "1004",
            "name": "clickstream_sessionise",
            "cluster_id": "cls-jobs-big",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "220.0",
            "hours": 4,
            "trigger": "PERIODIC",
            "sql": "INSERT INTO mart.sessions SELECT * FROM bronze.clickstream",
            "read_bytes": 420_000_000_000,
            "notebook": "/Repos/analytics/clickstream_sessionise",
            "workers": 16,
            "node": "i3.2xlarge",
        },
        {
            "job_id": "1005",
            "name": "events_bronze_stream",
            "cluster_id": "cls-stream",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "36.0",
            "hours": 24,
            "trigger": "CONTINUOUS",
            "sql": "SELECT * FROM STREAM read_files('s3://lake/events', format => 'json')",
            "read_bytes": 8_000_000_000,
            "notebook": "/Repos/ingest/events_bronze_stream",
            "workers": 4,
            "node": "m6i.xlarge",
        },
        {
            "job_id": "1006",
            "name": "churn_model_train",
            "cluster_id": "cls-ml",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "30.0",
            "hours": 3,
            "trigger": "PERIODIC",
            "sql": "import mlflow; mlflow.sklearn.autolog(); train(spark.table('features.customer_daily'))",
            "read_bytes": 6_000_000_000,
            "notebook": "/Repos/ml/churn_model_train",
            "workers": 4,
            "node": "m6i.2xlarge",
        },
        {
            "job_id": "1007",
            "name": "vendor_enrich_udf",
            "cluster_id": "cls-udf",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "14.0",
            "hours": 1,
            "trigger": "PERIODIC",
            "sql": "SELECT python_udf(payload) FROM bronze.vendor_events",
            "read_bytes": 3_000_000_000,
            "notebook": "/Repos/analytics/vendor_enrich_udf",
            "workers": 2,
            "node": "m6i.xlarge",
        },
        {
            "job_id": "1008",
            "name": "embedding_gpu_batch",
            "cluster_id": "cls-gpu",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "40.0",
            "hours": 2,
            "trigger": "PERIODIC",
            "sql": "SELECT embed(text) FROM gold.documents",
            "read_bytes": 5_000_000_000,
            "notebook": "/Repos/ml/embedding_gpu_batch",
            "workers": 1,
            "node": "g5.xlarge",
        },
        {
            "job_id": "1011",
            "name": "inventory_snapshot",
            "cluster_id": "cls-jobs-2",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "22.0",
            "hours": 1,
            "trigger": "PERIODIC",
            "sql": "INSERT INTO mart.inventory SELECT * FROM parquet.`s3://lake/inventory`",
            "read_bytes": 18_000_000_000,
            "notebook": "/Repos/analytics/inventory_snapshot",
            "workers": 2,
            "node": "m6i.xlarge",
        },
        {
            "job_id": "1012",
            "name": "marketing_jdbc_pull",
            "cluster_id": "cls-jdbc",
            "sku": "PREMIUM_JOBS_COMPUTE",
            "origin": "JOBS",
            "serverless": False,
            "dbus": "10.0",
            "hours": 1,
            "trigger": "PERIODIC",
            "sql": "SELECT * FROM sales.campaigns -- source jdbc",
            "read_bytes": 1_000_000_000,
            "notebook": "/Repos/ingest/marketing_jdbc_pull",
            "workers": 1,
            "node": "m6i.large",
        },
    ]

    cluster_seen: set[str] = set()
    for spec in job_defs:
        jobs.append(
            {
                "account_id": ACCOUNT,
                "workspace_id": WORKSPACE,
                "job_id": spec["job_id"],
                "name": spec["name"],
                "description": "synthetic fixture job",
                "creator_id": "fixture-user",
                "tags": {"env": "demo"},
                "change_time": "2025-12-01T00:00:00+00:00",
                "delete_time": None,
                "run_as": "fixture-user",
                "trigger_type": spec["trigger"],
            }
        )
        cid = str(spec["cluster_id"])
        if cid not in cluster_seen:
            cluster_seen.add(cid)
            clusters.append(
                {
                    "account_id": ACCOUNT,
                    "workspace_id": WORKSPACE,
                    "cluster_id": cid,
                    "cluster_name": str(spec["name"]) + "-cluster",
                    "owned_by": "fixture-user",
                    "create_time": "2025-12-01T00:00:00+00:00",
                    "delete_time": None,
                    "driver_node_type": spec["node"] or "serverless",
                    "worker_node_type": spec["node"] or "serverless",
                    "worker_count": spec["workers"],
                    "min_autoscale_workers": None,
                    "max_autoscale_workers": None,
                    "cluster_source": "JOB",
                    "dbr_version": "15.4.x-scala2.12",
                    "change_time": "2025-12-01T00:00:00+00:00",
                    "change_date": "2025-12-01",
                }
            )

    # All-purpose interactive cluster spend, no job_id.
    clusters.append(
        {
            "account_id": ACCOUNT,
            "workspace_id": WORKSPACE,
            "cluster_id": "cls-adhoc",
            "cluster_name": "analyst-adhoc",
            "owned_by": "analyst",
            "create_time": "2025-12-01T00:00:00+00:00",
            "delete_time": None,
            "driver_node_type": "m6i.xlarge",
            "worker_node_type": "m6i.xlarge",
            "worker_count": 2,
            "min_autoscale_workers": None,
            "max_autoscale_workers": None,
            "cluster_source": "UI",
            "dbr_version": "15.4.x-scala2.12",
            "change_time": "2025-12-01T00:00:00+00:00",
            "change_date": "2025-12-01",
        }
    )

    warehouse_id = "wh-sql-1"
    dlt_cluster = "cls-dlt-1"

    rec = 0
    for d in _days():
        for spec in job_defs:
            rec += 1
            run_id = f"run-{spec['job_id']}-{d.isoformat()}"
            start_h = 2
            hours = int(str(spec["hours"]))
            end_h = 2 + hours
            if end_h > 23:
                end_h = 23
            usage.append(
                {
                    "record_id": f"u-{rec}",
                    "account_id": ACCOUNT,
                    "workspace_id": WORKSPACE,
                    "sku_name": spec["sku"],
                    "cloud": CLOUD,
                    "usage_start_time": _ts(d, start_h),
                    "usage_end_time": _ts(d, end_h),
                    "usage_date": d.isoformat(),
                    "custom_tags": {"job": spec["name"]},
                    "usage_unit": "DBU",
                    "usage_quantity": spec["dbus"],
                    "usage_metadata": {
                        "cluster_id": spec["cluster_id"],
                        "job_id": spec["job_id"],
                        "job_run_id": run_id,
                        "job_name": spec["name"],
                        "notebook_path": spec["notebook"],
                        "node_type": spec["node"],
                    },
                    "identity_metadata": {"run_as": "fixture-user"},
                    "record_type": "ORIGINAL",
                    "ingestion_date": d.isoformat(),
                    "billing_origin_product": spec["origin"],
                    "product_features": {
                        "is_serverless": spec["serverless"],
                        "is_photon": False,
                        "jobs_tier": "CLASSIC",
                    },
                    "usage_type": "COMPUTE_TIME",
                }
            )
            runs.append(
                {
                    "account_id": ACCOUNT,
                    "workspace_id": WORKSPACE,
                    "job_id": spec["job_id"],
                    "run_id": run_id,
                    "period_start_time": _ts(d, start_h),
                    "period_end_time": _ts(d, end_h),
                    "trigger_type": spec["trigger"],
                    "run_type": "JOB_RUN",
                    "run_name": spec["name"],
                    "compute_ids": [spec["cluster_id"]],
                    "result_state": "SUCCEEDED",
                    "termination_code": "SUCCESS",
                }
            )
            history.append(
                {
                    "account_id": ACCOUNT,
                    "workspace_id": WORKSPACE,
                    "statement_id": f"stmt-{spec['job_id']}-{d.isoformat()}",
                    "execution_status": "FINISHED",
                    "compute": {
                        "type": "SERVERLESS_COMPUTE" if spec["serverless"] else "CLASSIC_COMPUTE",
                        "cluster_id": None,
                        "warehouse_id": None,
                    },
                    "statement_text": spec["sql"],
                    "statement_type": "INSERT",
                    "total_duration_ms": hours * 3600 * 1000,
                    "execution_duration_ms": hours * 3600 * 1000,
                    "start_time": _ts(d, start_h),
                    "end_time": _ts(d, end_h),
                    "read_bytes": spec["read_bytes"],
                    "read_rows": 1000,
                    "query_source": {
                        "job_info": {"job_id": spec["job_id"], "job_run_id": run_id}
                    },
                }
            )

        # Recurring serverless SQL warehouse refresh.
        rec += 1
        usage.append(
            {
                "record_id": f"u-{rec}",
                "account_id": ACCOUNT,
                "workspace_id": WORKSPACE,
                "sku_name": "PREMIUM_SERVERLESS_SQL_COMPUTE",
                "cloud": CLOUD,
                "usage_start_time": _ts(d, 6),
                "usage_end_time": _ts(d, 7),
                "usage_date": d.isoformat(),
                "custom_tags": {},
                "usage_unit": "DBU",
                "usage_quantity": "12.0",
                "usage_metadata": {"warehouse_id": warehouse_id, "node_type": None},
                "identity_metadata": {"run_as": "sql-scheduler"},
                "record_type": "ORIGINAL",
                "ingestion_date": d.isoformat(),
                "billing_origin_product": "SQL",
                "product_features": {
                    "is_serverless": True,
                    "sql_tier": "PRO",
                    "is_photon": True,
                },
                "usage_type": "COMPUTE_TIME",
            }
        )
        history.append(
            {
                "account_id": ACCOUNT,
                "workspace_id": WORKSPACE,
                "statement_id": f"stmt-sql-{d.isoformat()}",
                "execution_status": "FINISHED",
                "compute": {
                    "type": "WAREHOUSE",
                    "cluster_id": None,
                    "warehouse_id": warehouse_id,
                },
                "statement_text": (
                    "CREATE OR REPLACE TABLE mart.finance_close AS "
                    "SELECT * FROM gold.ledger WHERE close_date = current_date()"
                ),
                "statement_type": "REPLACE",
                "total_duration_ms": 20 * 60 * 1000,
                "execution_duration_ms": 18 * 60 * 1000,
                "start_time": _ts(d, 6, 5),
                "end_time": _ts(d, 6, 25),
                "read_bytes": 2_000_000_000,
                "read_rows": 50000,
                "query_source": {"sql_query_id": "q-finance-close", "dashboard_id": None},
            }
        )

        # All-purpose interactive.
        rec += 1
        usage.append(
            {
                "record_id": f"u-{rec}",
                "account_id": ACCOUNT,
                "workspace_id": WORKSPACE,
                "sku_name": "PREMIUM_ALL_PURPOSE_COMPUTE",
                "cloud": CLOUD,
                "usage_start_time": _ts(d, 9),
                "usage_end_time": _ts(d, 12),
                "usage_date": d.isoformat(),
                "custom_tags": {},
                "usage_unit": "DBU",
                "usage_quantity": "9.0",
                "usage_metadata": {
                    "cluster_id": "cls-adhoc",
                    "node_type": "m6i.xlarge",
                },
                "identity_metadata": {"run_as": "analyst"},
                "record_type": "ORIGINAL",
                "ingestion_date": d.isoformat(),
                "billing_origin_product": "ALL_PURPOSE",
                "product_features": {"is_serverless": False, "is_photon": False},
                "usage_type": "COMPUTE_TIME",
            }
        )

        # DLT pipeline.
        rec += 1
        usage.append(
            {
                "record_id": f"u-{rec}",
                "account_id": ACCOUNT,
                "workspace_id": WORKSPACE,
                "sku_name": "PREMIUM_DLT_CORE_COMPUTE",
                "cloud": CLOUD,
                "usage_start_time": _ts(d, 1),
                "usage_end_time": _ts(d, 2),
                "usage_date": d.isoformat(),
                "custom_tags": {},
                "usage_unit": "DBU",
                "usage_quantity": "16.0",
                "usage_metadata": {
                    "cluster_id": dlt_cluster,
                    "dlt_pipeline_id": "pipe-bronze",
                    "node_type": "m6i.xlarge",
                },
                "identity_metadata": {"run_as": "pipeline-sp"},
                "record_type": "ORIGINAL",
                "ingestion_date": d.isoformat(),
                "billing_origin_product": "DLT",
                "product_features": {"dlt_tier": "CORE", "is_serverless": False},
                "usage_type": "COMPUTE_TIME",
            }
        )

    # One correction on the first day of job 1001: retract 48 and restate 46.
    first = START.isoformat()
    usage.append(
        {
            "record_id": "u-retract-1001",
            "account_id": ACCOUNT,
            "workspace_id": WORKSPACE,
            "sku_name": "PREMIUM_JOBS_COMPUTE",
            "cloud": CLOUD,
            "usage_start_time": _ts(START, 2),
            "usage_end_time": _ts(START, 4),
            "usage_date": first,
            "custom_tags": {"job": "nightly_orders_mart"},
            "usage_unit": "DBU",
            "usage_quantity": "-48.0",
            "usage_metadata": {
                "cluster_id": "cls-jobs-1",
                "job_id": "1001",
                "job_run_id": f"run-1001-{first}",
                "job_name": "nightly_orders_mart",
                "notebook_path": "/Repos/analytics/nightly_orders_mart",
                "node_type": "m6i.xlarge",
            },
            "identity_metadata": {"run_as": "fixture-user"},
            "record_type": "RETRACTION",
            "ingestion_date": first,
            "billing_origin_product": "JOBS",
            "product_features": {"is_serverless": False, "jobs_tier": "CLASSIC"},
            "usage_type": "COMPUTE_TIME",
        }
    )
    usage.append(
        {
            "record_id": "u-restate-1001",
            "account_id": ACCOUNT,
            "workspace_id": WORKSPACE,
            "sku_name": "PREMIUM_JOBS_COMPUTE",
            "cloud": CLOUD,
            "usage_start_time": _ts(START, 2),
            "usage_end_time": _ts(START, 4),
            "usage_date": first,
            "custom_tags": {"job": "nightly_orders_mart"},
            "usage_unit": "DBU",
            "usage_quantity": "46.0",
            "usage_metadata": {
                "cluster_id": "cls-jobs-1",
                "job_id": "1001",
                "job_run_id": f"run-1001-{first}",
                "job_name": "nightly_orders_mart",
                "notebook_path": "/Repos/analytics/nightly_orders_mart",
                "node_type": "m6i.xlarge",
            },
            "identity_metadata": {"run_as": "fixture-user"},
            "record_type": "RESTATEMENT",
            "ingestion_date": first,
            "billing_origin_product": "JOBS",
            "product_features": {"is_serverless": False, "jobs_tier": "CLASSIC"},
            "usage_type": "COMPUTE_TIME",
        }
    )

    _write_parquet(directory / "usage.parquet", usage)
    _write_parquet(directory / "list_prices.parquet", prices)
    _write_parquet(directory / "jobs.parquet", jobs)
    _write_parquet(directory / "job_run_timeline.parquet", runs)
    _write_parquet(directory / "clusters.parquet", clusters)
    _write_parquet(directory / "query_history.parquet", history)

    # Small CSV copies of prices and a usage sample so CSV ingest is covered.
    _write_csv(directory / "list_prices.csv", prices)
    return directory


def _json_ready(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        converted = {}
        for k, v in row.items():
            if isinstance(v, (dict, list)):
                converted[k] = json.dumps(v)
            else:
                converted[k] = v
        out.append(converted)
    return out


def _write_parquet(path: Path, rows: list[dict[str, Any]]) -> None:
    payload = path.with_suffix(".json")
    payload.write_text(json.dumps(_json_ready(rows)), encoding="utf-8")
    con = duckdb.connect(database=":memory:")
    try:
        src = str(payload).replace("'", "''")
        dst = str(path).replace("'", "''")
        con.execute(
            f"COPY (SELECT * FROM read_json_auto('{src}', maximum_object_size=100000000)) "
            f"TO '{dst}' (FORMAT PARQUET)"
        )
    finally:
        con.close()
        payload.unlink(missing_ok=True)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    payload = path.with_suffix(".json")
    payload.write_text(json.dumps(_json_ready(rows)), encoding="utf-8")
    con = duckdb.connect(database=":memory:")
    try:
        src = str(payload).replace("'", "''")
        dst = str(path).replace("'", "''")
        con.execute(
            f"COPY (SELECT * FROM read_json_auto('{src}')) TO '{dst}' (HEADER, DELIMITER ',')"
        )
    finally:
        con.close()
        payload.unlink(missing_ok=True)


def packaged_demo_dir() -> Path:
    return Path(__file__).resolve().parent / "data" / "demo"
