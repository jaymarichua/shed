"""Route each workload to DuckDB, ClickHouse, or keep on Spark."""

from __future__ import annotations

from decimal import Decimal

from shed.assumptions import Assumptions
from shed.models import Classification, Route, Workload
from shed.sqltext import (
    has_lakehouse_read,
    has_non_lakehouse_source,
    has_udf_or_ml,
    is_serving_query,
    is_streaming,
    looks_like_gpu,
)

SQL_COMPUTE = {"sql_classic", "sql_pro", "sql_serverless"}
BATCH_COMPUTE = {
    "jobs",
    "jobs_serverless",
    "sql_classic",
    "sql_pro",
    "sql_serverless",
    "all_purpose",
}


def _spark(exclusions: list[str]) -> Classification:
    return Classification(
        candidate=False,
        confidence="none",
        reasons=[],
        exclusions=exclusions,
        route="spark",
    )


def _hours_per_run(workload: Workload) -> Decimal:
    runs = max(workload.run_count, 1)
    return workload.wall_clock_hours / Decimal(runs)


def _dbu_per_gb_per_run(workload: Workload) -> Decimal | None:
    if workload.input_bytes_per_run is None or workload.input_bytes_per_run <= 0:
        return None
    runs = max(workload.run_count, 1)
    gb = Decimal(workload.input_bytes_per_run) / Decimal(1_000_000_000)
    if gb <= 0:
        return None
    return (workload.dbus / Decimal(runs)) / gb


def _is_sql_warehouse(workload: Workload) -> bool:
    return workload.compute_type in SQL_COMPUTE or workload.warehouse_id is not None


def _high_concurrency(workload: Workload, assumptions: Assumptions) -> bool:
    if workload.dashboard_id:
        return True
    return workload.run_count >= assumptions.clickhouse_min_runs


