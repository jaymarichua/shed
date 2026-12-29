"""Read Databricks system table exports with DuckDB."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from tare.money import D
from tare.tables import REQUIRED_COLUMNS

TABLE_ALIASES: dict[str, tuple[str, ...]] = {
    "usage": (
        "usage",
        "billing_usage",
        "system.billing.usage",
        "system_billing_usage",
    ),
    "list_prices": (
        "list_prices",
        "billing_list_prices",
        "system.billing.list_prices",
        "system_billing_list_prices",
        "prices",
    ),
    "jobs": (
        "jobs",
        "lakeflow_jobs",
        "system.lakeflow.jobs",
        "system_lakeflow_jobs",
        "workflow_jobs",
    ),
    "job_run_timeline": (
        "job_run_timeline",
        "lakeflow_job_run_timeline",
        "system.lakeflow.job_run_timeline",
        "system_lakeflow_job_run_timeline",
    ),
    "clusters": (
        "clusters",
        "compute_clusters",
        "system.compute.clusters",
        "system_compute_clusters",
    ),
    "query_history": (
        "query_history",
        "history",
        "query.history",
        "system.query.history",
        "system_query_history",
    ),
}

REQUIRED_TABLES = ("usage", "list_prices")


@dataclass
class ExportBundle:
    tables: dict[str, list[dict[str, Any]]]
    paths: dict[str, str]
    missing_optional: list[str]


def find_export_files(directory: Path) -> dict[str, Path]:
    if not directory.is_dir():
        raise FileNotFoundError(f"export directory not found: {directory}")
    files = [p for p in directory.iterdir() if p.is_file()]
    # Prefer Parquet when both CSV and Parquet exports exist.
    files.sort(key=lambda p: (0 if p.suffix.lower() in {".parquet", ".pq"} else 1, p.name))
    found: dict[str, Path] = {}
    for logical, aliases in TABLE_ALIASES.items():
        for path in files:
            stem = path.stem.lower().replace("-", "_")
            if path.suffix.lower() not in {".csv", ".parquet", ".pq"}:
                continue
            for alias in aliases:
                alias_norm = alias.lower().replace(".", "_")
                if stem == alias.lower() or stem == alias_norm or stem.endswith("_" + alias_norm):
                    found[logical] = path
                    break
            if logical in found:
                break
    missing = [name for name in REQUIRED_TABLES if name not in found]
    if missing:
        raise FileNotFoundError(
            "missing required exports: "
            + ", ".join(missing)
            + f" in {directory}. Need CSV or Parquet for system.billing.usage "
            "and system.billing.list_prices."
        )
    return found


def _read_relation(con: duckdb.DuckDBPyConnection, path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    quoted = str(path).replace("'", "''")
    if suffix in {".parquet", ".pq"}:
        sql = f"SELECT * FROM read_parquet('{quoted}')"
    elif suffix == ".csv":
        sql = f"SELECT * FROM read_csv_auto('{quoted}', header=true, sample_size=-1)"
    else:
        raise ValueError(f"unsupported export format: {path}")
    result = con.execute(sql)
    columns = [d[0] for d in result.description]
    rows: list[dict[str, Any]] = []
    for raw in result.fetchall():
        rows.append({columns[i]: _normalise_value(raw[i]) for i in range(len(columns))})
    return rows


def _normalise_value(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return value
        return value
    if isinstance(value, dict):
        return {k: _normalise_value(v) for k, v in value.items()}
    if isinstance(value, list):
        # DuckDB MAP values can arrive as a list of {key, value} structs.
        if value and isinstance(value[0], dict) and set(value[0].keys()) >= {"key", "value"}:
            return {str(item["key"]): _normalise_value(item["value"]) for item in value}
        return [_normalise_value(v) for v in value]
    return value


def load_exports(directory: Path) -> ExportBundle:
    paths = find_export_files(directory)
    con = duckdb.connect(database=":memory:")
    tables: dict[str, list[dict[str, Any]]] = {}
    try:
        for name, path in paths.items():
            tables[name] = _read_relation(con, path)
    finally:
        con.close()
    missing_optional = [name for name in TABLE_ALIASES if name not in tables]
    _validate_required_columns(tables)
    return ExportBundle(
        tables=tables,
        paths={k: str(v) for k, v in paths.items()},
        missing_optional=missing_optional,
    )


def _validate_required_columns(tables: dict[str, list[dict[str, Any]]]) -> None:
    for name, rows in tables.items():
        needed = REQUIRED_COLUMNS.get(name)
        if not needed or not rows:
            continue
        present = set(rows[0].keys())
        missing = [col for col in needed if col not in present]
        if missing:
            raise ValueError(
                f"{name} export is missing required columns: {', '.join(missing)}"
            )


def as_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def as_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    parsed = as_datetime(value)
    return parsed.date() if parsed else None


def nested(row: dict[str, Any], *keys: str) -> Any:
    """Read a nested field from a struct, JSON object, or flattened column."""
    if not keys:
        return None
    # Direct flattened forms: usage_metadata.job_id, usage_metadata_job_id
    dotted = ".".join(keys)
    underscored = "_".join(keys)
    if dotted in row and row[dotted] not in (None, ""):
        return row[dotted]
    if underscored in row and row[underscored] not in (None, ""):
        return row[underscored]
    current: Any = row.get(keys[0])
    if current is None and keys[0] not in row:
        # maybe the first key is already flattened without prefix
        if keys[-1] in row:
            return row[keys[-1]]
        return None
    for key in keys[1:]:
        if current is None:
            return None
        if isinstance(current, str):
            try:
                current = json.loads(current)
            except json.JSONDecodeError:
                return None
        if isinstance(current, dict):
            current = current.get(key)
        else:
            return None
    return current


def price_from_struct(pricing: Any) -> Decimal | None:
    if pricing is None:
        return None
    if isinstance(pricing, (int, float, Decimal, str)):
        try:
            return D(pricing)
        except Exception:
            return None
    if not isinstance(pricing, dict):
        return None
    effective = pricing.get("effective_list")
    if isinstance(effective, dict) and effective.get("default") is not None:
        return D(effective["default"])
    if pricing.get("default") is not None:
        return D(pricing["default"])
    promotional = pricing.get("promotional")
    if isinstance(promotional, dict) and promotional.get("default") is not None:
        return D(promotional["default"])
    return None
