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

    size_limit_gb: Decimal = _d("100")
    size_limit_low_gb: Decimal = _d("50")
    runtime_multiplier_low: Decimal = _d("2.00")
    runtime_multiplier_likely: Decimal = _d("1.25")
    runtime_multiplier_high: Decimal = _d("0.80")
    target_hourly_usd: Decimal = _d("1.00")
    target_instance: str = "16 vCPU, 64 GiB RAM, on-demand equivalent"
    min_runs_for_recurring: int = 2
    days_in_year: int = 365
    currency: str = "USD"

    @property
    def size_limit_bytes(self) -> int:
        return int(self.size_limit_gb * Decimal(1_000_000_000))

    @property
    def size_limit_low_bytes(self) -> int:
        return int(self.size_limit_low_gb * Decimal(1_000_000_000))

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
            "Low savings uses the high runtime multiplier and only candidates "
            "at or under size_limit_low_gb.",
            "Likely savings uses runtime_multiplier_likely and candidates at or "
            "under size_limit_gb.",
            "High savings uses runtime_multiplier_high and the same candidate set "
            "as the likely case.",
            "Replacement cost is estimated DuckDB hours multiplied by target_hourly_usd.",
            "A candidate whose replacement cost exceeds current list-price spend "
            "contributes zero savings.",
        ]
        return out


DEFAULT_ASSUMPTIONS = Assumptions()
