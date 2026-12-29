from decimal import Decimal

from shed.assumptions import Assumptions
from shed.classify import classify_workload
from shed.models import Workload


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
    )
    base.update(overrides)
    return Workload(**base)  # type: ignore[arg-type]


def test_small_batch_sql_is_candidate() -> None:
    result = classify_workload(_job(), Assumptions())
    assert result.candidate is True
    assert result.confidence == "high"
    assert "no streaming" in result.reasons
    assert "no UDF or ML dependency" in result.reasons
    assert "Delta/Parquet reads" in result.reasons
    assert "single-node friendly" in result.reasons
    assert any(r.startswith("data under about 100 GB") for r in result.reasons)


def test_over_100gb_excluded() -> None:
    result = classify_workload(_job(input_bytes_per_run=420_000_000_000), Assumptions())
    assert result.candidate is False
    assert any("exceeds the 100 GB limit" in e for e in result.exclusions)


def test_streaming_excluded() -> None:
    result = classify_workload(
        _job(
            name="events_bronze_stream",
            trigger_types=["CONTINUOUS"],
            statement_text="SELECT * FROM STREAM read_files('s3://lake/events')",
        ),
        Assumptions(),
    )
    assert result.candidate is False
    assert any("streaming" in e for e in result.exclusions)


def test_ml_excluded() -> None:
    result = classify_workload(
        _job(statement_text="import mlflow; train(spark.table('features.customer_daily'))"),
        Assumptions(),
    )
    assert result.candidate is False
    assert any("UDF or ML" in e for e in result.exclusions)


def test_udf_excluded() -> None:
    result = classify_workload(
        _job(statement_text="SELECT python_udf(payload) FROM bronze.vendor_events"),
        Assumptions(),
    )
    assert result.candidate is False
    assert any("UDF or ML" in e for e in result.exclusions)


def test_unknown_size_excluded() -> None:
    result = classify_workload(_job(input_bytes_per_run=None), Assumptions())
    assert result.candidate is False
    assert any("input size per run is unknown" in e for e in result.exclusions)


def test_jdbc_excluded() -> None:
    result = classify_workload(
        _job(statement_text="SELECT * FROM sales.campaigns -- source jdbc"),
        Assumptions(),
    )
    assert result.candidate is False
    assert any("non-Delta" in e for e in result.exclusions)


def test_gpu_excluded() -> None:
    result = classify_workload(_job(node_types=["g5.xlarge"]), Assumptions())
    assert result.candidate is False
    assert any("GPU" in e for e in result.exclusions)


def test_dlt_excluded() -> None:
    result = classify_workload(
        _job(compute_type="dlt", billing_origin_products=["DLT"]),
        Assumptions(),
    )
    assert result.candidate is False
    assert any("DLT" in e or "pipeline" in e or "outside DuckDB" in e for e in result.exclusions)
