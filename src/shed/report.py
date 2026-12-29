"""Terminal, JSON, Markdown and HTML reports."""

from __future__ import annotations

import html
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from shed.models import ClassifiedWorkload, ScanResult
from shed.money import format_usd, money
from shed.names import (
    CANDIDATES_FILENAME,
    PRODUCT_NAME,
    REPORT_HTML,
    REPORT_MARKDOWN,
    SUMMARY_FILENAME,
)
from shed.schema import candidate_reason, candidates_document


def top_candidates(result: ScanResult, n: int) -> list[ClassifiedWorkload]:
    rows = [w for w in result.workloads if w.classification.candidate]
    rows.sort(key=lambda w: w.savings_usd_likely, reverse=True)
    return rows[:n]


def top_jobs(result: ScanResult, n: int) -> list[ClassifiedWorkload]:
    rows = [w for w in result.workloads if w.workload.kind == "job"]
    rows.sort(key=lambda w: w.annual_list_price_usd, reverse=True)
    return rows[:n]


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
        },
        "savings_usd": {
            "low": format(money(result.savings_low_usd), "f"),
            "likely": format(money(result.savings_likely_usd), "f"),
            "high": format(money(result.savings_high_usd), "f"),
        },
        "assumptions": result.assumptions,
        "notes": result.notes,
        "source": result.source,
        "top_candidates": [
            {
                "name": item.workload.name,
                "job_id": item.workload.job_id,
                "compute_type": item.workload.compute_type,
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
                "annual_list_price_usd": format(money(item.annual_list_price_usd), "f"),
                "candidate": item.classification.candidate,
                "savings_usd_likely": format(money(item.savings_usd_likely), "f"),
                "reason": candidate_reason(item),
            }
            for item in top_jobs(result, top_n)
        ],
        "workload_count": len(result.workloads),
        "candidate_count": sum(1 for w in result.workloads if w.classification.candidate),
    }


def render_terminal(result: ScanResult, top_n: int) -> str:
    share_pct = (result.addressable_share * Decimal("100")).quantize(Decimal("0.1"))
    lines = [
        f"{PRODUCT_NAME} scan",
        f"observation: {result.observed_start} to {result.observed_end} ({result.observed_days} days)",
        f"annual list-price spend: {format_usd(result.annual_spend_usd)}",
        f"addressable annual spend: {format_usd(result.addressable_annual_usd)} ({share_pct}%)",
        (
            "estimated annual savings: "
            f"low {format_usd(result.savings_low_usd)}  "
            f"likely {format_usd(result.savings_likely_usd)}  "
            f"high {format_usd(result.savings_high_usd)}"
        ),
        "",
        "assumptions:",
        f"  size limit: {result.assumptions['size_limit_gb']} GB per run "
        f"(low range uses {result.assumptions['size_limit_low_gb']} GB)",
        (
            "  DuckDB runtime multiplier low/likely/high: "
            f"{result.assumptions['runtime_multiplier_low']} / "
            f"{result.assumptions['runtime_multiplier_likely']} / "
            f"{result.assumptions['runtime_multiplier_high']}"
        ),
        (
            f"  target instance: {result.assumptions['target_instance']} at "
            f"{format_usd(result.assumptions['target_hourly_usd'])} per hour"
        ),
        "",
        f"top {top_n} candidates by likely savings:",
    ]
    tops = top_candidates(result, top_n)
    if not tops:
        lines.append("  (none)")
    for i, item in enumerate(tops, start=1):
        w = item.workload
        size = (
            f"{w.input_bytes_per_run / 1_000_000_000:.2f} GB"
            if w.input_bytes_per_run is not None
            else "unknown"
        )
        lines.append(
            f"  {i}. {w.name}  job_id={w.job_id or '-'}  {w.compute_type}  "
            f"input={size}  annual={format_usd(item.annual_list_price_usd)}  "
            f"save={format_usd(item.savings_usd_likely)}"
        )
        lines.append(f"     {candidate_reason(item)}")
    excluded = [w for w in result.workloads if not w.classification.candidate]
    lines.append("")
    lines.append(f"excluded workloads: {len(excluded)}")
    for item in excluded[:top_n]:
        lines.append(f"  - {item.workload.name}: {candidate_reason(item)}")
    if len(excluded) > top_n:
        lines.append(f"  ... {len(excluded) - top_n} more")
    lines.append("")
    for note in result.notes:
        lines.append(f"note: {note}")
    return "\n".join(lines) + "\n"