def classify_workload(workload: Workload, assumptions: Assumptions) -> Classification:
    spark_reasons: list[str] = []

    if workload.kind == "other":
        spark_reasons.append(
            "not a job or recurring query; spend is not attributed to a movable workload"
        )

    if workload.compute_type not in BATCH_COMPUTE:
        spark_reasons.append(f"compute type {workload.compute_type} stays on Spark")

    if any(t.upper() not in {"COMPUTE_TIME", "DBU", ""} for t in workload.usage_types):
        non_compute = sorted({t for t in workload.usage_types if t.upper() != "COMPUTE_TIME"})
        if non_compute:
            spark_reasons.append("usage type is not compute time: " + ", ".join(non_compute))

    if workload.compute_type in {"dlt"} or "DLT" in {p.upper() for p in workload.billing_origin_products}:
        spark_reasons.append("Lakeflow pipeline (DLT) workloads stay on Spark")

    if is_streaming(workload.statement_text, workload.trigger_types):
        spark_reasons.append("streaming workload: continuous trigger or streaming APIs in SQL")

    text = " ".join(
        part for part in (workload.statement_text, workload.sql_or_notebook_path, workload.name) if part
    )
    if has_udf_or_ml(text) or has_udf_or_ml(workload.statement_text):
        spark_reasons.append("Python UDF or ML dependency detected in SQL, notebook path or job name")

    if looks_like_gpu(workload.sku_names, workload.node_types, workload.statement_text):
        spark_reasons.append("GPU compute stays on Spark")

    if (
        workload.shuffle_bytes_per_run is not None
        and workload.shuffle_bytes_per_run > assumptions.shuffle_limit_bytes
    ):
        gb = workload.shuffle_bytes_per_run / 1_000_000_000
        spark_reasons.append(f"large distributed shuffle ({gb:.1f} GB) stays on Spark")

    if workload.input_bytes_per_run is None:
        spark_reasons.append(
            "input size per run is unknown; query history read_bytes is required to route off Spark"
        )
    elif workload.input_bytes_per_run > assumptions.size_limit_bytes:
        gb = workload.input_bytes_per_run / 1_000_000_000
        spark_reasons.append(
            f"input size {gb:.1f} GB per run exceeds the {assumptions.size_limit_gb} GB DuckDB limit"
        )

    sql = workload.statement_text
    if sql:
        if has_non_lakehouse_source(sql):
            spark_reasons.append("reads a non-Delta, non-Parquet source (JDBC, Kafka or similar)")
        elif not has_lakehouse_read(sql):
            spark_reasons.append("SQL does not show Delta or Parquet table reads")
    else:
        spark_reasons.append("no SQL or notebook text available to confirm Delta or Parquet reads")

    if workload.run_count < assumptions.min_runs_for_recurring and workload.kind != "other":
        spark_reasons.append(f"not recurring: {workload.run_count} run(s) in the observation window")

    if workload.compute_type == "all_purpose" and workload.kind != "job":
        spark_reasons.append("all-purpose interactive spend without a job id stays on Spark")

    serving = _is_sql_warehouse(workload) and (
        bool(workload.dashboard_id) or is_serving_query(workload.statement_text, workload.statement_type)
    )
    if serving and not spark_reasons:
        if _high_concurrency(workload, assumptions) or workload.dashboard_id:
            reasons = [
                "SQL warehouse serving query",
                "high-concurrency BI" if _high_concurrency(workload, assumptions) else "BI dashboard query",
            ]
            if workload.input_bytes_per_run is not None:
                gb = workload.input_bytes_per_run / 1_000_000_000
                reasons.append(f"read {gb:.2f} GB per run")
            reasons.append("no streaming")
            reasons.append("no UDF or ML dependency")
            return Classification(
                candidate=False,
                confidence="high" if workload.dashboard_id else "medium",
                reasons=reasons,
                exclusions=[],
                route="clickhouse",
            )
        spark_reasons.append(
            "SQL warehouse query is not high-concurrency BI serving "
            f"({workload.run_count} runs; need {assumptions.clickhouse_min_runs} or a dashboard id)"
        )

    if spark_reasons:
        return _spark(spark_reasons)

    duckdb_reasons: list[str] = []
    duckdb_blockers: list[str] = []

    if workload.input_bytes_per_run is not None:
        gb = workload.input_bytes_per_run / 1_000_000_000
        duckdb_reasons.append(
            f"data under {assumptions.size_limit_gb} GB per run ({gb:.2f} GB)"
        )

    duckdb_reasons.append("no streaming")
    duckdb_reasons.append("no UDF or ML dependency")
    duckdb_reasons.append("Delta/Parquet reads")

    single_node = True
    if workload.worker_count is not None and workload.worker_count > 4:
        single_node = False
        duckdb_blockers.append(
            f"cluster worker_count {workload.worker_count} is not single-node friendly"
        )
    else:
        duckdb_reasons.append("single-node friendly")

    hours = _hours_per_run(workload)
    dbu_per_gb = _dbu_per_gb_per_run(workload)
    disproportionate = hours <= assumptions.short_job_hours or (
        dbu_per_gb is not None and dbu_per_gb >= assumptions.dbu_per_gb_min
    )
    if disproportionate:
        if hours <= assumptions.short_job_hours:
            duckdb_reasons.append(
                f"short batch run ({hours:.2f} h) with cluster spin-up cost"
            )
        if dbu_per_gb is not None and dbu_per_gb >= assumptions.dbu_per_gb_min:
            duckdb_reasons.append(f"disproportionate DBU ({dbu_per_gb:.2f} DBU/GB per run)")
    else:
        duckdb_blockers.append(
            "DBU and wall-clock cost are not disproportionate for a single-node move"
        )

    if duckdb_blockers or not single_node:
        return _spark(duckdb_blockers)

    confidence: str = "high"
    if (
        workload.input_bytes_per_run is not None
        and workload.input_bytes_per_run > assumptions.size_limit_low_bytes
    ):
        confidence = "medium"

    route: Route = "duckdb"
    return Classification(
        candidate=True,
        confidence=confidence,  # type: ignore[arg-type]
        reasons=duckdb_reasons,
        exclusions=[],
        route=route,
    )
