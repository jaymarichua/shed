import json
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from shed.cli import main
from shed.demo_data import generate_demo_exports
from shed.scan import scan_exports
from shed.schema import candidates_document


def _shed_cmd() -> list[str]:
    exe = shutil.which("shed")
    if exe:
        return [exe]
    return [sys.executable, "-m", "shed"]


def test_shed_demo_cli_end_to_end(tmp_path: Path) -> None:
    """Run the installed `shed demo` command and check the report artefacts."""
    out = tmp_path / "demo-out"
    proc = subprocess.run(
        [*_shed_cmd(), "demo", "--out", str(out), "--top", "5"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "annual list-price spend:" in proc.stdout
    assert "estimated annual savings:" in proc.stdout
    summary = json.loads((out / "shed-summary.json").read_text(encoding="utf-8"))
    candidates = json.loads((out / "shed-candidates.json").read_text(encoding="utf-8"))
    html = (out / "shed-report.html").read_text(encoding="utf-8")
    markdown = (out / "shed-report.md").read_text(encoding="utf-8")
    assert candidates["schema"] == "shed.candidates.v1"
    assert candidates["schema_version"] == 1
    assert (out / "shed-report.html").is_file()
    assert (out / "shed-report.md").is_file()
    assert "shed report" in html
    assert "# shed report" in markdown
    names = {row["name"]: row for row in candidates["candidates"]}
    assert names["nightly_orders_mart"]["candidate"] is True
    assert names["clickstream_sessionise"]["candidate"] is False
    assert Decimal(summary["spend"]["annual_list_price_usd"]) > 0
    assert Decimal(summary["savings_usd"]["likely"]) >= Decimal(summary["savings_usd"]["low"])
    assert Decimal(summary["savings_usd"]["high"]) >= Decimal(summary["savings_usd"]["likely"])


def test_demo_end_to_end(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    out = tmp_path / "out"
    rc = main(["demo", "--fixtures", str(fixtures), "--out", str(out), "--top", "5"])
    assert rc == 0
    summary = json.loads((out / "shed-summary.json").read_text(encoding="utf-8"))
    candidates = json.loads((out / "shed-candidates.json").read_text(encoding="utf-8"))
    assert (out / "shed-report.html").is_file()
    assert (out / "shed-report.md").is_file()
    assert candidates["schema"] == "shed.candidates.v1"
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