def render_markdown(result: ScanResult, top_n: int) -> str:
    share_pct = (result.addressable_share * Decimal("100")).quantize(Decimal("0.1"))
    lines = [
        f"# {PRODUCT_NAME} finance report",
        "",
        "This report estimates Databricks list-price spend that could move to DuckDB or Polars.",
        "Figures are for a finance review. They are not an invoice.",
        "",
        f"Generated: {result.generated_at}",
        f"Observation window: {result.observed_start} to {result.observed_end} "
        f"({result.observed_days} days)",
        "",
        "## Headline figures",
        "",
        f"- Annual list-price spend: {format_usd(result.annual_spend_usd)}",
        f"- Addressable annual spend: {format_usd(result.addressable_annual_usd)} ({share_pct}%)",
        (
            f"- Estimated annual savings range: {format_usd(result.savings_low_usd)} to "
            f"{format_usd(result.savings_high_usd)}"
        ),
        f"- Likely annual savings: {format_usd(result.savings_likely_usd)}",
        f"- Observed list-price spend in the window: {format_usd(result.observed_spend_usd)}",
        "",
        f"## Top {top_n} jobs by annual spend",
        "",
        "| Rank | Job | Job id | Annual spend | In scope | Likely savings | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    jobs = top_jobs(result, top_n)
    if not jobs:
        lines.append("|  | None |  |  |  |  |  |")
    for i, item in enumerate(jobs, start=1):
        w = item.workload
        lines.append(
            f"| {i} | {w.name} | {w.job_id or ''} | "
            f"{format_usd(item.annual_list_price_usd)} | "
            f"{'yes' if item.classification.candidate else 'no'} | "
            f"{format_usd(item.savings_usd_likely)} | {candidate_reason(item)} |"
        )
    lines.extend(["", "## Assumptions", ""])
    for key in (
        "size_limit_gb",
        "size_limit_low_gb",
        "runtime_multiplier_low",
        "runtime_multiplier_likely",
        "runtime_multiplier_high",
        "target_hourly_usd",
        "target_instance",
        "min_runs_for_recurring",
        "days_in_year",
    ):
        lines.append(f"- `{key}`: {result.assumptions[key]}")
    lines.extend(["", "## What was left out", ""])
    excluded = [item for item in result.workloads if not item.classification.candidate]
    if not excluded:
        lines.append("- None")
    for item in excluded:
        lines.append(f"- {item.workload.name}: {candidate_reason(item)}")
    lines.extend(["", "## Limits", ""])
    for note in result.notes:
        lines.append(f"- {note}")
    for note in result.assumptions.get("notes", []):
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)


