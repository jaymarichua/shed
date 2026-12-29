import json
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from shed.cli import main
from shed.demo_data import generate_demo_exports
from shed.names import (
    CANDIDATES_FILENAME,
    CLI_NAME,
    PACKAGE_NAME,
    REPORT_HTML,
    REPORT_MARKDOWN,
    SCHEMA_VERSION,
    SUMMARY_FILENAME,
)
from shed.scan import scan_exports
from shed.schema import candidates_document


def _cli_cmd() -> list[str]:
    exe = shutil.which(CLI_NAME)
    if exe:
        return [exe]
    return [sys.executable, "-m", PACKAGE_NAME]


def test_demo_cli_end_to_end(tmp_path: Path) -> None:
    """Run the installed demo command and check the finance report artefacts."""
    out = tmp_path / "demo-out"
    proc = subprocess.run(
        [*_cli_cmd(), "demo", "--out", str(out), "--top", "10"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "annual list-price spend:" in proc.stdout
    assert "estimated annual savings:" in proc.stdout
    assert "DuckDB" in proc.stdout
    assert "ClickHouse" in proc.stdout
    assert "Reads system tables only; zero business data leaves your VPC" in proc.stdout
    summary = json.loads((out / SUMMARY_FILENAME).read_text(encoding="utf-8"))
    candidates = json.loads((out / CANDIDATES_FILENAME).read_text(encoding="utf-8"))
    html = (out / REPORT_HTML).read_text(encoding="utf-8")
    markdown = (out / REPORT_MARKDOWN).read_text(encoding="utf-8")
    assert candidates["schema"] == SCHEMA_VERSION
    assert candidates["schema_version"] == 1
    assert "executive savings report" in html
    assert "Annual spend" in html
    assert "Addressable waste" in html
    assert "DuckDB candidates" in html
    assert "ClickHouse candidates" in html
    assert "Keep on Spark" in html
    assert "Conservative" in html
    assert "Likely" in html
    assert "Top 10 highest-waste jobs" in html
    assert "Reads system tables only; zero business data leaves your VPC" in html
    assert "cdn." not in html.lower()
    assert "https://" not in html
    assert "<style>" in html
    assert "# " in markdown and "executive savings report" in markdown
    assert "Total annualised Databricks spend:" in markdown
    assert "Addressable waste:" in markdown
    assert "DuckDB candidates" in markdown
    assert "ClickHouse candidates" in markdown
    assert "Keep on Spark" in markdown
    assert "Conservative annual savings:" in markdown
    assert "Top 10 highest-waste jobs" in markdown
    assert "Reads system tables only; zero business data leaves your VPC" in markdown
    names = {row["name"]: row for row in candidates["candidates"]}
    assert names["nightly_orders_mart"]["candidate"] is True
    assert names["clickstream_sessionise"]["candidate"] is False
    assert names["q-bi-revenue"]["candidate"] is False
    assert Decimal(summary["spend"]["annual_list_price_usd"]) > 0
    assert Decimal(summary["savings_usd"]["likely"]) >= Decimal(summary["savings_usd"]["low"])
    assert Decimal(summary["savings_usd"]["high"]) >= Decimal(summary["savings_usd"]["likely"])
    assert Decimal(summary["savings_usd"]["conservative"]) == Decimal(summary["savings_usd"]["low"])
    assert len(summary["top_jobs"]) <= 10
    assert Decimal(summary["top_jobs"][0]["savings_usd_likely"]) >= Decimal(
        summary["top_jobs"][-1]["savings_usd_likely"]
    )
    routes = {row["name"]: row["route"] for row in summary["top_jobs"]}
    assert routes["nightly_orders_mart"] == "duckdb"


def test_demo_end_to_end(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    out = tmp_path / "out"
    rc = main(["demo", "--fixtures", str(fixtures), "--out", str(out), "--top", "10"])
    assert rc == 0
    summary = json.loads((out / SUMMARY_FILENAME).read_text(encoding="utf-8"))
    candidates = json.loads((out / CANDIDATES_FILENAME).read_text(encoding="utf-8"))
    assert (out / REPORT_HTML).is_file()
    assert (out / REPORT_MARKDOWN).is_file()
    assert candidates["schema"] == SCHEMA_VERSION
    assert candidates["schema_version"] == 1
    names = {row["name"]: row for row in candidates["candidates"]}
    assert names["nightly_orders_mart"]["candidate"] is True
    assert names["hourly_customer_features"]["candidate"] is True
    assert names["inventory_snapshot"]["candidate"] is True
    assert names["clickstream_sessionise"]["candidate"] is False
    assert names["events_bronze_stream"]["candidate"] is False
    assert names["churn_model_train"]["candidate"] is False
    assert names["vendor_enrich_udf"]["candidate"] is False
    assert names["embedding_gpu_batch"]["candidate"] is False
    assert names["marketing_jdbc_pull"]["candidate"] is False
    assert names["q-bi-revenue"]["candidate"] is False
    by_route = {c.workload.name: c.classification.route for c in scan_exports(fixtures).workloads}
    assert by_route["nightly_orders_mart"] == "duckdb"
    assert by_route["hourly_customer_features"] == "duckdb"
    assert by_route["inventory_snapshot"] == "duckdb"
    assert by_route["q-finance-close"] == "duckdb"
    assert by_route["q-bi-revenue"] == "clickhouse"
    assert by_route["clickstream_sessionise"] == "spark"
    assert by_route["events_bronze_stream"] == "spark"
    assert by_route["vendor_enrich_udf"] == "spark"
    assert Decimal(summary["spend"]["annual_list_price_usd"]) > 0
    assert Decimal(summary["savings_usd"]["likely"]) >= Decimal(summary["savings_usd"]["low"])
    assert Decimal(summary["savings_usd"]["high"]) >= Decimal(summary["savings_usd"]["likely"])


def test_demo_job_1001_dollars_exact(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    result = scan_exports(fixtures)
    by_name = {c.workload.name: c for c in result.workloads}
    job = by_name["nightly_orders_mart"]
    # 89 days * 48 DBU + 46 DBU restated = 4318 DBU; * 0.15 = 647.70
    assert job.workload.dbus == Decimal("4318.0")
    assert job.workload.list_price_usd == Decimal("647.70")
    # 90 days observed, annual factor 365/90
    expected_annual = (Decimal("647.70") * Decimal(365) / Decimal(90)).quantize(Decimal("0.01"))
    assert job.annual_list_price_usd == expected_annual
    doc = candidates_document(result)
    row = next(r for r in doc["candidates"] if r["job_id"] == "1001")
    assert row["candidate"] is True
    assert row["input_bytes_per_run"] == 12_000_000_000
    assert "sales.orders" in row["tables_read"]


def test_csv_prices_round_trip(tmp_path: Path) -> None:
    fixtures = tmp_path / "csvfix"
    generate_demo_exports(fixtures)
    # Drop parquet prices so the CSV export is used.
    (fixtures / "list_prices.parquet").unlink()
    result = scan_exports(fixtures)
    assert result.observed_spend_usd > 0
