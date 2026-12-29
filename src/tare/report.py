"""Terminal, JSON, Markdown and HTML reports."""

from __future__ import annotations

import html
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from tare.models import ClassifiedWorkload, Route, ScanResult
from tare.money import format_usd, money
from tare.names import (
    CANDIDATES_FILENAME,
    PRIVACY_GUARANTEE,
    PRODUCT_NAME,
    REPORT_HTML,
    REPORT_MARKDOWN,
    SUMMARY_FILENAME,
)
from tare.schema import candidate_reason, candidates_document

ROUTE_LABELS: dict[Route, str] = {
    "duckdb": "DuckDB candidates",
    "clickhouse": "ClickHouse candidates",
    "spark": "Keep on Spark",
}


def top_candidates(result: ScanResult, n: int) -> list[ClassifiedWorkload]:
    rows = [w for w in result.workloads if w.classification.route in {"duckdb", "clickhouse"}]
    rows.sort(key=lambda w: w.savings_usd_likely, reverse=True)
    return rows[:n]


def top_jobs(result: ScanResult, n: int) -> list[ClassifiedWorkload]:
    rows = list(result.workloads)
    rows.sort(key=lambda w: (w.savings_usd_likely, w.annual_list_price_usd), reverse=True)
    return rows[:n]


def top_waste_jobs(result: ScanResult, n: int) -> list[ClassifiedWorkload]:
    return top_jobs(result, n)


def _share_pct(part: Decimal, whole: Decimal) -> Decimal:
    if whole <= 0:
        return Decimal("0.0")
    return ((part / whole) * Decimal("100")).quantize(Decimal("0.1"))


def _route_label(route: Route) -> str:
    if route == "duckdb":
        return ROUTE_LABELS["duckdb"]
    if route == "clickhouse":
        return ROUTE_LABELS["clickhouse"]
    if route == "spark":
        return ROUTE_LABELS["spark"]
    exhaustive: Route = route
    raise ValueError(f"unhandled route: {exhaustive}")


def _input_gb(item: ClassifiedWorkload) -> str:
    size = item.workload.input_bytes_per_run
    if size is None:
        return "unknown"
    return f"{size / 1_000_000_000:.2f} GB"


def summary_dict(result: ScanResult, top_n: int) -> dict[str, Any]:
    return {
        "schema": result.schema,
        "generated_at": result.generated_at,
        "observation": {
            "start": result.observed_start.isoformat() if result.observed_start else None,
            "end": result.observed_end.isoformat() if result.observed_end else None,
            "days": result.observed_days,
            "annual_factor": format(result.annual_factor, "f"),
        },
        "spend": {
            "observed_list_price_usd": format(money(result.observed_spend_usd), "f"),
            "annual_list_price_usd": format(money(result.annual_spend_usd), "f"),
            "addressable_annual_usd": format(money(result.addressable_annual_usd), "f"),
            "addressable_share": format(result.addressable_share, "f"),
            "duckdb_annual_usd": format(money(result.duckdb_annual_usd), "f"),
            "clickhouse_annual_usd": format(money(result.clickhouse_annual_usd), "f"),
            "spark_annual_usd": format(money(result.spark_annual_usd), "f"),
        },
        "savings_usd": {
            "conservative": format(money(result.savings_low_usd), "f"),
            "low": format(money(result.savings_low_usd), "f"),
            "likely": format(money(result.savings_likely_usd), "f"),
            "high": format(money(result.savings_high_usd), "f"),
        },
        "privacy": PRIVACY_GUARANTEE,
        "assumptions": result.assumptions,
        "notes": result.notes,
        "source": result.source,
        "top_candidates": [
            {
                "name": item.workload.name,
                "job_id": item.workload.job_id,
                "compute_type": item.workload.compute_type,
                "route": item.classification.route,
                "annual_list_price_usd": format(money(item.annual_list_price_usd), "f"),
                "savings_usd_likely": format(money(item.savings_usd_likely), "f"),
                "reason": candidate_reason(item),
            }
            for item in top_candidates(result, top_n)
        ],
        "top_jobs": [
            {
                "name": item.workload.name,
                "job_id": item.workload.job_id,
                "compute_type": item.workload.compute_type,
                "route": item.classification.route,
                "annual_list_price_usd": format(money(item.annual_list_price_usd), "f"),
                "candidate": item.classification.candidate,
                "savings_usd_conservative": format(money(item.savings_usd_low), "f"),
                "savings_usd_likely": format(money(item.savings_usd_likely), "f"),
                "savings_usd_high": format(money(item.savings_usd_high), "f"),
                "reason": candidate_reason(item),
            }
            for item in top_waste_jobs(result, top_n)
        ],
        "workload_count": len(result.workloads),
        "candidate_count": sum(1 for w in result.workloads if w.classification.candidate),
        "duckdb_count": sum(1 for w in result.workloads if w.classification.route == "duckdb"),
        "clickhouse_count": sum(1 for w in result.workloads if w.classification.route == "clickhouse"),
        "spark_count": sum(1 for w in result.workloads if w.classification.route == "spark"),
    }


