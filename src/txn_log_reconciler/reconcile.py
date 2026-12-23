# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
"""The reconciliation engine.

Matching runs in two passes:

1. **Exact id match** — same ``txn_id`` on both sides. The pair is then
   compared field by field: amount (within a tolerance, for fees/rounding),
   currency and normalized status.
2. **Fallback match** — for what is left, a pair with the same currency,
   amount within tolerance, value dates inside a small window and a shared
   reference/counterparty signal. This catches the common real-world case
   where the two systems minted different ids for the same money movement.
   Fallback matches are labelled as such so a human can eyeball them.

Duplicates inside one file are flagged and only the first occurrence is
eligible to match — matching a duplicated id would hide exactly the kind
of double-posting reconciliation exists to find.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .models import InvalidRow, Transaction

CATEGORIES = (
    "matched", "amount_mismatch", "currency_mismatch", "status_mismatch",
    "missing_in_right", "missing_in_left",
    "duplicate_in_left", "duplicate_in_right", "invalid_row",
)


@dataclass
class PairResult:
    category: str
    left: Transaction | None = None
    right: Transaction | None = None
    match_type: str = "id"  # "id" | "fallback"
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "match_type": self.match_type if (self.left and self.right) else None,
            "detail": self.detail,
            "left": self.left.to_dict() if self.left else None,
            "right": self.right.to_dict() if self.right else None,
        }


@dataclass
class Report:
    results: list[PairResult] = field(default_factory=list)
    invalid: list[InvalidRow] = field(default_factory=list)
    left_count: int = 0
    right_count: int = 0
    tolerance: Decimal = Decimal("0.01")
    date_window_days: int = 2

    @property
    def counts(self) -> dict[str, int]:
        counts = {c: 0 for c in CATEGORIES}
        for r in self.results:
            counts[r.category] += 1
        counts["invalid_row"] = len(self.invalid)
        return counts

    @property
    def discrepancies(self) -> int:
        return sum(v for k, v in self.counts.items() if k != "matched")

    @property
    def matched_totals(self) -> dict[str, str]:
        totals: dict[str, Decimal] = defaultdict(Decimal)
        for r in self.results:
            if r.category == "matched" and r.left:
                totals[r.left.currency] += r.left.amount
        return {ccy: str(total) for ccy, total in sorted(totals.items())}

    def to_dict(self) -> dict:
        return {
            "summary": {
                "left_records": self.left_count,
                "right_records": self.right_count,
                "counts": self.counts,
                "discrepancies": self.discrepancies,
                "matched_totals_by_currency": self.matched_totals,
                "tolerance": str(self.tolerance),
                "date_window_days": self.date_window_days,
            },
            "results": [r.to_dict() for r in self.results],
            "invalid_rows": [i.to_dict() for i in self.invalid],
        }


def _split_duplicates(
    txns: list[Transaction], category: str
) -> tuple[dict[str, Transaction], list[PairResult]]:
    first: dict[str, Transaction] = {}
    dupes: list[PairResult] = []
    for txn in txns:
        if txn.txn_id in first:
            dupes.append(PairResult(
                category, left=txn if category.endswith("left") else None,
                right=txn if category.endswith("right") else None,
                detail=f"txn_id {txn.txn_id} already seen at row "
                       f"{first[txn.txn_id].row}"))
        else:
            first[txn.txn_id] = txn
    return first, dupes


def _compare(left: Transaction, right: Transaction,
             tolerance: Decimal, match_type: str) -> PairResult:
    if left.currency != right.currency:
        return PairResult("currency_mismatch", left, right, match_type,
                          f"{left.currency} vs {right.currency}")
    diff = abs(left.amount - right.amount)
    if diff > tolerance:
        return PairResult("amount_mismatch", left, right, match_type,
                          f"difference {diff} exceeds tolerance {tolerance}")
    if left.status != right.status:
        return PairResult("status_mismatch", left, right, match_type,
                          f"{left.status} vs {right.status}")
    return PairResult("matched", left, right, match_type)


def _signal(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _fallback_candidates(left: Transaction, rights: list[Transaction],
                         tolerance: Decimal, window: int):
    for right in rights:
        if right.currency != left.currency:
            continue
        if abs(left.amount - right.amount) > tolerance:
            continue
        if left.value_date and right.value_date:
            gap = abs((left.value_date - right.value_date).days)
            if gap > window:
                continue
        else:
            gap = window + 1  # undated pairs rank last, still allowed
        shared = (
            (_signal(left.reference) and
             _signal(left.reference) == _signal(right.reference)) or
            (_signal(left.counterparty) and
             _signal(left.counterparty) == _signal(right.counterparty))
        )
        if not shared:
            continue
        yield gap, right


def reconcile(left: list[Transaction], right: list[Transaction],
              invalid: list[InvalidRow] | None = None,
              tolerance: Decimal = Decimal("0.01"),
              date_window_days: int = 2,
              fallback: bool = True) -> Report:
    report = Report(invalid=invalid or [], left_count=len(left),
                    right_count=len(right), tolerance=tolerance,
                    date_window_days=date_window_days)
    left_by_id, left_dupes = _split_duplicates(left, "duplicate_in_left")
    right_by_id, right_dupes = _split_duplicates(right, "duplicate_in_right")
    report.results.extend(left_dupes)
    report.results.extend(right_dupes)

    unmatched_left: list[Transaction] = []
    for txn_id, ltxn in left_by_id.items():
        rtxn = right_by_id.pop(txn_id, None)
        if rtxn is None:
            unmatched_left.append(ltxn)
        else:
            report.results.append(_compare(ltxn, rtxn, tolerance, "id"))
    unmatched_right = list(right_by_id.values())

    if fallback:
        still_left: list[Transaction] = []
        for ltxn in sorted(unmatched_left, key=lambda t: t.txn_id):
            candidates = sorted(
                _fallback_candidates(ltxn, unmatched_right, tolerance,
                                     date_window_days),
                key=lambda pair: (pair[0], pair[1].txn_id))
            if candidates:
                chosen = candidates[0][1]
                unmatched_right.remove(chosen)
                report.results.append(_compare(ltxn, chosen, tolerance,
                                               "fallback"))
            else:
                still_left.append(ltxn)
        unmatched_left = still_left

    for ltxn in sorted(unmatched_left, key=lambda t: t.txn_id):
        report.results.append(PairResult(
            "missing_in_right", left=ltxn,
            detail="present in left, no counterpart in right"))
    for rtxn in sorted(unmatched_right, key=lambda t: t.txn_id):
        report.results.append(PairResult(
            "missing_in_left", right=rtxn,
            detail="present in right, no counterpart in left"))

    order = {c: i for i, c in enumerate(CATEGORIES)}
    report.results.sort(key=lambda r: (
        order[r.category],
        (r.left or r.right).txn_id if (r.left or r.right) else ""))
    return report
