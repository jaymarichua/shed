from decimal import Decimal

from tare.money import annualise, dbus, money


def test_line_cost_exact() -> None:
    qty = Decimal("10")
    price = Decimal("0.40")
    assert money(qty * price) == Decimal("4.00")


def test_annualise_365_is_identity() -> None:
    observed = Decimal("73.00")
    assert annualise(observed, 365, 365) == Decimal("73.00")


def test_annualise_90_days() -> None:
    observed = Decimal("90.00")
    # 90 * 365 / 90 = 365
    assert annualise(observed, 90, 365) == Decimal("365.00")


def test_dbus_quantise() -> None:
    assert dbus(Decimal("1.23456789")) == Decimal("1.234568")
