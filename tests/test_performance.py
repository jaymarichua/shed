import time
from datetime import date, timedelta
from pathlib import Path

import duckdb

from shed.demo_data import ACCOUNT, CLOUD, WORKSPACE, generate_demo_exports
from shed.scan import scan_exports


def test_year_of_usage_rows_scans_quickly(tmp_path: Path) -> None:
    fixtures = tmp_path / "year"
    generate_demo_exports(fixtures)
    # Replace usage with a year of hourly rows: 365 * 24 * 8 = 70080 rows.
    start = date(2025, 1, 1)
    con = duckdb.connect(database=":memory:")
    out = str((fixtures / "usage.parquet").resolve()).replace("'", "''")
    con.execute(
        f"""
        COPY (
          SELECT
            'y-' || CAST(i AS VARCHAR) AS record_id,
            '{ACCOUNT}' AS account_id,
            '{WORKSPACE}' AS workspace_id,
            'PREMIUM_JOBS_COMPUTE' AS sku_name,
            '{CLOUD}' AS cloud,
            CAST(TIMESTAMP '{start.isoformat()} 00:00:00' + (i * INTERVAL 1 HOUR) AS VARCHAR) AS usage_start_time,
            CAST(TIMESTAMP '{start.isoformat()} 01:00:00' + (i * INTERVAL 1 HOUR) AS VARCHAR) AS usage_end_time,
            CAST(DATE '{start.isoformat()}' + CAST(i / 24 AS INTEGER) AS VARCHAR) AS usage_date,
            '{{}}' AS custom_tags,
            'DBU' AS usage_unit,
            1.0 AS usage_quantity,
            '{{"job_id":"1001","cluster_id":"cls-jobs-1","job_name":"nightly_orders_mart","notebook_path":"/Repos/analytics/nightly_orders_mart","node_type":"m6i.xlarge"}}' AS usage_metadata,
            '{{}}' AS identity_metadata,
            'ORIGINAL' AS record_type,
            CAST(DATE '{start.isoformat()}' + CAST(i / 24 AS INTEGER) AS VARCHAR) AS ingestion_date,
            'JOBS' AS billing_origin_product,
            '{{"is_serverless": false}}' AS product_features,
            'COMPUTE_TIME' AS usage_type
          FROM range(0, 365 * 24 * 8) t(i)
        ) TO '{out}' (FORMAT PARQUET)
        """
    )
    con.close()
    t0 = time.perf_counter()
    result = scan_exports(fixtures)
    elapsed = time.perf_counter() - t0
    assert result.observed_days >= 365
    assert elapsed < 15.0
    _ = timedelta