def render_terminal(result: ScanResult, top_n: int) -> str:
    share_pct = _share_pct(result.addressable_annual_usd, result.annual_spend_usd)
    lines = [
        f"{PRODUCT_NAME} scan",
        f"observation: {result.observed_start} to {result.observed_end} ({result.observed_days} days)",
        f"annual list-price spend: {format_usd(result.annual_spend_usd)}",
        f"addressable annual waste: {format_usd(result.addressable_annual_usd)} ({share_pct}%)",
        (
            "routing: "
            f"DuckDB {format_usd(result.duckdb_annual_usd)}  "
            f"ClickHouse {format_usd(result.clickhouse_annual_usd)}  "
            f"Keep on Spark {format_usd(result.spark_annual_usd)}"
        ),
        (
            "estimated annual savings: "
            f"conservative {format_usd(result.savings_low_usd)}  "
            f"likely {format_usd(result.savings_likely_usd)}  "
            f"high {format_usd(result.savings_high_usd)}"
        ),
        f"privacy: {PRIVACY_GUARANTEE}",
        "",
        "assumptions:",
        f"  DuckDB size limit: {result.assumptions['size_limit_gb']} GB per run",
        (
            "  DuckDB runtime multiplier conservative/likely/high: "
            f"{result.assumptions['runtime_multiplier_low']} / "
            f"{result.assumptions['runtime_multiplier_likely']} / "
            f"{result.assumptions['runtime_multiplier_high']}"
        ),
        (
            f"  DuckDB target instance: {result.assumptions['target_instance']} at "
            f"{format_usd(result.assumptions['target_hourly_usd'])} per hour"
        ),
        (
            "  ClickHouse runtime multiplier conservative/likely/high: "
            f"{result.assumptions['clickhouse_runtime_multiplier_low']} / "
            f"{result.assumptions['clickhouse_runtime_multiplier_likely']} / "
            f"{result.assumptions['clickhouse_runtime_multiplier_high']} "
            f"at {format_usd(result.assumptions['clickhouse_hourly_usd'])} per hour"
        ),
        "",
        f"top {top_n} highest-waste jobs by likely savings:",
    ]
    tops = top_waste_jobs(result, top_n)
    if not tops:
        lines.append("  (none)")
    for i, item in enumerate(tops, start=1):
        w = item.workload
        lines.append(
            f"  {i}. {w.name}  job_id={w.job_id or '-'}  {w.compute_type}  "
            f"route={item.classification.route}  input={_input_gb(item)}  "
            f"annual={format_usd(item.annual_list_price_usd)}  "
            f"save={format_usd(item.savings_usd_likely)}"
        )
        lines.append(f"     {candidate_reason(item)}")
    lines.append("")
    for note in result.notes:
        lines.append(f"note: {note}")
    return "\n".join(lines) + "\n"


