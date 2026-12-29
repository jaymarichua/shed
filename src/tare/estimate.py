"""Annualise spend and estimate replacement cost and savings."""

from __future__ import annotations

from decimal import Decimal

from tare.assumptions import Assumptions
from tare.models import Classification, ClassifiedWorkload, Route, Workload
from tare.money import annualise, money


def replacement_cost(annual_hours: Decimal, multiplier: Decimal, hourly: Decimal) -> Decimal:
    return money(annual_hours * multiplier * hourly)


def savings_against(annual_cost: Decimal, replacement: Decimal) -> Decimal:
    delta = money(annual_cost) - replacement
    if delta < 0:
        return money(0)
    return money(delta)


def _route_rates(route: Route, assumptions: Assumptions) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    if route == "duckdb":
        return (
            assumptions.runtime_multiplier_low,
            assumptions.runtime_multiplier_likely,
            assumptions.runtime_multiplier_high,
            assumptions.target_hourly_usd,
        )
    if route == "clickhouse":
        return (
            assumptions.clickhouse_runtime_multiplier_low,
            assumptions.clickhouse_runtime_multiplier_likely,
            assumptions.clickhouse_runtime_multiplier_high,
            assumptions.clickhouse_hourly_usd,
        )
    if route == "spark":
        return (Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"))
    exhaustive: Route = route
    raise ValueError(f"unhandled route: {exhaustive}")


def estimate_workload(
    workload: Workload,
    classification: Classification,
    observed_days: int,
    assumptions: Assumptions,
) -> ClassifiedWorkload:
    annual_dbus = annualise(workload.dbus, observed_days, assumptions.days_in_year)
    annual_cost = money(annualise(workload.list_price_usd, observed_days, assumptions.days_in_year))
    annual_hours = annualise(workload.wall_clock_hours, observed_days, assumptions.days_in_year)

    movable = classification.route in {"duckdb", "clickhouse"}
    low_m, likely_m, high_m, hourly = _route_rates(classification.route, assumptions)

    repl_low = replacement_cost(annual_hours, low_m, hourly) if movable else money(0)
    repl_likely = replacement_cost(annual_hours, likely_m, hourly) if movable else money(0)
    repl_high = replacement_cost(annual_hours, high_m, hourly) if movable else money(0)

    in_low = movable and (
        classification.route == "clickhouse"
        or (
            workload.input_bytes_per_run is not None
            and workload.input_bytes_per_run <= assumptions.size_limit_low_bytes
        )
    )
    in_likely = movable

    sav_low = savings_against(annual_cost, repl_low) if in_low else money(0)
    sav_likely = savings_against(annual_cost, repl_likely) if in_likely else money(0)
    sav_high = savings_against(annual_cost, repl_high) if in_likely else money(0)

    return ClassifiedWorkload(
        workload=workload,
        classification=classification,
        annual_dbus=annual_dbus,
        annual_list_price_usd=annual_cost,
        annual_hours=annual_hours,
        replacement_usd_low=repl_low if in_low else money(0),
        replacement_usd_likely=repl_likely if in_likely else money(0),
        replacement_usd_high=repl_high if in_likely else money(0),
        savings_usd_low=sav_low,
        savings_usd_likely=sav_likely,
        savings_usd_high=sav_high,
    )
