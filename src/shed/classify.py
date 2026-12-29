"""Conservative DuckDB / Polars candidate classification."""

from __future__ import annotations

from shed.assumptions import Assumptions
from shed.models import Classification, Workload
from shed.sqltext import (
    has_lakehouse_read,
    has_non_lakehouse_source,
    has_udf_or_ml,
    is_streaming,
    looks_like_gpu,
)

CANDIDATE_COMPUTE = {
    "jobs",
    "jobs_serverless",
    "sql_classic",
    "sql_pro",
    "sql_serverless",
    "all_purpose",
}


def classify_workload(workload: Workload, assumptions: Assumptions) -> Classification:
    exclusions: list[str] = []
    reasons: list[str] = []

    if workload.kind == "other":
        exclusions.append(
            "not a job or recurring query; spend is not attributed to a movable workload"
        )

    if workload.compute_type not in CANDIDATE_COMPUTE:
        exclusions.append(
            f"compute type {workload.compute_type} is outside DuckDB scope"
        )

    if any(t.upper() not in {"COMPUTE_TIME", "DBU", ""} for t in workload.usage_types):
        non_compute = sorted({t for t in workload.usage_types if t.upper() != "COMPUTE_TIME"})
        if non_compute:
            exclusions.append(
                "usage type is not compute time: " + ", ".join(non_compute)
            )

    if workload.compute_type in {"dlt"} or "DLT" in {p.upper() for p in workload.billing_origin_products}:
        exclusions.append("Lakeflow pipeline (DLT) workloads are excluded")

    if is_streaming(workload.statement_text, workload.trigger_types):
        exclusions.append("streaming workload: continuous trigger or streaming APIs in SQL")
    else:
        reasons.append("no streaming")

    text = " ".join(
        part for part in (workload.statement_text, workload.sql_or_notebook_path, workload.name) if part
    )
    if has_udf_or_ml(text) or has_udf_or_ml(workload.statement_text):
        exclusions.append("UDF or ML dependency detected in SQL, notebook path or job name")
    else:
        reasons.append("no UDF or ML dependency")

    if looks_like_gpu(workload.sku_names, workload.node_types, workload.statement_text):
        exclusions.append("GPU compute is not a DuckDB candidate")

    if workload.input_bytes_per_run is None:
        exclusions.append(
            "input size per run is unknown; query history read_bytes is required for a candidate"
        )
    elif workload.input_bytes_per_run > assumptions.size_limit_bytes:
        gb = workload.input_bytes_per_run / 1_000_000_000
        exclusions.append(
            f"input size {gb:.1f} GB per run exceeds the {assumptions.size_limit_gb} GB limit"
        )
    else:
        gb = workload.input_bytes_per_run / 1_000_000_000
        reasons.append(f"data under about {assumptions.size_limit_gb} GB per run ({gb:.2f} GB)")

    sql = workload.statement_text
    if sql:
        if has_non_lakehouse_source(sql):
            exclusions.append("reads a non-Delta, non-Parquet source (JDBC, Kafka or similar)")
        elif has_lakehouse_read(sql):
            reasons.append("Delta/Parquet reads")
        else:
            exclusions.append("SQL does not show Delta or Parquet table reads")
    else:
        exclusions.append(
            "no SQL or notebook text available to confirm Delta or Parquet reads"
        )

    if workload.run_count < assumptions.min_runs_for_recurring and workload.kind != "other":
        exclusions.append(
            f"not recurring: {workload.run_count} run(s) in the observation window"
        )

    if workload.worker_count is not None and workload.worker_count > 16:
        if (
            workload.input_bytes_per_run is not None
            and workload.input_bytes_per_run > assumptions.size_limit_low_bytes
        ):
            exclusions.append(
                f"cluster worker_count {workload.worker_count} is not single-node friendly "
                "for this input size"
            )
        else:
            reasons.append("single-node friendly")
    else:
        reasons.append("single-node friendly")

    if workload.compute_type == "all_purpose" and workload.kind != "job":
        exclusions.append(
            "all-purpose interactive spend without a job id is excluded"
        )

    candidate = len(exclusions) == 0
    if candidate:
        confidence: str
        if (
            workload.input_bytes_per_run is not None
            and workload.input_bytes_per_run <= assumptions.size_limit_low_bytes
        ):
            confidence = "high"
        else:
            confidence = "medium"
        # Keep a stable reason order matching the product brief.
        ordered = [
            r
            for r in (
                next((x for x in reasons if x.startswith("data under")), None),
                "no streaming" if "no streaming" in reasons else None,
                "no UDF or ML dependency" if "no UDF or ML dependency" in reasons else None,
                "Delta/Parquet reads" if "Delta/Parquet reads" in reasons else None,
                "single-node friendly" if "single-node friendly" in reasons else None,
            )
            if r
        ]
        return Classification(
            candidate=True,
            confidence=confidence,  # type: ignore[arg-type]
            reasons=ordered,
            exclusions=[],
        )

    return Classification(
        candidate=False,
        confidence="none",
        reasons=[],
        exclusions=exclusions,
    )
