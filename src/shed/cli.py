"""Command-line interface for shed."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

from shed.assumptions import Assumptions
from shed.demo_data import generate_demo_exports, packaged_demo_dir
from shed.live import LiveError, fetch_live_exports
from shed.names import CLI_NAME, DEMO_OUT_DIR, SCAN_OUT_DIR
from shed.report import render_terminal, write_reports
from shed.scan import scan_bundle, scan_exports
from shed.schema import schema_json, write_schema
from shed.version import SCHEMA_VERSION, __version__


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
    )


def _add_assumption_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--size-limit-gb", default="100", help="candidate input size cap in GB")
    parser.add_argument(
        "--size-limit-low-gb",
        default="50",
        help="input size cap used for the low savings range",
    )
    parser.add_argument("--runtime-multiplier-low", default="2.00")
    parser.add_argument("--runtime-multiplier-likely", default="1.25")
    parser.add_argument("--runtime-multiplier-high", default="0.80")
    parser.add_argument("--target-hourly-usd", default="1.00")
    parser.add_argument(
        "--target-instance",
        default="16 vCPU, 64 GiB RAM, on-demand equivalent",
    )
    parser.add_argument("--top", type=int, default=10, help="number of top jobs to print")
    parser.add_argument("--out", type=Path, default=None, help="output directory")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=CLI_NAME,
        description=(
            "Estimate how much of a Databricks bill could move to DuckDB or Polars, "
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

    assumptions = _assumptions_from_args(args)
    if args.out is None:
        args.out = Path(DEMO_OUT_DIR) if args.command == "demo" else Path(SCAN_OUT_DIR)

    if args.command == "demo":
        fixtures = _ensure_demo_fixtures(args.fixtures)
        result = scan_exports(fixtures, assumptions=assumptions)
        result.source = {
            "mode": "demo",
            "fixtures": str(fixtures),
            "schema": SCHEMA_VERSION,
        }
    elif args.command == "scan":
        if args.live and args.exports:
            parser.error("use either --exports or --live, not both")
        if args.live:
            tmp = Path(args.out) / "live-exports"
            try:
                bundle = fetch_live_exports(tmp, days=args.days)
            except LiveError as exc:
                sys.stderr.write(f"{CLI_NAME}: {exc}\n")
                return 2
            result = scan_bundle(
                bundle,
                assumptions=assumptions,
                source={"mode": "live", "days": args.days, "read_only": True},
            )
        elif args.exports:
            result = scan_exports(args.exports, assumptions=assumptions)
        else:
            parser.error("scan requires --exports DIR or --live")
            return 2
    else:
        parser.error(f"unknown command {args.command}")
        return 2

    sys.stdout.write(render_terminal(result, args.top))
    paths = write_reports(result, args.out, args.top)
    sys.stdout.write("wrote:\n")
    for path in paths.values():
        sys.stdout.write(f"  {path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
