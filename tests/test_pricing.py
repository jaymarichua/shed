from datetime import UTC, datetime
from decimal import Decimal

from tare.models import PriceRow
from tare.pricing import lookup_price, parse_price_rows, usage_cost


def _prices() -> list[PriceRow]:
    return parse_price_rows(
        [
            {
                "sku_name": "PREMIUM_JOBS_COMPUTE",
                "cloud": "AWS",
                "currency_code": "USD",
                "usage_unit": "DBU",
                "price_start_time": "2024-01-01T00:00:00+00:00",
                "price_end_time": "2026-01-01T00:00:00+00:00",
                "pricing": {"default": "0.10", "effective_list": {"default": "0.10"}},
            },
            {
                "sku_name": "PREMIUM_JOBS_COMPUTE",
                "cloud": "AWS",
                "currency_code": "USD",
                "usage_unit": "DBU",
                "price_start_time": "2026-01-01T00:00:00+00:00",
                "price_end_time": None,
                "pricing": {"default": "0.15", "effective_list": {"default": "0.15"}},
            },
        ]
    )


def test_lookup_uses_price_in_force() -> None:
    prices = _prices()
    at = datetime(2026, 2, 1, tzinfo=UTC)
    assert lookup_price(prices, "PREMIUM_JOBS_COMPUTE", "AWS", at) == Decimal("0.15")
    earlier = datetime(2025, 6, 1, tzinfo=UTC)
    assert lookup_price(prices, "PREMIUM_JOBS_COMPUTE", "AWS", earlier) == Decimal("0.10")


def test_usage_cost_exact() -> None:
    prices = _prices()
    row = {
        "sku_name": "PREMIUM_JOBS_COMPUTE",
        "cloud": "AWS",
        "usage_unit": "DBU",
        "usage_quantity": "48.0",
        "usage_start_time": "2026-01-02T02:00:00+00:00",
    }
    qty, cost = usage_cost(row, prices)
    assert qty == Decimal("48.0")
    assert cost == Decimal("7.20")


def test_retraction_and_restatement_net() -> None:
    prices = _prices()
    rows = [
        {
            "sku_name": "PREMIUM_JOBS_COMPUTE",
            "cloud": "AWS",
            "usage_quantity": "48.0",
            "usage_start_time": "2026-01-01T02:00:00+00:00",
        },
        {
            "sku_name": "PREMIUM_JOBS_COMPUTE",
            "cloud": "AWS",
            "usage_quantity": "-48.0",
            "usage_start_time": "2026-01-01T02:00:00+00:00",
        },
        {
            "sku_name": "PREMIUM_JOBS_COMPUTE",
            "cloud": "AWS",
            "usage_quantity": "46.0",
            "usage_start_time": "2026-01-01T02:00:00+00:00",
        },
    ]
    total = Decimal("0")
    for row in rows:
        _, cost = usage_cost(row, prices)
        assert cost is not None
        total += cost
    assert total == Decimal("6.90")
