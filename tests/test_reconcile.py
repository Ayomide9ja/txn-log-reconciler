# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
from datetime import date
from decimal import Decimal

from txn_log_reconciler.models import Transaction
from txn_log_reconciler.reconcile import reconcile


def txn(txn_id, amount="100.00", currency="NGN", status="settled",
        day=20, reference="", counterparty="", source="left", row=1):
    return Transaction(txn_id, Decimal(amount), currency, status,
                       date(2026, 12, day), reference, counterparty,
                       source, row)


def categories(report):
    return {r.category for r in report.results}


def test_exact_match_and_totals():
    report = reconcile([txn("T1")], [txn("T1", source="right")])
    assert report.counts["matched"] == 1
    assert report.discrepancies == 0
    assert report.matched_totals == {"NGN": "100.00"}


def test_amount_within_tolerance_matches_beyond_it_flags():
    near = reconcile([txn("T1", "100.00")],
                     [txn("T1", "100.01", source="right")])
    assert near.counts["matched"] == 1
    far = reconcile([txn("T1", "100.00")],
                    [txn("T1", "95.00", source="right")])
    assert far.counts["amount_mismatch"] == 1


def test_currency_and_status_mismatch():
    report = reconcile(
        [txn("T1"), txn("T2", status="pending")],
        [txn("T1", currency="USD", source="right"),
         txn("T2", source="right")])
    assert report.counts["currency_mismatch"] == 1
    assert report.counts["status_mismatch"] == 1


def test_missing_on_each_side():
    report = reconcile([txn("T1")], [txn("T2", source="right")],
                       fallback=False)
    assert report.counts["missing_in_right"] == 1
    assert report.counts["missing_in_left"] == 1


def test_duplicate_id_flagged_and_first_occurrence_matches():
    report = reconcile(
        [txn("T1", row=1), txn("T1", row=2)],
        [txn("T1", source="right")])
    assert report.counts["duplicate_in_left"] == 1
    assert report.counts["matched"] == 1


def test_fallback_match_on_reference_amount_and_window():
    report = reconcile(
        [txn("LEDGER-1", reference="INV-9", day=20)],
        [txn("PSP-77", reference="INV-9", day=22, source="right")])
    assert report.counts["matched"] == 1
    assert report.results[0].match_type == "fallback"


def test_fallback_refuses_without_shared_signal_or_outside_window():
    no_signal = reconcile([txn("A", day=20)],
                          [txn("B", day=20, source="right")])
    assert no_signal.counts["matched"] == 0
    too_late = reconcile(
        [txn("A", reference="INV-9", day=20)],
        [txn("B", reference="INV-9", day=25, source="right")])
    assert too_late.counts["matched"] == 0


def test_fallback_never_steals_an_id_matched_record():
    report = reconcile(
        [txn("T1", reference="INV-9"), txn("T2", reference="INV-9")],
        [txn("T1", reference="INV-9", source="right")])
    assert report.counts["matched"] == 1
    assert report.counts["missing_in_right"] == 1
