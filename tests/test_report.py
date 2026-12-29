from pathlib import Path

from tare.cli import main
from tare.demo_data import generate_demo_exports
from tare.names import PRIVACY_GUARANTEE, REPORT_HTML, REPORT_MARKDOWN
from tare.report import render_html, render_markdown, top_waste_jobs
from tare.scan import scan_exports


def test_html_and_markdown_executive_report(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    result = scan_exports(fixtures)
    html = render_html(result, 10)
    markdown = render_markdown(result, 10)

    for text in (html, markdown):
        assert PRIVACY_GUARANTEE in text
        assert "DuckDB candidates" in text
        assert "ClickHouse candidates" in text
        assert "Keep on Spark" in text
        assert "Conservative" in text
        assert "Likely" in text
        assert "High" in text

    assert html.startswith("<!DOCTYPE html>")
    assert "<style>" in html
    assert "cdn." not in html.lower()
    assert "https://" not in html
    assert "http://" not in html
    assert "linear-gradient" not in html
    assert "Top 10 highest-waste jobs" in html
    assert "executive savings report" in markdown
    assert "| Rank | Job | Route | Annual spend | Conservative | Likely | High |" in markdown

    waste = top_waste_jobs(result, 10)
    assert waste
    assert waste[0].savings_usd_likely >= waste[-1].savings_usd_likely
    top = waste[0]
    assert top.workload.name in html
    assert top.workload.name in markdown
    assert f"{top.savings_usd_likely:.2f}" in html.replace(",", "")


def test_report_command_writes_html_and_markdown(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    out = tmp_path / "report-out"
    html_path = tmp_path / "custom-report.html"
    rc = main(
        [
            "report",
            "--demo",
            "--fixtures",
            str(fixtures),
            "--out",
            str(out),
            "--html",
            str(html_path),
        ]
    )
    assert rc == 0
    markdown = (out / REPORT_MARKDOWN).read_text(encoding="utf-8")
    html = html_path.read_text(encoding="utf-8")
    assert (out / REPORT_MARKDOWN).is_file()
    assert html_path.is_file()
    assert PRIVACY_GUARANTEE in html
    assert PRIVACY_GUARANTEE in markdown
    assert "q-bi-revenue" in html
    assert "ClickHouse candidates" in html


def test_demo_html_flag(tmp_path: Path) -> None:
    out = tmp_path / "demo-out"
    html_path = out / "executive.html"
    rc = main(["demo", "--out", str(out), "--html", str(html_path)])
    assert rc == 0
    assert html_path.is_file()
    text = html_path.read_text(encoding="utf-8")
    assert "Keep on Spark" in text
    assert PRIVACY_GUARANTEE in text


def test_scan_html_flag(tmp_path: Path) -> None:
    fixtures = tmp_path / "fixtures"
    generate_demo_exports(fixtures)
    out = tmp_path / "scan-out"
    rc = main(["scan", "--exports", str(fixtures), "--out", str(out), "--html"])
    assert rc == 0
    html = (out / REPORT_HTML).read_text(encoding="utf-8")
    markdown = (out / REPORT_MARKDOWN).read_text(encoding="utf-8")
    assert "Addressable waste" in html
    assert "Routing split" in markdown
