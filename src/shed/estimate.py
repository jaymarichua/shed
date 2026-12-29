"""Annualise spend and estimate DuckDB replacement cost and savings."""

from __future__ import annotations

from decimal import Decimal

from shed.assumptions import Assumptions
from shed.models import Classification, ClassifiedWorkload, Workload
from shed.money import annualise, money


def replacement_cost(annual_hours: Decimal, multiplier: Decimal, hourly: Decimal) -> Decimal:
    return money(annual_hours * multiplier * hourly)


def savings_against(annual_cost: Decimal, replacement: Decimal) -> Decimal:
    delta = money(annual_cost) - replacement
    if delta < 0:
        return money(0)
    return money(delta)


def estimate_workload(
    workload: Workload,
    classification: Classification,
    observed_days: int,
    assumptions: Assumptions,
) -> ClassifiedWorkload:
    annual_dbus = annualise(workload.dbus, observed_days, assumptions.days_in_year)
    annual_cost = money(annualise(workload.list_price_usd, observed_days, assumptions.days_in_year))
    annual_hours = annualise(workload.wall_clock_hours, observed_days, assumptions.days_in_year)

    repl_low = replacement_cost(
        annual_hours, assumptions.runtime_multiplier_low, assumptions.target_hourly_usd
    )
    repl_likely = replacement_cost(
        annual_hours, assumptions.runtime_multiplier_likely, assumptions.target_hourly_usd
    )
    repl_high = replacement_cost(
        annual_hours, assumptions.runtime_multiplier_high, assumptions.target_hourly_usd
    )

    in_low = (
        classification.candidate
        and workload.input_bytes_per_run is not None
        and workload.input_bytes_per_run <= assumptions.size_limit_low_bytes
    )
    in_likely = classification.candidate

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
