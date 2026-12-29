"""Command-line interface for tare."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

from tare.assumptions import Assumptions
from tare.demo_data import generate_demo_exports, packaged_demo_dir
from tare.live import LiveError, fetch_live_exports
from tare.models import ScanResult
from tare.names import CLI_NAME, DEMO_OUT_DIR, SCAN_OUT_DIR
from tare.report import render_executive_terminal, render_terminal, write_reports
from tare.scan import scan_bundle, scan_exports
from tare.schema import schema_json, write_schema
from tare.version import SCHEMA_VERSION, __version__


def _assumptions_from_args(args: argparse.Namespace) -> Assumptions:
    base = Assumptions()
    return Assumptions(
        size_limit_gb=Decimal(str(args.size_limit_gb)),
        size_limit_low_gb=Decimal(str(args.size_limit_low_gb)),
        runtime_multiplier_low=Decimal(str(args.runtime_multiplier_low)),
        runtime_multiplier_likely=Decimal(str(args.runtime_multiplier_likely)),
        runtime_multiplier_high=Decimal(str(args.runtime_multiplier_high)),
        target_hourly_usd=Decimal(str(args.target_hourly_usd)),
        target_instance=args.target_instance,
        min_runs_for_recurring=base.min_runs_for_recurring,
        days_in_year=base.days_in_year,
        currency=base.currency,
        clickhouse_hourly_usd=Decimal(
            str(getattr(args, "clickhouse_hourly_usd", base.clickhouse_hourly_usd))
        ),
        clickhouse_runtime_multiplier_low=base.clickhouse_runtime_multiplier_low,
        clickhouse_runtime_multiplier_likely=base.clickhouse_runtime_multiplier_likely,
        clickhouse_runtime_multiplier_high=base.clickhouse_runtime_multiplier_high,
        clickhouse_min_runs=base.clickhouse_min_runs,
        dbu_per_gb_min=base.dbu_per_gb_min,
        short_job_hours=base.short_job_hours,
        shuffle_limit_gb=base.shuffle_limit_gb,
    )


def _add_assumption_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--size-limit-gb", default="50", help="DuckDB candidate input size cap in GB")
    parser.add_argument(
        "--size-limit-low-gb",
        default="50",
        help="input size cap used for the conservative savings range",
    )
    parser.add_argument("--runtime-multiplier-low", default="2.00")
    parser.add_argument("--runtime-multiplier-likely", default="1.25")
    parser.add_argument("--runtime-multiplier-high", default="0.80")
    parser.add_argument("--target-hourly-usd", default="1.00")
    parser.add_argument(
        "--target-instance",
        default="16 vCPU, 64 GiB RAM, on-demand equivalent",
    )
    parser.add_argument("--clickhouse-hourly-usd", default="0.50")
    parser.add_argument("--top", type=int, default=10, help="number of top jobs to print")
    parser.add_argument("--out", type=Path, default=None, help="output directory")
    parser.add_argument(
        "--html",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="write the executive HTML report (optional PATH; default is <out>/tare-report.html)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=CLI_NAME,
        description=(
            "Estimate how much of a Databricks bill could move to DuckDB or ClickHouse, "
            "and what that would save at list price."
        ),
    )
    parser.add_argument("--version", action="version", version=f"{CLI_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan exported system tables or a live workspace")
    scan.add_argument(
        "--exports",
        type=Path,
        help="directory of CSV or Parquet exports of Databricks system tables",
    )
    scan.add_argument(
        "--live",
        action="store_true",
        help="read system tables through the Databricks SQL API (read-only)",
    )
    scan.add_argument("--days", type=int, default=365, help="live lookback window in days")
    _add_assumption_flags(scan)

    demo = sub.add_parser("demo", help="run an end-to-end scan on synthetic fixtures")
    demo.add_argument("--fixtures", type=Path, help="optional fixture directory")
    _add_assumption_flags(demo)
    demo.set_defaults(out=Path(DEMO_OUT_DIR))

    report = sub.add_parser(
        "report",
        help="write the one-page executive HTML and Markdown savings report",
    )
    report.add_argument(
        "--exports",
        type=Path,
        help="directory of CSV or Parquet exports of Databricks system tables",
    )
    report.add_argument(
        "--live",
        action="store_true",
        help="read system tables through the Databricks SQL API (read-only)",
    )
    report.add_argument("--days", type=int, default=365, help="live lookback window in days")
    report.add_argument(
        "--demo",
        action="store_true",
        help="run on the synthetic fixtures shipped with the package",
    )
    report.add_argument("--fixtures", type=Path, help="optional fixture directory for --demo")
    _add_assumption_flags(report)

    schema = sub.add_parser("schema", help="print the versioned candidate JSON schema")
    schema.add_argument("--out", type=Path, help="write the schema to this path")

    return parser


def _ensure_demo_fixtures(path: Path | None) -> Path:
    if path is not None:
        if not path.exists() or not any(path.glob("usage.*")):
            generate_demo_exports(path)
        return path
    packaged = packaged_demo_dir()
    if packaged.exists() and any(packaged.glob("usage.*")):
        return packaged
    generate_demo_exports(packaged)
    return packaged


def _html_path(args: argparse.Namespace) -> Path | None:
    raw = getattr(args, "html", None)
    if raw in (None, ""):
        return None
    return Path(raw)


def _scan_from_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> ScanResult | int:
    assumptions = _assumptions_from_args(args)
    if args.command == "demo" or (args.command == "report" and (args.demo or (not args.exports and not args.live))):
        fixtures = _ensure_demo_fixtures(getattr(args, "fixtures", None))
        result = scan_exports(fixtures, assumptions=assumptions)
        result.source = {
            "mode": "demo",
            "fixtures": str(fixtures),
            "schema": SCHEMA_VERSION,
        }
        return result
    if args.live and args.exports:
        parser.error("use either --exports or --live, not both")
    if args.live:
        tmp = Path(args.out) / "live-exports"
        try:
            bundle = fetch_live_exports(tmp, days=args.days)
        except LiveError as exc:
            sys.stderr.write(f"{CLI_NAME}: {exc}\n")
            return 2
        return scan_bundle(
            bundle,
            assumptions=assumptions,
            source={"mode": "live", "days": args.days, "read_only": True},
        )
    if args.exports:
        return scan_exports(args.exports, assumptions=assumptions)
    parser.error("scan requires --exports DIR or --live")
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "schema":
        text = schema_json()
        if args.out:
            write_schema(args.out)
        else:
            sys.stdout.write(text)
        return 0

    if args.out is None:
        if args.command == "demo" or (args.command == "report" and not getattr(args, "exports", None) and not getattr(args, "live", False)):
            args.out = Path(DEMO_OUT_DIR)
        else:
            args.out = Path(SCAN_OUT_DIR)

    scanned = _scan_from_args(parser, args)
    if isinstance(scanned, int):
        return scanned
    result = scanned

    if args.command == "report":
        sys.stdout.write(render_executive_terminal(result, args.top))
    else:
        sys.stdout.write(render_terminal(result, args.top))
    paths = write_reports(
        result,
        args.out,
        args.top,
        html_path=_html_path(args),
        write_html=True,
    )
    sys.stdout.write("wrote:\n")
    for path in paths.values():
        sys.stdout.write(f"  {path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
