"""Configurable estimation assumptions. All values are printed in reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any


def _d(value: str | float | int | Decimal) -> Decimal:
    return Decimal(str(value))


@dataclass(frozen=True)
class Assumptions:
    """Parameters that control classification and savings maths.

    Runtime multipliers convert observed Databricks wall-clock hours into
    estimated DuckDB hours. Values above 1.0 assume DuckDB is slower.
    """

    size_limit_gb: Decimal = _d("50")
    size_limit_low_gb: Decimal = _d("50")
    runtime_multiplier_low: Decimal = _d("2.00")
    runtime_multiplier_likely: Decimal = _d("1.25")
    runtime_multiplier_high: Decimal = _d("0.80")
    target_hourly_usd: Decimal = _d("1.00")
    target_instance: str = "16 vCPU, 64 GiB RAM, on-demand equivalent"
    min_runs_for_recurring: int = 2
    days_in_year: int = 365
    currency: str = "USD"
    clickhouse_hourly_usd: Decimal = _d("0.50")
    clickhouse_runtime_multiplier_low: Decimal = _d("1.50")
    clickhouse_runtime_multiplier_likely: Decimal = _d("1.00")
    clickhouse_runtime_multiplier_high: Decimal = _d("0.70")
    clickhouse_min_runs: int = 24
    dbu_per_gb_min: Decimal = _d("0.50")
    short_job_hours: Decimal = _d("4")
    shuffle_limit_gb: Decimal = _d("50")

    @property
    def size_limit_bytes(self) -> int:
        return int(self.size_limit_gb * Decimal(1_000_000_000))

    @property
    def size_limit_low_bytes(self) -> int:
        return int(self.size_limit_low_gb * Decimal(1_000_000_000))

    @property
    def shuffle_limit_bytes(self) -> int:
        return int(self.shuffle_limit_gb * Decimal(1_000_000_000))

    def to_dict(self) -> dict[str, Any]:
        raw = asdict(self)
        out: dict[str, Any] = {}
        for key, value in raw.items():
            if isinstance(value, Decimal):
                out[key] = format(value, "f")
            else:
                out[key] = value
        out["size_limit_bytes"] = self.size_limit_bytes
        out["notes"] = [
            "Savings ranges use list-price DBU spend from system.billing.usage "
            "joined to system.billing.list_prices. Negotiated discounts are not applied.",
            "Databricks cloud VM charges are not present in system.billing.usage "
            "and are excluded from current spend.",
            "Conservative savings uses the high runtime multiplier.",
            "Likely savings uses runtime_multiplier_likely.",
            "High savings uses runtime_multiplier_high.",
            "DuckDB replacement cost is estimated DuckDB hours multiplied by target_hourly_usd.",
            "ClickHouse replacement cost is estimated query hours multiplied by "
            "clickhouse_hourly_usd.",
            "A movable workload whose replacement cost exceeds current list-price spend "
            "contributes zero savings.",
            "DuckDB candidates are single-node batch jobs under size_limit_gb with "
            "disproportionate DBU or short wall-clock time.",
            "ClickHouse candidates are high-concurrency SQL warehouse or BI serving queries.",
            "Streaming, Python UDFs, large shuffles and oversized jobs stay on Spark.",
        ]
        return out


DEFAULT_ASSUMPTIONS = Assumptions()
