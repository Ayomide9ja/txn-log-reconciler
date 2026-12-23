# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
from decimal import Decimal

import pytest

from txn_log_reconciler.readers import (normalize_status, parse_amount,
                                        parse_date, read_transactions)


def test_parse_amount_is_exact_decimal():
    assert parse_amount("0.10") + parse_amount("0.20") == Decimal("0.30")


def test_parse_amount_thousands_and_accounting_negative():
    assert parse_amount("1,234.50") == Decimal("1234.50")
    assert parse_amount("(2,000.00)") == Decimal("-2000.00")


def test_parse_amount_rejects_garbage():
    with pytest.raises(ValueError):
        parse_amount("not-a-number")


def test_status_aliases_collapse_to_canonical():
    assert normalize_status("SUCCESS") == "settled"
    assert normalize_status("completed") == "settled"
    assert normalize_status("Processing") == "pending"
    assert normalize_status("declined") == "failed"


def test_parse_date_formats():
    assert parse_date("2026-12-20").isoformat() == "2026-12-20"
    assert parse_date("2026-12-20T09:14:00Z").isoformat() == "2026-12-20"
    assert parse_date("20/12/2026").isoformat() == "2026-12-20"
    assert parse_date("") is None
    assert parse_date("someday") is None


def test_read_csv_with_alias_columns(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("transactionId,value,ccy,state\nT1,10.00,ngn,SUCCESS\n")
    txns, invalid = read_transactions(path, "left")
    assert not invalid
    assert txns[0].txn_id == "T1"
    assert txns[0].currency == "NGN"
    assert txns[0].status == "settled"


def test_read_json_wrapped_and_ndjson(tmp_path):
    wrapped = tmp_path / "a.json"
    wrapped.write_text('{"transactions": [{"id": "T1", "amount": 5,'
                       ' "currency": "USD", "status": "paid"}]}')
    txns, _ = read_transactions(wrapped, "left")
    assert txns[0].amount == Decimal("5")

    ndjson = tmp_path / "b.log"  # extension lies; content detection wins
    ndjson.write_text('{"id": "T1", "amount": 5, "currency": "USD"}\n'
                      '{"id": "T2", "amount": 6, "currency": "USD"}\n')
    txns, _ = read_transactions(ndjson, "right")
    assert [t.txn_id for t in txns] == ["T1", "T2"]


def test_invalid_rows_are_reported_not_dropped(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("txn_id,amount,currency,status\n"
                    "T1,10.00,NGN,completed\n"
                    ",10.00,NGN,completed\n"
                    "T3,oops,NGN,completed\n")
    txns, invalid = read_transactions(path, "left")
    assert len(txns) == 1
    assert [i.row for i in invalid] == [2, 3]