def render_executive_terminal(result: ScanResult, top_n: int) -> str:
    share_pct = _share_pct(result.addressable_annual_usd, result.annual_spend_usd)
    lines = [
        f"{PRODUCT_NAME} executive savings report",
        f"observation: {result.observed_start} to {result.observed_end} ({result.observed_days} days)",
        f"annual Databricks spend: {format_usd(result.annual_spend_usd)}",
        f"addressable waste: {format_usd(result.addressable_annual_usd)} ({share_pct}%)",
        f"  DuckDB candidates: {format_usd(result.duckdb_annual_usd)}",
        f"  ClickHouse candidates: {format_usd(result.clickhouse_annual_usd)}",
        f"  Keep on Spark: {format_usd(result.spark_annual_usd)}",
        (
            "annual savings: "
            f"conservative {format_usd(result.savings_low_usd)}  "
            f"likely {format_usd(result.savings_likely_usd)}  "
            f"high {format_usd(result.savings_high_usd)}"
        ),
        f"privacy: {PRIVACY_GUARANTEE}",
        "",
        f"top {top_n} highest-waste jobs:",
    ]
    for i, item in enumerate(top_waste_jobs(result, top_n), start=1):
        lines.append(
            f"  {i}. {item.workload.name}  route={item.classification.route}  "
            f"annual={format_usd(item.annual_list_price_usd)}  "
            f"save={format_usd(item.savings_usd_likely)}"
        )
    return "\n".join(lines) + "\n"


def render_markdown(result: ScanResult, top_n: int) -> str:
    share_pct = _share_pct(result.addressable_annual_usd, result.annual_spend_usd)
    duck_pct = _share_pct(result.duckdb_annual_usd, result.annual_spend_usd)
    ch_pct = _share_pct(result.clickhouse_annual_usd, result.annual_spend_usd)
    spark_pct = _share_pct(result.spark_annual_usd, result.annual_spend_usd)
    lines = [
        f"# {PRODUCT_NAME} executive savings report",
        "",
        "One-page estimate of annualised Databricks list-price spend and the share that can move off Spark.",
        "Figures are for a CTO or Head of Data review. They are not an invoice.",
        "",
        f"**{PRIVACY_GUARANTEE}**",
        "",
        f"Generated: {result.generated_at}",
        f"Observation window: {result.observed_start} to {result.observed_end} "
        f"({result.observed_days} days)",
        "",
        "## Headline figures",
        "",
        f"- Total annualised Databricks spend: {format_usd(result.annual_spend_usd)}",
        (
            f"- Addressable waste: {format_usd(result.addressable_annual_usd)} "
            f"({share_pct}% of annual spend)"
        ),
        f"- Conservative annual savings: {format_usd(result.savings_low_usd)}",
        f"- Likely annual savings: {format_usd(result.savings_likely_usd)}",
        f"- High annual savings: {format_usd(result.savings_high_usd)}",
        "",
        "## Routing split",
        "",
        "| Route | Annual spend | Share | Rule |",
        "| --- | --- | --- | --- |",
        (
            f"| DuckDB candidates | {format_usd(result.duckdb_annual_usd)} | {duck_pct}% | "
            "Single-node batch jobs under 50 GB burning disproportionate DBU or spin-up cost |"
        ),
        (
            f"| ClickHouse candidates | {format_usd(result.clickhouse_annual_usd)} | {ch_pct}% | "
            "High-concurrency BI and SQL warehouse serving queries |"
        ),
        (
            f"| Keep on Spark | {format_usd(result.spark_annual_usd)} | {spark_pct}% | "
            "Large distributed shuffles, streaming, Python UDFs, and other Spark-only work |"
        ),
        "",
        "## Savings range",
        "",
        "| Case | Annual USD savings |",
        "| --- | --- |",
        f"| Conservative | {format_usd(result.savings_low_usd)} |",
        f"| Likely | {format_usd(result.savings_likely_usd)} |",
        f"| High | {format_usd(result.savings_high_usd)} |",
        "",
        f"## Top {top_n} highest-waste jobs",
        "",
        "| Rank | Job | Route | Annual spend | Conservative | Likely | High |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    jobs = top_waste_jobs(result, top_n)
    if not jobs:
        lines.append("|  | None |  |  |  |  |  |")
    for i, item in enumerate(jobs, start=1):
        w = item.workload
        lines.append(
            f"| {i} | {w.name} | {_route_label(item.classification.route)} | "
            f"{format_usd(item.annual_list_price_usd)} | "
            f"{format_usd(item.savings_usd_low)} | "
            f"{format_usd(item.savings_usd_likely)} | "
            f"{format_usd(item.savings_usd_high)} |"
        )
    lines.extend(["", "## Assumptions", ""])
    for key in (
        "size_limit_gb",
        "runtime_multiplier_low",
        "runtime_multiplier_likely",
        "runtime_multiplier_high",
        "target_hourly_usd",
        "target_instance",
        "clickhouse_hourly_usd",
        "clickhouse_runtime_multiplier_low",
        "clickhouse_runtime_multiplier_likely",
        "clickhouse_runtime_multiplier_high",
        "clickhouse_min_runs",
        "dbu_per_gb_min",
        "short_job_hours",
        "shuffle_limit_gb",
    ):
        lines.append(f"- `{key}`: {result.assumptions[key]}")
    lines.extend(["", "## Limits", ""])
    for note in result.notes:
        lines.append(f"- {note}")
    for note in result.assumptions.get("notes", []):
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)


