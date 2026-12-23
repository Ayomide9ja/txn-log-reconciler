# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
"""Command-line entry point.

Exit codes are part of the contract, so this drops straight into cron
or CI: 0 = clean, 1 = discrepancies found, 2 = could not run.
"""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .readers import read_transactions
from .reconcile import reconcile
from .report import render_exceptions_csv, render_json, render_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="txn-reconcile",
        description="Reconcile two transaction logs (CSV, JSON or NDJSON) "
                    "and report every discrepancy.")
    parser.add_argument("left", help="left log file, e.g. internal ledger export")
    parser.add_argument("right", help="right log file, e.g. processor settlement")
    parser.add_argument("--left-format", default="auto",
                        choices=("auto", "csv", "json", "ndjson"))
    parser.add_argument("--right-format", default="auto",
                        choices=("auto", "csv", "json", "ndjson"))
    parser.add_argument("--tolerance", default="0.01",
                        help="amount difference still counted as a match "
                             "(default: 0.01, for rounding/fees)")
    parser.add_argument("--date-window-days", type=int, default=2,
                        help="fallback matching date window (default: 2)")
    parser.add_argument("--no-fallback", action="store_true",
                        help="match on transaction id only")
    parser.add_argument("--out", help="write the full JSON report here")
    parser.add_argument("--exceptions",
                        help="write discrepancies-only CSV here")
    parser.add_argument("--summary", help="write a Markdown summary here")
    parser.add_argument("--no-fail", action="store_true",
                        help="exit 0 even when discrepancies are found")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        tolerance = Decimal(args.tolerance)
        if tolerance < 0:
            raise InvalidOperation
    except InvalidOperation:
        print(f"error: --tolerance must be a non-negative number, "
              f"got {args.tolerance!r}", file=sys.stderr)
        return 2
    try:
        left, left_invalid = read_transactions(args.left, "left",
                                               args.left_format)
        right, right_invalid = read_transactions(args.right, "right",
                                                 args.right_format)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = reconcile(left, right, invalid=left_invalid + right_invalid,
                       tolerance=tolerance,
                       date_window_days=args.date_window_days,
                       fallback=not args.no_fallback)

    outputs = {
        args.out: render_json(report),
        args.exceptions: render_exceptions_csv(report),
        args.summary: render_markdown(report, Path(args.left).name,
                                      Path(args.right).name),
    }
    try:
        for path, content in outputs.items():
            if path:
                Path(path).write_text(content, encoding="utf-8")
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not any(outputs):
        print(render_json(report), end="")

    counts = report.counts
    print(f"matched={counts['matched']} "
          f"discrepancies={report.discrepancies} "
          f"(left={report.left_count} right={report.right_count})",
          file=sys.stderr)
    if report.discrepancies and not args.no_fail:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
