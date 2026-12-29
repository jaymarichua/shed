"""Join usage rows to list prices and compute list-price dollars."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from tare.ingest import as_datetime, nested, price_from_struct
from tare.models import PriceRow
from tare.money import D


def parse_price_rows(rows: list[dict[str, Any]]) -> list[PriceRow]:
    parsed: list[PriceRow] = []
    for row in rows:
        start = as_datetime(row.get("price_start_time"))
        if start is None:
            continue
        price = price_from_struct(row.get("pricing"))
        if price is None:
            # flattened export
            for key in ("pricing_default", "list_price", "price"):
                if row.get(key) is not None:
                    price = D(row[key])
                    break
        if price is None:
            continue
        parsed.append(
            PriceRow(
                sku_name=str(row.get("sku_name") or ""),
                cloud=str(row.get("cloud") or ""),
                currency_code=str(row.get("currency_code") or "USD"),
                usage_unit=str(row.get("usage_unit") or "DBU"),
                price_start_time=start,
                price_end_time=as_datetime(row.get("price_end_time")),
                list_price=price,
            )
        )
    parsed.sort(key=lambda r: (r.sku_name, r.cloud, r.price_start_time))
    return parsed


def lookup_price(
    prices: list[PriceRow],
    sku_name: str,
    cloud: str,
    at: datetime,
) -> Decimal | None:
    matches = [
        p
        for p in prices
        if p.sku_name == sku_name
        and (not cloud or not p.cloud or p.cloud == cloud)
        and p.price_start_time <= at
        and (p.price_end_time is None or p.price_end_time > at)
    ]
    if not matches:
        # fall back to sku-only match
        matches = [
            p
            for p in prices
            if p.sku_name == sku_name
            and p.price_start_time <= at
            and (p.price_end_time is None or p.price_end_time > at)
        ]
    if not matches:
        return None
    matches.sort(key=lambda p: p.price_start_time, reverse=True)
    return matches[0].list_price


def usage_cost(
    row: dict[str, Any],
    prices: list[PriceRow],
) -> tuple[Decimal, Decimal | None]:
    qty = D(row.get("usage_quantity"))
    unit = str(row.get("usage_unit") or "DBU").upper()
    start = as_datetime(row.get("usage_start_time")) or as_datetime(row.get("usage_date"))
    sku = str(row.get("sku_name") or "")
    cloud = str(row.get("cloud") or "")
    if start is None:
        return qty, None
    price = lookup_price(prices, sku, cloud, start)
    if price is None:
        return qty, None
    # Non-DBU units still multiply by the listed unit price when present.
    _ = unit
    return qty, qty * price


def usage_job_id(row: dict[str, Any]) -> str | None:
    value = nested(row, "usage_metadata", "job_id")
    if value in (None, ""):
        return None
    return str(value)


def usage_cluster_id(row: dict[str, Any]) -> str | None:
    value = nested(row, "usage_metadata", "cluster_id")
    if value in (None, ""):
        return None
    return str(value)


def usage_warehouse_id(row: dict[str, Any]) -> str | None:
    value = nested(row, "usage_metadata", "warehouse_id")
    if value in (None, ""):
        return None
    return str(value)
