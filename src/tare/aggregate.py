"""Aggregate priced usage into jobs and recurring queries."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from tare.compute import classify_compute, dominant_compute
from tare.ingest import as_date, as_datetime, nested
from tare.models import ComputeType, PriceRow, Workload
from tare.pricing import usage_cluster_id, usage_cost, usage_job_id, usage_warehouse_id
from tare.sqltext import extract_tables


def _latest_scd(rows: list[dict[str, Any]], key_fields: tuple[str, ...]) -> dict[tuple[str, ...], dict[str, Any]]:
    latest: dict[tuple[str, ...], dict[str, Any]] = {}
    for row in rows:
        key = tuple(str(row.get(f) or "") for f in key_fields)
        prev = latest.get(key)
        change = as_datetime(row.get("change_time")) or datetime.min
        if prev is None:
            latest[key] = row
            continue
        prev_change = as_datetime(prev.get("change_time")) or datetime.min
        if change >= prev_change:
            latest[key] = row
    return {k: v for k, v in latest.items() if not v.get("delete_time")}


def _hours_between(start: datetime | None, end: datetime | None) -> Decimal:
    if start is None or end is None:
        return Decimal("0")
    seconds = (end - start).total_seconds()
    if seconds < 0:
        return Decimal("0")
    return Decimal(str(seconds)) / Decimal("3600")


def _boolish(value: Any) -> bool | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


class _Acc:
    def __init__(self) -> None:
        self.dbus = Decimal("0")
        self.usd = Decimal("0")
        self.unpriced = Decimal("0")
        self.hours = Decimal("0")
        self.skus: set[str] = set()
        self.origins: set[str] = set()
        self.usage_types: set[str] = set()
        self.compute_types: list[ComputeType] = []
        self.cluster_ids: set[str] = set()
        self.node_types: set[str] = set()
        self.dates: list[date] = []
        self.workspace_id = ""
        self.warehouse_id: str | None = None
        self.job_name: str | None = None
        self.notebook_path: str | None = None
        self.run_ids: set[str] = set()


def observation_window(usage_rows: list[dict[str, Any]]) -> tuple[date | None, date | None, int]:
    dates: list[date] = []
    for row in usage_rows:
        d = as_date(row.get("usage_date")) or as_date(row.get("usage_start_time"))
        if d:
            dates.append(d)
    if not dates:
        return None, None, 0
    start, end = min(dates), max(dates)
    days = (end - start).days + 1
    return start, end, days


def build_workloads(
    tables: dict[str, list[dict[str, Any]]],
    prices: list[PriceRow],
) -> tuple[list[Workload], Decimal, Decimal]:
    usage_rows = tables.get("usage") or []
    jobs_latest = _latest_scd(tables.get("jobs") or [], ("workspace_id", "job_id"))
    clusters_latest = _latest_scd(tables.get("clusters") or [], ("workspace_id", "cluster_id"))

    job_runs: dict[tuple[str, str], set[str]] = defaultdict(set)
    job_triggers: dict[tuple[str, str], set[str]] = defaultdict(set)
    job_hours: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))
    job_compute_ids: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in tables.get("job_run_timeline") or []:
        key = (str(row.get("workspace_id") or ""), str(row.get("job_id") or ""))
        run_id = str(row.get("run_id") or "")
        if run_id:
            job_runs[key].add(run_id)
        trigger = row.get("trigger_type")
        if trigger:
            job_triggers[key].add(str(trigger))
        job_hours[key] += _hours_between(
            as_datetime(row.get("period_start_time")),
            as_datetime(row.get("period_end_time")),
        )
        compute_ids = row.get("compute_ids") or []
        if isinstance(compute_ids, str):
            compute_ids = [compute_ids]
        for cid in compute_ids:
            if cid:
                job_compute_ids[key].add(str(cid))

    # Query history keyed by job id or warehouse.
    job_reads: dict[tuple[str, str], list[int]] = defaultdict(list)
    job_shuffles: dict[tuple[str, str], list[int]] = defaultdict(list)
    job_sql: dict[tuple[str, str], str] = {}
    job_statement_types: dict[tuple[str, str], str] = {}
    job_tables: dict[tuple[str, str], list[str]] = defaultdict(list)
    warehouse_queries: dict[tuple[str, str], dict[str, Any]] = {}

    for row in tables.get("query_history") or []:
        status = str(row.get("execution_status") or "FINISHED").upper()
        if status not in {"FINISHED", ""}:
            continue
        workspace = str(row.get("workspace_id") or "")
        raw_source = row.get("query_source")
        source: dict[str, Any] = raw_source if isinstance(raw_source, dict) else {}
        job_info = source.get("job_info")
        job_id = None
        if isinstance(job_info, dict) and job_info.get("job_id") not in (None, ""):
            job_id = str(job_info["job_id"])
        compute = row.get("compute") if isinstance(row.get("compute"), dict) else {}
        warehouse_id = None
        if isinstance(compute, dict) and compute.get("warehouse_id"):
            warehouse_id = str(compute["warehouse_id"])
        read_bytes = row.get("read_bytes")
        shuffle_bytes = row.get("shuffle_read_bytes")
        statement = row.get("statement_text")
        statement_text = str(statement) if statement not in (None, "", "<REDACTED>") else None
        statement_type = str(row.get("statement_type") or "") or None
        dashboard_id = None
        if isinstance(source, dict) and source.get("dashboard_id") not in (None, ""):
            dashboard_id = str(source["dashboard_id"])
        tables_read = extract_tables(statement_text)
        if job_id:
            key = (workspace, job_id)
            if read_bytes is not None:
                job_reads[key].append(int(read_bytes))
            if shuffle_bytes is not None:
                job_shuffles[key].append(int(shuffle_bytes))
            if statement_text and key not in job_sql:
                job_sql[key] = statement_text
            if statement_type and key not in job_statement_types:
                job_statement_types[key] = statement_type
            for t in tables_read:
                if t not in job_tables[key]:
                    job_tables[key].append(t)
        elif warehouse_id:
            qid = None
            if isinstance(source, dict):
                qid = source.get("sql_query_id") or source.get("dashboard_id")
            ident = str(qid or statement_text or row.get("statement_id") or "")
            wkey = (workspace, f"{warehouse_id}:{ident}")
            display_name = str(qid) if qid else (statement_text or ident)[:80]
            bucket = warehouse_queries.setdefault(
                wkey,
                {
                    "workspace_id": workspace,
                    "warehouse_id": warehouse_id,
                    "name": display_name,
                    "statement_text": statement_text,
                    "statement_type": statement_type,
                    "dashboard_id": dashboard_id,
                    "tables": tables_read,
                    "reads": [],
                    "shuffles": [],
                    "runs": 0,
                    "hours": Decimal("0"),
                    "query_id": str(qid) if qid else ident,
                },
            )
            bucket["runs"] += 1
            if read_bytes is not None:
                bucket["reads"].append(int(read_bytes))
            if shuffle_bytes is not None:
                bucket["shuffles"].append(int(shuffle_bytes))
            if dashboard_id and not bucket.get("dashboard_id"):
                bucket["dashboard_id"] = dashboard_id
            duration_ms = row.get("total_duration_ms") or row.get("execution_duration_ms") or 0
            bucket["hours"] += Decimal(str(duration_ms)) / Decimal("3600000")

    job_acc: dict[tuple[str, str], _Acc] = defaultdict(_Acc)
    warehouse_acc: dict[tuple[str, str], _Acc] = defaultdict(_Acc)
    other_acc: dict[str, _Acc] = defaultdict(_Acc)
    total_usd = Decimal("0")
    unpriced_dbus = Decimal("0")

    for row in usage_rows:
        qty, cost = usage_cost(row, prices)
        if cost is None:
            unpriced_dbus += qty
            cost_val = Decimal("0")
        else:
            cost_val = cost
            total_usd += cost_val
        workspace = str(row.get("workspace_id") or "")
        job_id = usage_job_id(row)
        warehouse_id = usage_warehouse_id(row)
        cluster_id = usage_cluster_id(row)
        sku = str(row.get("sku_name") or "")
        origin = str(row.get("billing_origin_product") or "")
        usage_type = str(row.get("usage_type") or "")
        is_serverless = _boolish(nested(row, "product_features", "is_serverless"))
        sql_tier = nested(row, "product_features", "sql_tier")
        compute_type = classify_compute(sku, origin, is_serverless, str(sql_tier) if sql_tier else None)
        hours = _hours_between(
            as_datetime(row.get("usage_start_time")),
            as_datetime(row.get("usage_end_time")),
        )
        usage_date = as_date(row.get("usage_date")) or as_date(row.get("usage_start_time"))
        node_type = nested(row, "usage_metadata", "node_type")
        notebook_path = nested(row, "usage_metadata", "notebook_path")
        job_name = nested(row, "usage_metadata", "job_name")
        run_id = nested(row, "usage_metadata", "job_run_id")

        target: _Acc
        if job_id:
            target = job_acc[(workspace, job_id)]
        elif warehouse_id:
            target = warehouse_acc[(workspace, warehouse_id)]
        else:
            other_key = origin or compute_type or "other"
            target = other_acc[f"{workspace}:{other_key}:{cluster_id or 'none'}"]

        target.dbus += qty
        target.usd += cost_val
        if cost is None:
            target.unpriced += qty
        target.hours += hours
        if sku:
            target.skus.add(sku)
        if origin:
            target.origins.add(origin)
        if usage_type:
            target.usage_types.add(usage_type)
        target.compute_types.append(compute_type)
        if cluster_id:
            target.cluster_ids.add(cluster_id)
        if node_type:
            target.node_types.add(str(node_type))
        if usage_date:
            target.dates.append(usage_date)
        target.workspace_id = workspace
        target.warehouse_id = warehouse_id
        if job_name:
            target.job_name = str(job_name)
        if notebook_path:
            target.notebook_path = str(notebook_path)
        if run_id:
            target.run_ids.add(str(run_id))

    workloads: list[Workload] = []

    for (workspace, job_id), acc in job_acc.items():
        meta = jobs_latest.get((workspace, job_id), {})
        name = str(meta.get("name") or acc.job_name or f"job-{job_id}")
        key = (workspace, job_id)
        reads = job_reads.get(key) or []
        input_bytes = max(reads) if reads else None
        shuffles = job_shuffles.get(key) or []
        shuffle_bytes = max(shuffles) if shuffles else None
        cluster_id = next(iter(acc.cluster_ids), None)
        if cluster_id is None and job_compute_ids.get(key):
            cluster_id = next(iter(job_compute_ids[key]))
        worker_count = None
        node_types = set(acc.node_types)
        if cluster_id:
            cluster = clusters_latest.get((workspace, cluster_id), {})
            if cluster:
                wc = cluster.get("worker_count")
                if wc is None:
                    wc = cluster.get("max_autoscale_workers")
                if wc is not None:
                    worker_count = int(wc)
                for field in ("worker_node_type", "driver_node_type"):
                    if cluster.get(field):
                        node_types.add(str(cluster[field]))
        run_count = len(job_runs.get(key) or acc.run_ids)
        hours = job_hours.get(key) or acc.hours
        sql = job_sql.get(key)
        path = acc.notebook_path
        workloads.append(
            Workload(
                workload_id=f"job:{workspace}:{job_id}",
                kind="job",
                name=name,
                workspace_id=workspace,
                job_id=job_id,
                warehouse_id=acc.warehouse_id,
                cluster_id=cluster_id,
                compute_type=dominant_compute(acc.compute_types),
                sku_names=sorted(acc.skus),
                dbus=acc.dbus,
                list_price_usd=acc.usd,
                run_count=run_count,
                wall_clock_hours=hours,
                input_bytes_per_run=input_bytes,
                tables_read=job_tables.get(key, []),
                sql_or_notebook_path=path or (sql[:120] if sql else None),
                statement_text=sql,
                trigger_types=sorted(job_triggers.get(key, set())),
                worker_count=worker_count,
                node_types=sorted(node_types),
                billing_origin_products=sorted(acc.origins),
                usage_types=sorted(acc.usage_types),
                first_seen=min(acc.dates) if acc.dates else None,
                last_seen=max(acc.dates) if acc.dates else None,
                statement_type=job_statement_types.get(key),
                shuffle_bytes_per_run=shuffle_bytes,
            )
        )

    # Recurring warehouse queries: attach warehouse spend proportional to query hours.
    warehouse_query_hours: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))
    for (workspace, _qkey), bucket in warehouse_queries.items():
        warehouse_query_hours[(workspace, bucket["warehouse_id"])] += bucket["hours"]

    attributed_warehouses: set[tuple[str, str]] = set()
    for (workspace, qkey), bucket in warehouse_queries.items():
        wh = (workspace, bucket["warehouse_id"])
        wh_acc = warehouse_acc.get(wh)
        if wh_acc is None:
            continue
        attributed_warehouses.add(wh)
        total_q_hours = warehouse_query_hours[wh]
        share = (bucket["hours"] / total_q_hours) if total_q_hours > 0 else Decimal("0")
        reads = bucket["reads"]
        shuffles = bucket.get("shuffles") or []
        workloads.append(
            Workload(
                workload_id=f"query:{workspace}:{qkey}",
                kind="query",
                name=str(bucket["name"] or bucket["query_id"]),
                workspace_id=workspace,
                job_id=None,
                warehouse_id=str(bucket["warehouse_id"]),
                cluster_id=None,
                compute_type=dominant_compute(wh_acc.compute_types),
                sku_names=sorted(wh_acc.skus),
                dbus=wh_acc.dbus * share,
                list_price_usd=wh_acc.usd * share,
                run_count=int(bucket["runs"]),
                wall_clock_hours=bucket["hours"],
                input_bytes_per_run=max(reads) if reads else None,
                tables_read=list(bucket["tables"]),
                sql_or_notebook_path=bucket["statement_text"][:120] if bucket["statement_text"] else None,
                statement_text=bucket["statement_text"],
                trigger_types=[],
                worker_count=None,
                node_types=sorted(wh_acc.node_types),
                billing_origin_products=sorted(wh_acc.origins),
                usage_types=sorted(wh_acc.usage_types),
                first_seen=min(wh_acc.dates) if wh_acc.dates else None,
                last_seen=max(wh_acc.dates) if wh_acc.dates else None,
                dashboard_id=bucket.get("dashboard_id"),
                statement_type=bucket.get("statement_type"),
                shuffle_bytes_per_run=max(shuffles) if shuffles else None,
            )
        )

    for (workspace, warehouse_id), acc in warehouse_acc.items():
        if (workspace, warehouse_id) in attributed_warehouses:
            continue
        workloads.append(
            Workload(
                workload_id=f"warehouse:{workspace}:{warehouse_id}",
                kind="query",
                name=f"warehouse-{warehouse_id}",
                workspace_id=workspace,
                job_id=None,
                warehouse_id=warehouse_id,
                cluster_id=None,
                compute_type=dominant_compute(acc.compute_types),
                sku_names=sorted(acc.skus),
                dbus=acc.dbus,
                list_price_usd=acc.usd,
                run_count=0,
                wall_clock_hours=acc.hours,
                input_bytes_per_run=None,
                tables_read=[],
                sql_or_notebook_path=None,
                statement_text=None,
                trigger_types=[],
                worker_count=None,
                node_types=sorted(acc.node_types),
                billing_origin_products=sorted(acc.origins),
                usage_types=sorted(acc.usage_types),
                first_seen=min(acc.dates) if acc.dates else None,
                last_seen=max(acc.dates) if acc.dates else None,
            )
        )

    for bucket_id, acc in other_acc.items():
        origin = next(iter(acc.origins), "other")
        workloads.append(
            Workload(
                workload_id=f"other:{bucket_id}",
                kind="other",
                name=f"{origin.lower()} spend",
                workspace_id=acc.workspace_id,
                job_id=None,
                warehouse_id=acc.warehouse_id,
                cluster_id=next(iter(acc.cluster_ids), None),
                compute_type=dominant_compute(acc.compute_types),
                sku_names=sorted(acc.skus),
                dbus=acc.dbus,
                list_price_usd=acc.usd,
                run_count=0,
                wall_clock_hours=acc.hours,
                input_bytes_per_run=None,
                tables_read=[],
                sql_or_notebook_path=acc.notebook_path,
                statement_text=None,
                trigger_types=[],
                worker_count=None,
                node_types=sorted(acc.node_types),
                billing_origin_products=sorted(acc.origins),
                usage_types=sorted(acc.usage_types),
                first_seen=min(acc.dates) if acc.dates else None,
                last_seen=max(acc.dates) if acc.dates else None,
            )
        )

    workloads.sort(key=lambda w: w.list_price_usd, reverse=True)
    return workloads, total_usd, unpriced_dbus
