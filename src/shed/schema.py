"""Versioned JSON schema for candidate jobs consumed by a rewrite engine."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

from shed.models import ClassifiedWorkload, ScanResult
from shed.money import dbus, money
from shed.names import PRODUCT_NAME, SCHEMA_FILENAME, SCHEMA_ID, SCHEMA_VERSION

CANDIDATE_PROPERTIES: dict[str, Any] = {
    "job_id": {"type": ["string", "null"]},
    "workload_id": {"type": "string"},
    "name": {"type": "string"},
    "sql_or_notebook_path": {"type": ["string", "null"]},
    "tables_read": {"type": "array", "items": {"type": "string"}},
    "input_bytes_per_run": {"type": ["integer", "null"]},
    "dbus": {"type": "string"},
    "list_price_usd": {"type": "string"},
    "annual_list_price_usd": {"type": "string"},
    "compute_type": {"type": "string"},
    "candidate": {"type": "boolean"},
    "reason": {"type": "string"},
    "exclusions": {"type": "array", "items": {"type": "string"}},
    "workspace_id": {"type": "string"},
    "kind": {"type": "string", "enum": ["job", "query", "other"]},
    "warehouse_id": {"type": ["string", "null"]},
    "run_count": {"type": "integer"},
    "savings_usd_likely": {"type": "string"},
}

CANDIDATES_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": SCHEMA_ID,
    "title": SCHEMA_VERSION,
    "description": (
        f"Stable candidate list emitted by {PRODUCT_NAME}. "
        "A rewrite engine consumes this document. Fields are additive within v1."
    ),
    "type": "object",
    "additionalProperties": False,
    "required": [
        "schema",
        "schema_version",
        "generated_at",
        "assumptions",
        "observation",
        "candidates",
    ],
    "properties": {
        "schema": {"const": SCHEMA_VERSION},
        "schema_version": {"type": "integer", "const": 1},
        "generated_at": {"type": "string"},
        "assumptions": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "size_limit_gb",
                "size_limit_low_gb",
                "runtime_multiplier_low",
                "runtime_multiplier_likely",
                "runtime_multiplier_high",
                "target_hourly_usd",
                "target_instance",
                "min_runs_for_recurring",
                "days_in_year",
                "currency",
                "clickhouse_hourly_usd",
                "clickhouse_runtime_multiplier_low",
                "clickhouse_runtime_multiplier_likely",
                "clickhouse_runtime_multiplier_high",
                "clickhouse_min_runs",
                "dbu_per_gb_min",
                "short_job_hours",
                "shuffle_limit_gb",
                "size_limit_bytes",
                "notes",
            ],
            "properties": {
                "size_limit_gb": {"type": "string"},
                "size_limit_low_gb": {"type": "string"},
                "runtime_multiplier_low": {"type": "string"},
                "runtime_multiplier_likely": {"type": "string"},
                "runtime_multiplier_high": {"type": "string"},
                "target_hourly_usd": {"type": "string"},
                "target_instance": {"type": "string"},
                "min_runs_for_recurring": {"type": "integer"},
                "days_in_year": {"type": "integer"},
                "currency": {"type": "string"},
                "clickhouse_hourly_usd": {"type": "string"},
                "clickhouse_runtime_multiplier_low": {"type": "string"},
                "clickhouse_runtime_multiplier_likely": {"type": "string"},
                "clickhouse_runtime_multiplier_high": {"type": "string"},
                "clickhouse_min_runs": {"type": "integer"},
                "dbu_per_gb_min": {"type": "string"},
                "short_job_hours": {"type": "string"},
                "shuffle_limit_gb": {"type": "string"},
                "size_limit_bytes": {"type": "integer"},
                "notes": {"type": "array", "items": {"type": "string"}},
            },
        },
        "observation": {
            "type": "object",
            "additionalProperties": False,
            "required": ["start", "end", "days"],
            "properties": {
                "start": {"type": ["string", "null"]},
                "end": {"type": ["string", "null"]},
                "days": {"type": "integer"},
            },
        },
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "job_id",
                    "workload_id",
                    "name",
                    "sql_or_notebook_path",
                    "tables_read",
                    "input_bytes_per_run",
                    "dbus",
                    "list_price_usd",
                    "annual_list_price_usd",
                    "compute_type",
                    "candidate",
                    "reason",
                    "exclusions",
                    "workspace_id",
                    "kind",
                    "warehouse_id",
                    "run_count",
                    "savings_usd_likely",
                ],
                "properties": CANDIDATE_PROPERTIES,
            },
        },
    },
}


def candidate_reason(item: ClassifiedWorkload) -> str:
    if item.classification.route in {"duckdb", "clickhouse"}:
        return "; ".join(item.classification.reasons)
    if item.classification.exclusions:
        return "; ".join(item.classification.exclusions)
    return "; ".join(item.classification.reasons)


def candidates_document(result: ScanResult) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for item in result.workloads:
        w = item.workload
        rows.append(
            {
                "job_id": w.job_id,
                "workload_id": w.workload_id,
                "name": w.name,
                "sql_or_notebook_path": w.sql_or_notebook_path,
                "tables_read": w.tables_read,
                "input_bytes_per_run": w.input_bytes_per_run,
                "dbus": format(dbus(w.dbus), "f"),
                "list_price_usd": format(money(w.list_price_usd), "f"),
                "annual_list_price_usd": format(money(item.annual_list_price_usd), "f"),
                "compute_type": w.compute_type,
                "candidate": item.classification.candidate,
                "reason": candidate_reason(item),
                "exclusions": item.classification.exclusions,
                "workspace_id": w.workspace_id,
                "kind": w.kind,
                "warehouse_id": w.warehouse_id,
                "run_count": w.run_count,
                "savings_usd_likely": format(money(item.savings_usd_likely), "f"),
            }
        )
    return {
        "schema": SCHEMA_VERSION,
        "schema_version": 1,
        "generated_at": result.generated_at,
        "assumptions": result.assumptions,
        "observation": {
            "start": result.observed_start.isoformat() if result.observed_start else None,
            "end": result.observed_end.isoformat() if result.observed_end else None,
            "days": result.observed_days,
        },
        "candidates": rows,
    }


def schema_json() -> str:
    return json.dumps(CANDIDATES_SCHEMA, indent=2) + "\n"


def write_schema(path: Path) -> None:
    path.write_text(schema_json(), encoding="utf-8")


def packaged_schema_text() -> str:
    try:
        return resources.files("shed").joinpath("schema", SCHEMA_FILENAME).read_text(
            encoding="utf-8"
        )
    except (FileNotFoundError, ModuleNotFoundError, AttributeError):
        return schema_json()


def load_schema() -> dict[str, Any]:
    parsed = json.loads(packaged_schema_text())
    if not isinstance(parsed, dict):
        raise TypeError("candidate schema must be a JSON object")
    return parsed
