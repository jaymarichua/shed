"""Exact decimal helpers for DBU and dollar maths."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

TWOPLACES = Decimal("0.01")
SIXPLACES = Decimal("0.000001")


def D(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise TypeError("boolean is not a numeric quantity")
    return Decimal(str(value))


def money(value: Any) -> Decimal:
    return D(value).quantize(TWOPLACES, rounding=ROUND_HALF_EVEN)


def dbus(value: Any) -> Decimal:
    return D(value).quantize(SIXPLACES, rounding=ROUND_HALF_EVEN)


def annualise(observed: Decimal, observed_days: int, days_in_year: int = 365) -> Decimal:
    if observed_days <= 0:
        raise ValueError("observed_days must be positive")
    return observed * Decimal(days_in_year) / Decimal(observed_days)


def format_usd(value: Any) -> str:
    q = money(value)
    sign = "-" if q < 0 else ""
    return f"{sign}${abs(q):,.2f}"


def format_dbus(value: Any) -> str:
    return f"{dbus(value):,.6f}"
