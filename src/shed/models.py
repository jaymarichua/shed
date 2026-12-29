"""Typed records used across ingest, classification and reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

ComputeType = Literal[
    "all_purpose",
    "jobs",
    "jobs_serverless",
    "sql_classic",
    "sql_pro",
    "sql_serverless",
    "dlt",
    "interactive_serverless",
    "model_serving",
    "gpu",
    "other",
]

Route = Literal["duckdb", "clickhouse", "spark"]


@dataclass(frozen=True)
class PriceRow:
    sku_name: str
    cloud: str
    currency_code: str
    usage_unit: str
    price_start_time: datetime
    price_end_time: datetime | None
    list_price: Decimal


@dataclass
class Workload:
    """One job or recurring query after aggregation."""

    workload_id: str
    kind: Literal["job", "query", "other"]
    name: str
    workspace_id: str
    job_id: str | None
    warehouse_id: str | None
    cluster_id: str | None
    compute_type: ComputeType
    sku_names: list[str]
    dbus: Decimal
    list_price_usd: Decimal
    run_count: int
    wall_clock_hours: Decimal
    input_bytes_per_run: int | None
    tables_read: list[str]
    sql_or_notebook_path: str | None
    statement_text: str | None
    trigger_types: list[str]
    worker_count: int | None
    node_types: list[str]
    billing_origin_products: list[str]
    usage_types: list[str]
    first_seen: date | None
    last_seen: date | None
    evidence: dict[str, Any] = field(default_factory=dict)
    dashboard_id: str | None = None
    statement_type: str | None = None
    shuffle_bytes_per_run: int | None = None


@dataclass(frozen=True)
class Classification:
    candidate: bool
    confidence: Literal["high", "medium", "none"]
    reasons: list[str]
    exclusions: list[str]
    route: Route = "spark"


@dataclass
class ClassifiedWorkload:
    workload: Workload
    classification: Classification
    annual_dbus: Decimal
    annual_list_price_usd: Decimal
    annual_hours: Decimal
    replacement_usd_low: Decimal
    replacement_usd_likely: Decimal
    replacement_usd_high: Decimal
    savings_usd_low: Decimal
    savings_usd_likely: Decimal
    savings_usd_high: Decimal


@dataclass
class ScanResult:
    schema: str
    generated_at: str
    observed_start: date | None
    observed_end: date | None
    observed_days: int
    annual_factor: Decimal
    annual_spend_usd: Decimal
    observed_spend_usd: Decimal
    addressable_annual_usd: Decimal
    addressable_share: Decimal
    savings_low_usd: Decimal
    savings_likely_usd: Decimal
    savings_high_usd: Decimal
    assumptions: dict[str, Any]
    workloads: list[ClassifiedWorkload]
    source: dict[str, Any]
    unpriced_dbus: Decimal
    notes: list[str]
    duckdb_annual_usd: Decimal = Decimal("0")
    clickhouse_annual_usd: Decimal = Decimal("0")
    spark_annual_usd: Decimal = Decimal("0")
