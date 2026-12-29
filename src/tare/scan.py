"""Run a full scan from exports or an in-memory table bundle."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from tare.aggregate import build_workloads, observation_window
from tare.assumptions import DEFAULT_ASSUMPTIONS, Assumptions
from tare.classify import classify_workload
from tare.estimate import estimate_workload
from tare.ingest import ExportBundle, load_exports
from tare.models import ScanResult
from tare.money import annualise, money
from tare.pricing import parse_price_rows
from tare.version import SCHEMA_VERSION


def scan_bundle(
    bundle: ExportBundle,
    assumptions: Assumptions | None = None,
    source: dict[str, Any] | None = None,
) -> ScanResult:
    assumptions = assumptions or DEFAULT_ASSUMPTIONS
    tables = bundle.tables
    usage = tables.get("usage") or []
    prices = parse_price_rows(tables.get("list_prices") or [])
    start, end, days = observation_window(usage)
    if days <= 0:
        raise ValueError("usage export contains no dated rows")

    workloads, observed_spend, unpriced = build_workloads(tables, prices)
    classified = []
    for workload in workloads:
        classification = classify_workload(workload, assumptions)
        classified.append(estimate_workload(workload, classification, days, assumptions))

    annual_spend = money(annualise(observed_spend, days, assumptions.days_in_year))
    duckdb_annual = money(
        sum(
            (c.annual_list_price_usd for c in classified if c.classification.route == "duckdb"),
            Decimal("0"),
        )
    )
    clickhouse_annual = money(
        sum(
            (c.annual_list_price_usd for c in classified if c.classification.route == "clickhouse"),
            Decimal("0"),
        )
    )
    spark_annual = money(
        sum(
            (c.annual_list_price_usd for c in classified if c.classification.route == "spark"),
            Decimal("0"),
        )
    )
    addressable = money(duckdb_annual + clickhouse_annual)
    share = (addressable / annual_spend) if annual_spend > 0 else Decimal("0")
    savings_low = money(sum((c.savings_usd_low for c in classified), Decimal("0")))
    savings_likely = money(sum((c.savings_usd_likely for c in classified), Decimal("0")))
    savings_high = money(sum((c.savings_usd_high for c in classified), Decimal("0")))

    notes = [
        "Figures use Databricks list prices, not invoiced amounts.",
        "Cloud VM spend billed by the cloud provider is not in system.billing.usage.",
        "Classification is conservative: missing query history keeps a workload on Spark.",
        "Reads system tables only; zero business data leaves your VPC.",
    ]
    if bundle.missing_optional:
        notes.append("Optional exports not found: " + ", ".join(bundle.missing_optional) + ".")
    if unpriced > 0:
        notes.append(f"Unpriced DBU quantity (no matching list price): {unpriced}.")

    return ScanResult(
        schema=SCHEMA_VERSION,
        generated_at=datetime.now(UTC).replace(microsecond=0).isoformat(),
        observed_start=start,
        observed_end=end,
        observed_days=days,
        annual_factor=Decimal(assumptions.days_in_year) / Decimal(days),
        annual_spend_usd=annual_spend,
        observed_spend_usd=money(observed_spend),
        addressable_annual_usd=addressable,
        addressable_share=share,
        savings_low_usd=savings_low,
        savings_likely_usd=savings_likely,
        savings_high_usd=savings_high,
        assumptions=assumptions.to_dict(),
        workloads=classified,
        source=source
        or {
            "mode": "exports",
            "paths": bundle.paths,
            "missing_optional": bundle.missing_optional,
        },
        unpriced_dbus=unpriced,
        notes=notes,
        duckdb_annual_usd=duckdb_annual,
        clickhouse_annual_usd=clickhouse_annual,
        spark_annual_usd=spark_annual,
    )


def scan_exports(
    directory: Path,
    assumptions: Assumptions | None = None,
) -> ScanResult:
    bundle = load_exports(directory)
    return scan_bundle(bundle, assumptions=assumptions)
