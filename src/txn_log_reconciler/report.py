# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
"""Render a reconciliation Report as JSON, an exceptions CSV and Markdown."""
from __future__ import annotations

import csv
import io
import json

from .reconcile import Report

EXCEPTION_COLUMNS = [
    "category", "match_type", "txn_id", "detail",
    "left_amount", "left_currency", "left_status", "left_row",
    "right_txn_id", "right_amount", "right_currency", "right_status",
    "right_row",
]


def render_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2) + "\n"


def render_exceptions_csv(report: Report) -> str:
    """Only the rows a human must act on — matched pairs stay out."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXCEPTION_COLUMNS)
    writer.writeheader()
    for r in report.results:
        if r.category == "matched":
            continue
        writer.writerow({
            "category": r.category,
            "match_type": r.match_type if (r.left and r.right) else "",
            "txn_id": (r.left or r.right).txn_id if (r.left or r.right) else "",
            "detail": r.detail,
            "left_amount": str(r.left.amount) if r.left else "",
            "left_currency": r.left.currency if r.left else "",
            "left_status": r.left.status if r.left else "",
            "left_row": r.left.row if r.left else "",
            "right_txn_id": r.right.txn_id if r.right else "",
            "right_amount": str(r.right.amount) if r.right else "",
            "right_currency": r.right.currency if r.right else "",
            "right_status": r.right.status if r.right else "",
            "right_row": r.right.row if r.right else "",
        })
    for inv in report.invalid:
        writer.writerow({"category": "invalid_row", "detail":
                         f"{inv.source} row {inv.row}: {inv.reason}"})
    return buffer.getvalue()


def render_markdown(report: Report, left_name: str, right_name: str) -> str:
    counts = report.counts
    lines = [
        "# Reconciliation summary",
        "",
        f"- Left: `{left_name}` — {report.left_count} records",
        f"- Right: `{right_name}` — {report.right_count} records",
        f"- Amount tolerance: {report.tolerance}",
        f"- Fallback date window: {report.date_window_days} day(s)",
        "",
        "| Category | Count |",
        "|---|---:|",
    ]
    for category, count in counts.items():
        lines.append(f"| {category} | {count} |")
    lines += ["", "## Matched totals by currency", ""]
    if report.matched_totals:
        lines += ["| Currency | Matched total |", "|---|---:|"]
        lines += [f"| {ccy} | {total} |"
                  for ccy, total in report.matched_totals.items()]
    else:
        lines.append("No matched transactions.")
    verdict = ("Clean — every record reconciled."
               if report.discrepancies == 0 else
               f"{report.discrepancies} discrepanc"
               f"{'y' if report.discrepancies == 1 else 'ies'} to review.")
    lines += ["", f"**Verdict:** {verdict}", ""]
    return "\n".join(lines)
