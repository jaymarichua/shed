from decimal import Decimal

from shed.assumptions import Assumptions
from shed.classify import classify_workload
from shed.estimate import estimate_workload, replacement_cost, savings_against
from tests.test_classify import _bi, _job


def test_replacement_and_savings_exact() -> None:
    # 365 hours * 1.25 * $1.00 = $456.25
    repl = replacement_cost(Decimal("365"), Decimal("1.25"), Decimal("1.00"))
    assert repl == Decimal("456.25")
    assert savings_against(Decimal("730.00"), repl) == Decimal("273.75")
    assert savings_against(Decimal("100.00"), repl) == Decimal("0.00")


def test_candidate_annual_savings_exact() -> None:
    assumptions = Assumptions()
    workload = _job(
        dbus=Decimal("365"),
        list_price_usd=Decimal("730.00"),
        wall_clock_hours=Decimal("365"),
        input_bytes_per_run=12_000_000_000,
        run_count=365,
    )
    classification = classify_workload(workload, assumptions)
    assert classification.candidate is True
    estimated = estimate_workload(workload, classification, 365, assumptions)
    assert estimated.annual_list_price_usd == Decimal("730.00")
    # likely: 365 * 1.25 * 1.00 = 456.25; savings 273.75
    assert estimated.replacement_usd_likely == Decimal("456.25")
    assert estimated.savings_usd_likely == Decimal("273.75")
    # low: 365 * 2.00 * 1.00 = 730.00; savings 0.00
    assert estimated.replacement_usd_low == Decimal("730.00")
    assert estimated.savings_usd_low == Decimal("0.00")
    # high: 365 * 0.80 * 1.00 = 292.00; savings 438.00
    assert estimated.replacement_usd_high == Decimal("292.00")
    assert estimated.savings_usd_high == Decimal("438.00")


def test_over_50gb_has_zero_savings() -> None:
    assumptions = Assumptions()
    workload = _job(
        list_price_usd=Decimal("730.00"),
        wall_clock_hours=Decimal("365"),
        input_bytes_per_run=18_000_000_000 * 4,  # 72 GB
        run_count=365,
    )
    classification = classify_workload(workload, assumptions)
    assert classification.candidate is False
    assert classification.route == "spark"
    estimated = estimate_workload(workload, classification, 365, assumptions)
    assert estimated.savings_usd_low == Decimal("0.00")
    assert estimated.savings_usd_likely == Decimal("0.00")
    assert estimated.savings_usd_high == Decimal("0.00")


def test_clickhouse_savings_use_clickhouse_rates() -> None:
    assumptions = Assumptions()
    workload = _bi(
        list_price_usd=Decimal("730.00"),
        wall_clock_hours=Decimal("365"),
        run_count=1080,
    )
    classification = classify_workload(workload, assumptions)
    assert classification.route == "clickhouse"
    estimated = estimate_workload(workload, classification, 365, assumptions)
    # likely: 365 * 1.00 * 0.50 = 182.50; savings 547.50
    assert estimated.replacement_usd_likely == Decimal("182.50")
    assert estimated.savings_usd_likely == Decimal("547.50")
    # conservative: 365 * 1.50 * 0.50 = 273.75; savings 456.25
    assert estimated.savings_usd_low == Decimal("456.25")
    # high: 365 * 0.70 * 0.50 = 127.75; savings 602.25
    assert estimated.savings_usd_high == Decimal("602.25")
