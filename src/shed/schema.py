"""Versioned JSON schema for candidate jobs consumed by the rewrite engine."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

from shed.models import ClassifiedWorkload, ScanResult
from shed.money import dbus, money
from shed.version import SCHEMA_ID, SCHEMA_VERSION

CANDIDATES_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": SCHEMA_ID,
    "title": "shed.candidates.v1",
    "description": (
        "Stable candidate list emitted by shed. The paid rewrite engine consumes "
        "this document. Fields are additive within v1."
    ),
    "type": "object",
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
        "assumptions": {"type": "object"},
        "observation": {
            "type": "object",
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
                "required": [
                    "job_id",
                    "name",
                    "sql_or_notebook_path",
                    "tables_read",
                    "input_bytes_per_run",
                    "dbus",
                    "list_price_usd",
                    "compute_type",
                    "candidate",
                    "reason",
                ],
                "properties": {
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
                    "kind": {"type": "string"},
                },
            },
        },
    },
}


def candidate_reason(item: ClassifiedWorkload) -> str:
    if item.classification.candidate:
        return "; ".join(item.classification.reasons)
    return "; ".join(item.classification.exclusions)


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
        return resources.files("shed").joinpath("schema/shed.candidates.v1.json").read_text(
            encoding="utf-8"
        )
    except (FileNotFoundError, ModuleNotFoundError, AttributeError):
        return schema_json()