def render_html(result: ScanResult, top_n: int) -> str:
    share_pct = (result.addressable_share * Decimal("100")).quantize(Decimal("0.1"))
    rows = []
    for i, item in enumerate(top_jobs(result, top_n), start=1):
        w = item.workload
        rows.append(
            "<tr>"
            f"<td>{i}</td>"
            f"<td>{html.escape(w.name)}</td>"
            f"<td>{html.escape(w.job_id or '')}</td>"
            f"<td>{html.escape(format_usd(item.annual_list_price_usd))}</td>"
            f"<td>{'yes' if item.classification.candidate else 'no'}</td>"
            f"<td>{html.escape(format_usd(item.savings_usd_likely))}</td>"
            f"<td>{html.escape(candidate_reason(item))}</td>"
            "</tr>"
        )
    excl = []
    for item in result.workloads:
        if item.classification.candidate:
            continue
        excl.append(
            "<li>"
            + html.escape(item.workload.name)
            + ": "
            + html.escape(candidate_reason(item))
            + "</li>"
        )
    assumptions = "".join(
        f"<li><code>{html.escape(k)}</code>: {html.escape(str(result.assumptions[k]))}</li>"
        for k in (
            "size_limit_gb",
            "size_limit_low_gb",
            "runtime_multiplier_low",
            "runtime_multiplier_likely",
            "runtime_multiplier_high",
            "target_hourly_usd",
            "target_instance",
        )
    )
    notes = "".join(f"<li>{html.escape(n)}</li>" for n in result.notes)
    assumption_notes = "".join(
        f"<li>{html.escape(n)}</li>" for n in result.assumptions.get("notes", [])
    )
    title = html.escape(f"{PRODUCT_NAME} finance report")
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: Georgia, serif; margin: 2rem; color: #111; background: #fff; max-width: 960px; }}
h1, h2 {{ font-family: Helvetica, Arial, sans-serif; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 0.4rem 0.5rem; text-align: left; vertical-align: top; }}
th {{ background: #f2f2f2; }}
.muted {{ color: #444; }}
.headline {{ font-size: 1.15rem; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p>This report estimates Databricks list-price spend that could move to DuckDB or Polars. Figures are for a finance review. They are not an invoice.</p>
<p class="muted">Generated {html.escape(result.generated_at)}. Observation window: {html.escape(str(result.observed_start))} to {html.escape(str(result.observed_end))} ({result.observed_days} days).</p>
<h2>Headline figures</h2>
<ul class="headline">
<li>Annual list-price spend: {html.escape(format_usd(result.annual_spend_usd))}</li>
<li>Addressable annual spend: {html.escape(format_usd(result.addressable_annual_usd))} ({share_pct}%)</li>
<li>Estimated annual savings range: {html.escape(format_usd(result.savings_low_usd))} to {html.escape(format_usd(result.savings_high_usd))}</li>
<li>Likely annual savings: {html.escape(format_usd(result.savings_likely_usd))}</li>
<li>Observed list-price spend in the window: {html.escape(format_usd(result.observed_spend_usd))}</li>
</ul>
<h2>Top {top_n} jobs by annual spend</h2>
<table>
<thead><tr><th>Rank</th><th>Job</th><th>Job id</th><th>Annual spend</th><th>In scope</th><th>Likely savings</th><th>Notes</th></tr></thead>
<tbody>
{''.join(rows) if rows else '<tr><td colspan="7">None</td></tr>'}
</tbody>
</table>
<h2>Assumptions</h2>
<ul>
{assumptions}
</ul>
<h2>What was left out</h2>
<ul>
{''.join(excl) if excl else '<li>None</li>'}
</ul>
<h2>Limits</h2>
<ul>
{notes}
{assumption_notes}
</ul>
</body>
</html>
"""


def write_reports(result: ScanResult, out_dir: Path, top_n: int) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "summary_json": out_dir / SUMMARY_FILENAME,
        "candidates_json": out_dir / CANDIDATES_FILENAME,
        "markdown": out_dir / REPORT_MARKDOWN,
        "html": out_dir / REPORT_HTML,
    }
    paths["summary_json"].write_text(
        json.dumps(summary_dict(result, top_n), indent=2) + "\n", encoding="utf-8"
    )
    paths["candidates_json"].write_text(
        json.dumps(candidates_document(result), indent=2) + "\n", encoding="utf-8"
    )
    paths["markdown"].write_text(render_markdown(result, top_n), encoding="utf-8")
    paths["html"].write_text(render_html(result, top_n), encoding="utf-8")
    return paths
