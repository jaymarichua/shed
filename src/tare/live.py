"""Read-only live fetch of Databricks system tables via REST."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from tare.ingest import ExportBundle, load_exports
from tare.names import CLI_NAME

READ_ONLY_PREFIXES = ("SELECT", "WITH", "SHOW", "DESCRIBE", "DESC")

EXPORT_QUERIES: dict[str, str] = {
    "usage": """
        SELECT record_id, account_id, workspace_id, sku_name, cloud,
               usage_start_time, usage_end_time, usage_date, custom_tags,
               usage_unit, usage_quantity, usage_metadata, identity_metadata,
               record_type, ingestion_date, billing_origin_product,
               product_features, usage_type
        FROM system.billing.usage
        WHERE usage_date >= date_sub(current_date(), {days})
    """,
    "list_prices": """
        SELECT price_start_time, price_end_time, account_id, sku_name, cloud,
               currency_code, usage_unit, pricing
        FROM system.billing.list_prices
    """,
    "jobs": """
        SELECT account_id, workspace_id, job_id, name, description, creator_id,
               tags, change_time, delete_time, run_as, trigger, trigger_type,
               triggers, run_as_user_name, creator_user_name, paused,
               timeout_seconds, health_rules, deployment, create_time
        FROM system.lakeflow.jobs
    """,
    "job_run_timeline": """
        SELECT account_id, workspace_id, job_id, run_id, period_start_time,
               period_end_time, trigger_type, run_type, run_name, compute_ids,
               result_state, termination_code, job_parameters, source_task_run_id,
               root_task_run_id, compute, termination_type, setup_duration_seconds,
               queue_duration_seconds, run_duration_seconds, cleanup_duration_seconds,
               execution_duration_seconds
        FROM system.lakeflow.job_run_timeline
        WHERE period_start_time >= date_sub(current_timestamp(), {days})
    """,
    "clusters": """
        SELECT account_id, workspace_id, cluster_id, cluster_name, owned_by,
               create_time, delete_time, driver_node_type, worker_node_type,
               worker_count, min_autoscale_workers, max_autoscale_workers,
               auto_termination_minutes, enable_elastic_disk, tags, cluster_source,
               init_scripts, aws_attributes, azure_attributes, gcp_attributes,
               driver_instance_pool_id, worker_instance_pool_id, dbr_version,
               change_time, change_date, data_security_mode, policy_id
        FROM system.compute.clusters
    """,
    "query_history": """
        SELECT account_id, workspace_id, statement_id, session_id, execution_status,
               compute, executed_by_user_id, executed_by, statement_text,
               statement_type, error_message, client_application, client_driver,
               cache_origin_statement_id, total_duration_ms,
               waiting_for_compute_duration_ms, waiting_at_capacity_duration_ms,
               execution_duration_ms, compilation_duration_ms, total_task_duration_ms,
               result_fetch_duration_ms, start_time, end_time, update_time,
               read_partitions, pruned_files, read_files, read_rows, produced_rows,
               read_bytes, pruned_files_bytes, read_files_bytes, read_io_cache_percent,
               from_result_cache, spilled_local_bytes, written_bytes, written_rows,
               written_files, shuffle_read_bytes, query_source, query_parameters,
               executed_as, executed_as_user_id, query_tags
        FROM system.query.history
        WHERE start_time >= date_sub(current_timestamp(), {days})
    """,
}


class LiveError(RuntimeError):
    pass


def _assert_read_only(sql: str) -> None:
    stripped = sql.strip().lstrip("(").lstrip()
    first = stripped.split(None, 1)[0].upper() if stripped else ""
    if first not in READ_ONLY_PREFIXES:
        raise LiveError(f"refusing non-read-only statement starting with {first!r}")
    upper = f" {stripped.upper()} "
    for banned in (
        " INSERT ",
        " UPDATE ",
        " DELETE ",
        " MERGE ",
        " DROP ",
        " CREATE ",
        " ALTER ",
        " TRUNCATE ",
        " COPY ",
        " GRANT ",
        " REVOKE ",
    ):
        if banned in upper:
            raise LiveError("refusing statement that is not read-only")


def _env(name: str, fallback: str | None = None) -> str:
    value = os.environ.get(name, fallback)
    if not value:
        raise LiveError(f"missing environment variable {name}")
    return value


def _request(method: str, url: str, token: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{CLI_NAME}-cli",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise LiveError(f"Databricks API {exc.code} for {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise LiveError(f"Databricks API request failed: {exc}") from exc
    if not body:
        return {}
    parsed = json.loads(body)
    if not isinstance(parsed, dict):
        raise LiveError("unexpected Databricks API response")
    return parsed


def execute_sql(sql: str, *, host: str, token: str, warehouse_id: str) -> list[dict[str, Any]]:
    _assert_read_only(sql)
    host = host.rstrip("/")
    submitted = _request(
        "POST",
        f"{host}/api/2.0/sql/statements",
        token,
        {
            "warehouse_id": warehouse_id,
            "statement": sql,
            "wait_timeout": "50s",
            "on_wait_timeout": "CONTINUE",
            "disposition": "INLINE",
            "format": "JSON_ARRAY",
        },
    )
    statement_id = submitted.get("statement_id")
    status = (submitted.get("status") or {}).get("state")
    payload = submitted
    deadline = time.time() + 300
    while status in {"PENDING", "RUNNING"}:
        if time.time() > deadline:
            raise LiveError("timed out waiting for SQL statement")
        time.sleep(1)
        payload = _request("GET", f"{host}/api/2.0/sql/statements/{statement_id}", token)
        status = (payload.get("status") or {}).get("state")
    if status != "SUCCEEDED":
        err = (payload.get("status") or {}).get("error") or {}
        raise LiveError(f"SQL statement failed: {err}")
    manifest = payload.get("manifest") or {}
    schema = manifest.get("schema") or {}
    columns = [c.get("name") for c in schema.get("columns") or []]
    result = payload.get("result") or {}
    data = result.get("data_array") or []
    rows: list[dict[str, Any]] = []
    for raw in data:
        row = {}
        for i, col in enumerate(columns):
            value = raw[i] if i < len(raw) else None
            if isinstance(value, str) and value[:1] in "{[":
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    pass
            row[str(col)] = value
        rows.append(row)
    # Follow chunks if present.
    next_chunk = result.get("next_chunk_internal_link")
    while next_chunk:
        chunk = _request("GET", f"{host}{next_chunk}", token)
        for raw in chunk.get("data_array") or []:
            row = {}
            for i, col in enumerate(columns):
                row[str(col)] = raw[i] if i < len(raw) else None
            rows.append(row)
        next_chunk = chunk.get("next_chunk_internal_link")
    return rows


def fetch_live_exports(directory: Path, days: int = 365) -> ExportBundle:
    host = _env("DATABRICKS_HOST")
    token = os.environ.get("DATABRICKS_TOKEN") or os.environ.get("DATABRICKS_API_TOKEN")
    if not token:
        raise LiveError("missing environment variable DATABRICKS_TOKEN")
    warehouse_id = _env("DATABRICKS_WAREHOUSE_ID")
    directory.mkdir(parents=True, exist_ok=True)
    import duckdb

    con = duckdb.connect(database=":memory:")
    try:
        for name, template in EXPORT_QUERIES.items():
            sql = template.format(days=int(days))
            try:
                rows = execute_sql(sql, host=host, token=token, warehouse_id=warehouse_id)
            except LiveError:
                if name == "query_history":
                    continue
                raise
            path = directory / f"{name}.json"
            path.write_text(json.dumps(rows, default=str), encoding="utf-8")
            quoted = str(path).replace("'", "''")
            out = directory / f"{name}.parquet"
            out_q = str(out).replace("'", "''")
            if rows:
                con.execute(
                    f"COPY (SELECT * FROM read_json_auto('{quoted}')) TO '{out_q}' (FORMAT PARQUET)"
                )
            else:
                con.execute(f"COPY (SELECT 1 AS empty WHERE false) TO '{out_q}' (FORMAT PARQUET)")
            path.unlink(missing_ok=True)
    finally:
        con.close()
    return load_exports(directory)
