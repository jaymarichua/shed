from decimal import Decimal

from tare.assumptions import Assumptions
from tare.classify import classify_workload
from tare.models import Workload


def _job(**overrides: object) -> Workload:
    base = dict(
        workload_id="job:1:1001",
        kind="job",
        name="nightly_orders_mart",
        workspace_id="1",
        job_id="1001",
        warehouse_id=None,
        cluster_id="c1",
        compute_type="jobs",
        sku_names=["PREMIUM_JOBS_COMPUTE"],
        dbus=Decimal("48"),
        list_price_usd=Decimal("7.20"),
        run_count=90,
        wall_clock_hours=Decimal("180"),
        input_bytes_per_run=12_000_000_000,
        tables_read=["sales.orders", "sales.customers"],
        sql_or_notebook_path="/Repos/analytics/nightly_orders_mart",
        statement_text=(
            "INSERT INTO mart.orders_daily "
            "SELECT o.order_id FROM sales.orders o JOIN sales.customers c "
            "ON o.customer_id = c.customer_id"
        ),
        trigger_types=["PERIODIC"],
        worker_count=2,
        node_types=["m6i.xlarge"],
        billing_origin_products=["JOBS"],
        usage_types=["COMPUTE_TIME"],
        first_seen=None,
        last_seen=None,
        statement_type="INSERT",
    )
    base.update(overrides)
    return Workload(**base)  # type: ignore[arg-type]


def _bi(**overrides: object) -> Workload:
    base = dict(
        workload_id="query:1:wh:q-bi-revenue",
        kind="query",
        name="q-bi-revenue",
        workspace_id="1",
        job_id=None,
        warehouse_id="wh-sql-1",
        cluster_id=None,
        compute_type="sql_serverless",
        sku_names=["PREMIUM_SERVERLESS_SQL_COMPUTE"],
        dbus=Decimal("400"),
        list_price_usd=Decimal("280.00"),
        run_count=1080,
        wall_clock_hours=Decimal("36"),
        input_bytes_per_run=800_000_000,
        tables_read=["gold.sales"],
        sql_or_notebook_path="SELECT region, SUM(revenue) AS revenue FROM gold.sales GROUP BY region",
        statement_text="SELECT region, SUM(revenue) AS revenue FROM gold.sales GROUP BY region",
        trigger_types=[],
        worker_count=None,
        node_types=[],
        billing_origin_products=["SQL"],
        usage_types=["COMPUTE_TIME"],
        first_seen=None,
        last_seen=None,
        dashboard_id="dash-exec-revenue",
        statement_type="SELECT",
    )
    base.update(overrides)
    return Workload(**base)  # type: ignore[arg-type]


def test_small_batch_sql_is_duckdb_candidate() -> None:
    result = classify_workload(_job(), Assumptions())
    assert result.candidate is True
    assert result.route == "duckdb"
    assert result.confidence == "high"
    assert "no streaming" in result.reasons
    assert "no UDF or ML dependency" in result.reasons
    assert "Delta/Parquet reads" in result.reasons
    assert "single-node friendly" in result.reasons
    assert any(r.startswith("data under 50 GB") for r in result.reasons)


def test_over_50gb_kept_on_spark() -> None:
    result = classify_workload(_job(input_bytes_per_run=420_000_000_000), Assumptions())
    assert result.candidate is False
    assert result.route == "spark"
    assert any("exceeds the 50 GB" in e for e in result.exclusions)


def test_streaming_kept_on_spark() -> None:
    result = classify_workload(
        _job(
            name="events_bronze_stream",
            trigger_types=["CONTINUOUS"],
            statement_text="SELECT * FROM STREAM read_files('s3://lake/events')",
        ),
        Assumptions(),
    )
    assert result.candidate is False
    assert result.route == "spark"
    assert any("streaming" in e for e in result.exclusions)


def test_ml_kept_on_spark() -> None:
    result = classify_workload(
        _job(statement_text="import mlflow; train(spark.table('features.customer_daily'))"),
        Assumptions(),
    )
    assert result.candidate is False
    assert result.route == "spark"
    assert any("UDF or ML" in e for e in result.exclusions)


def test_udf_kept_on_spark() -> None:
    result = classify_workload(
        _job(statement_text="SELECT python_udf(payload) FROM bronze.vendor_events"),
        Assumptions(),
    )
    assert result.candidate is False
    assert result.route == "spark"
    assert any("UDF or ML" in e for e in result.exclusions)


def test_unknown_size_kept_on_spark() -> None:
    result = classify_workload(_job(input_bytes_per_run=None), Assumptions())
    assert result.candidate is False
    assert result.route == "spark"
    assert any("input size per run is unknown" in e for e in result.exclusions)


def test_jdbc_kept_on_spark() -> None:
    result = classify_workload(
        _job(statement_text="SELECT * FROM sales.campaigns -- source jdbc"),
        Assumptions(),
    )
    assert result.candidate is False
    assert result.route == "spark"
    assert any("non-Delta" in e for e in result.exclusions)


def test_gpu_kept_on_spark() -> None:
    result = classify_workload(_job(node_types=["g5.xlarge"]), Assumptions())
    assert result.candidate is False
    assert result.route == "spark"
    assert any("GPU" in e for e in result.exclusions)


def test_dlt_kept_on_spark() -> None:
    result = classify_workload(
        _job(compute_type="dlt", billing_origin_products=["DLT"]),
        Assumptions(),
    )
    assert result.candidate is False
    assert result.route == "spark"
    assert any("DLT" in e or "pipeline" in e or "Spark" in e for e in result.exclusions)


def test_large_shuffle_kept_on_spark() -> None:
    result = classify_workload(
        _job(shuffle_bytes_per_run=80_000_000_000),
        Assumptions(),
    )
    assert result.route == "spark"
    assert any("shuffle" in e for e in result.exclusions)


def test_bi_dashboard_routes_to_clickhouse() -> None:
    result = classify_workload(_bi(), Assumptions())
    assert result.route == "clickhouse"
    assert result.candidate is False
    assert any("SQL warehouse serving query" in r for r in result.reasons)
    assert any("high-concurrency BI" in r or "BI dashboard" in r for r in result.reasons)


def test_low_concurrency_select_without_dashboard_stays_on_spark() -> None:
    result = classify_workload(
        _bi(dashboard_id=None, run_count=4),
        Assumptions(),
    )
    assert result.route == "spark"
    assert any("high-concurrency" in e for e in result.exclusions)