def render_html(result: ScanResult, top_n: int) -> str:
    share_pct = _share_pct(result.addressable_annual_usd, result.annual_spend_usd)
    duck_pct = _share_pct(result.duckdb_annual_usd, result.annual_spend_usd)
    ch_pct = _share_pct(result.clickhouse_annual_usd, result.annual_spend_usd)
    spark_pct = _share_pct(result.spark_annual_usd, result.annual_spend_usd)
    job_rows = []
    for i, item in enumerate(top_waste_jobs(result, top_n), start=1):
        w = item.workload
        job_rows.append(
            "<tr>"
            f"<td>{i}</td>"
            f"<td>{html.escape(w.name)}</td>"
            f"<td>{html.escape(_route_label(item.classification.route))}</td>"
            f"<td class='num'>{html.escape(format_usd(item.annual_list_price_usd))}</td>"
            f"<td class='num'>{html.escape(format_usd(item.savings_usd_low))}</td>"
            f"<td class='num'>{html.escape(format_usd(item.savings_usd_likely))}</td>"
            f"<td class='num'>{html.escape(format_usd(item.savings_usd_high))}</td>"
            "</tr>"
        )
    title = html.escape(f"{PRODUCT_NAME} executive savings report")
    window = (
        f"{html.escape(str(result.observed_start))} to {html.escape(str(result.observed_end))} "
        f"({result.observed_days} days)"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
@page {{ size: A4; margin: 14mm; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  color: #1a1a1a;
  background: #fff;
  font-family: "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif;
  font-size: 12.5px;
  line-height: 1.35;
}}
.page {{
  max-width: 860px;
  margin: 0 auto;
  padding: 28px 32px 24px;
}}
h1, h2, .kicker, .kpi .label, th {{
  font-family: "Segoe UI", "Helvetica Neue", Helvetica, Arial, sans-serif;
}}
.kicker {{
  margin: 0 0 4px;
  font-size: 11px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: #555;
}}
h1 {{
  margin: 0 0 6px;
  font-size: 26px;
  font-weight: 650;
  letter-spacing: -0.02em;
}}
.meta, .lede {{ margin: 0 0 10px; color: #333; }}
.privacy {{
  margin: 12px 0 16px;
  padding: 8px 10px;
  border: 1px solid #1a1a1a;
  font-family: "Segoe UI", "Helvetica Neue", Helvetica, Arial, sans-serif;
  font-size: 12px;
}}
.kpis {{
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin: 0 0 16px;
}}
.kpi {{
  border-top: 2px solid #1a1a1a;
  padding-top: 6px;
}}
.kpi .label {{
  display: block;
  font-size: 10px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #555;
}}
.kpi .value {{
  display: block;
  margin-top: 2px;
  font-size: 18px;
  font-variant-numeric: tabular-nums;
}}
h2 {{
  margin: 14px 0 6px;
  font-size: 13px;
  font-weight: 650;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}}
table {{
  width: 100%;
  border-collapse: collapse;
  margin: 0 0 8px;
}}
th, td {{
  border-bottom: 1px solid #ddd;
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}}
th {{
  font-size: 10px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #444;
  font-weight: 650;
}}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.small {{
  color: #444;
  font-size: 11px;
}}
@media print {{
  .page {{ padding: 0; max-width: none; }}
  .kpis {{ break-inside: avoid; }}
  table {{ break-inside: avoid; }}
}}
@media (max-width: 720px) {{
  .kpis {{ grid-template-columns: 1fr 1fr; }}
  .page {{ padding: 18px 16px; }}
}}
</style>
</head>
<body>
<main class="page">
<p class="kicker">{html.escape(PRODUCT_NAME)} · Databricks savings</p>
<h1>Executive savings report</h1>
<p class="lede">Annualised list-price spend and the share that can move to DuckDB or ClickHouse. Figures are for a CTO or Head of Data review. They are not an invoice.</p>
<p class="meta">Generated {html.escape(result.generated_at)}. Observation window: {window}.</p>
<p class="privacy">{html.escape(PRIVACY_GUARANTEE)}</p>
<section class="kpis">
<div class="kpi"><span class="label">Annual spend</span><span class="value">{html.escape(format_usd(result.annual_spend_usd))}</span></div>
<div class="kpi"><span class="label">Addressable waste</span><span class="value">{html.escape(format_usd(result.addressable_annual_usd))} · {share_pct}%</span></div>
<div class="kpi"><span class="label">Likely savings</span><span class="value">{html.escape(format_usd(result.savings_likely_usd))}</span></div>
<div class="kpi"><span class="label">Savings range</span><span class="value">{html.escape(format_usd(result.savings_low_usd))} – {html.escape(format_usd(result.savings_high_usd))}</span></div>
</section>
<h2>Routing split</h2>
<table>
<thead><tr><th>Route</th><th class="num">Annual spend</th><th class="num">Share</th><th>What belongs here</th></tr></thead>
<tbody>
<tr><td>DuckDB candidates</td><td class="num">{html.escape(format_usd(result.duckdb_annual_usd))}</td><td class="num">{duck_pct}%</td><td>Single-node batch jobs under 50 GB burning disproportionate DBU or spin-up cost</td></tr>
<tr><td>ClickHouse candidates</td><td class="num">{html.escape(format_usd(result.clickhouse_annual_usd))}</td><td class="num">{ch_pct}%</td><td>High-concurrency BI and SQL warehouse serving queries</td></tr>
<tr><td>Keep on Spark</td><td class="num">{html.escape(format_usd(result.spark_annual_usd))}</td><td class="num">{spark_pct}%</td><td>Large distributed shuffles, streaming, Python UDFs, and other Spark-only work</td></tr>
</tbody>
</table>
<h2>Savings range</h2>
<table>
<thead><tr><th>Case</th><th class="num">Annual USD savings</th></tr></thead>
<tbody>
<tr><td>Conservative</td><td class="num">{html.escape(format_usd(result.savings_low_usd))}</td></tr>
<tr><td>Likely</td><td class="num">{html.escape(format_usd(result.savings_likely_usd))}</td></tr>
<tr><td>High</td><td class="num">{html.escape(format_usd(result.savings_high_usd))}</td></tr>
</tbody>
</table>
<h2>Top {top_n} highest-waste jobs</h2>
<table>
<thead><tr><th>Rank</th><th>Job</th><th>Route</th><th class="num">Annual spend</th><th class="num">Conservative</th><th class="num">Likely</th><th class="num">High</th></tr></thead>
<tbody>
{''.join(job_rows) if job_rows else '<tr><td colspan="7">None</td></tr>'}
</tbody>
</table>
<p class="small">Conservative / likely / high use the printed runtime multipliers. DuckDB replacement cost is hours times the target instance price. ClickHouse replacement cost is query hours times the ClickHouse hourly price. Dollars are Databricks list prices. Cloud VM charges billed outside system.billing.usage are excluded.</p>
</main>
</body>
</html>
"""


def write_reports(
    result: ScanResult,
    out_dir: Path,
    top_n: int,
    html_path: Path | None = None,
    write_html: bool = True,
) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "summary_json": out_dir / SUMMARY_FILENAME,
        "candidates_json": out_dir / CANDIDATES_FILENAME,
        "markdown": out_dir / REPORT_MARKDOWN,
    }
    paths["summary_json"].write_text(
        json.dumps(summary_dict(result, top_n), indent=2) + "\n", encoding="utf-8"
    )
    paths["candidates_json"].write_text(
        json.dumps(candidates_document(result), indent=2) + "\n", encoding="utf-8"
    )
    paths["markdown"].write_text(render_markdown(result, top_n), encoding="utf-8")
    if write_html:
        target = html_path if html_path is not None else out_dir / REPORT_HTML
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_html(result, top_n), encoding="utf-8")
        paths["html"] = target
    return paths
