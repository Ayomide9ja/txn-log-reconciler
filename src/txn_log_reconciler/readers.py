# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
"""Read CSV, JSON and NDJSON transaction logs into normalized records.

Real exports never agree on column names: one system says ``txn_id``,
another says ``transactionId``, a third says ``reference``. The alias
tables below are the whole trick — everything downstream works on one
canonical shape, and a new export format is a new alias, not new logic.
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .models import InvalidRow, Transaction

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "txn_id": ("txn_id", "transaction_id", "transactionid", "id",
               "payment_id", "transfer_id"),
    "amount": ("amount", "value", "txn_amount", "transaction_amount",
               "gross_amount"),
    "currency": ("currency", "ccy", "currency_code"),
    "status": ("status", "state", "txn_status", "transaction_status"),
    "value_date": ("value_date", "date", "timestamp", "created_at",
                   "transaction_date", "settled_at", "booking_date"),
    "reference": ("reference", "ref", "narration", "description",
                  "external_reference"),
    "counterparty": ("counterparty", "beneficiary", "sender", "receiver",
                     "account_name", "customer"),
}

# Different systems name the same lifecycle differently. Map them onto a
# small canonical set so "SUCCESS" vs "completed" is not a false alarm.
STATUS_ALIASES: dict[str, str] = {
    "success": "settled", "successful": "settled", "completed": "settled",
    "complete": "settled", "settled": "settled", "paid": "settled",
    "approved": "settled", "posted": "settled",
    "pending": "pending", "processing": "pending", "in_progress": "pending",
    "initiated": "pending", "queued": "pending",
    "failed": "failed", "failure": "failed", "declined": "failed",
    "rejected": "failed", "error": "failed",
    "reversed": "reversed", "reversal": "reversed", "refunded": "reversed",
    "chargeback": "reversed",
    "cancelled": "cancelled", "canceled": "cancelled", "void": "cancelled",
}


def _norm_key(key: object) -> str:
    return re.sub(r"[^a-z0-9]", "_", str(key).strip().lower()).strip("_")


def normalize_status(raw: object) -> str:
    value = _norm_key(raw or "")
    return STATUS_ALIASES.get(value, value or "unknown")


def parse_amount(raw: object) -> Decimal:
    """Parse money exactly. Decimal, never float: 0.1 + 0.2 must equal 0.3."""
    if raw is None or str(raw).strip() == "":
        raise ValueError("missing amount")
    text = str(raw).strip().replace(",", "").replace(" ", "")
    # Accounting-style negatives: (1,234.00) means -1234.00
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"unparseable amount: {raw!r}") from exc


def parse_date(raw: object) -> date | None:
    if raw is None or str(raw).strip() == "":
        return None
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:  # ISO timestamps, with or without a trailing Z
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def normalize_record(raw: dict, source: str, row: int) -> Transaction:
    lowered = {_norm_key(k): v for k, v in raw.items()}

    def pick(field: str):
        for alias in FIELD_ALIASES[field]:
            if alias in lowered and str(lowered[alias]).strip() != "":
                return lowered[alias]
        return None

    txn_id = pick("txn_id")
    if txn_id is None:
        raise ValueError("missing transaction id")
    amount = parse_amount(pick("amount"))
    currency = str(pick("currency") or "").strip().upper()
    if not currency:
        raise ValueError("missing currency")
    return Transaction(
        txn_id=str(txn_id).strip(),
        amount=amount,
        currency=currency,
        status=normalize_status(pick("status")),
        value_date=parse_date(pick("value_date")),
        reference=str(pick("reference") or "").strip(),
        counterparty=str(pick("counterparty") or "").strip(),
        source=source,
        row=row,
    )


def _records_from_text(text: str, fmt: str) -> list[dict]:
    if fmt == "csv":
        sample = text[:8192]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        return [dict(r) for r in csv.DictReader(io.StringIO(text), dialect=dialect)]
    if fmt == "ndjson":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    if fmt == "json":
        data = json.loads(text)
        if isinstance(data, dict):
            for key in ("transactions", "records", "data", "items"):
                if isinstance(data.get(key), list):
                    return data[key]
            return [data]
        if isinstance(data, list):
            return data
        raise ValueError("JSON root must be a list or an object holding a list")
    raise ValueError(f"unsupported format: {fmt}")


def detect_format(path: Path, text: str) -> str:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return "csv"
    if suffix in (".ndjson", ".jsonl"):
        return "ndjson"
    if suffix == ".json":
        return "json"
    stripped = text.lstrip()
    if stripped.startswith(("[", "{")):
        # A file of one JSON object per line is NDJSON, not JSON.
        lines = [ln for ln in stripped.splitlines() if ln.strip()]
        if len(lines) > 1 and all(ln.lstrip().startswith("{") for ln in lines[:3]):
            try:
                json.loads(lines[0])
                return "ndjson"
            except json.JSONDecodeError:
                pass
        return "json"
    return "csv"


def read_transactions(
    path: str | Path, source: str, fmt: str = "auto"
) -> tuple[list[Transaction], list[InvalidRow]]:
    """Read one log file. Bad rows are reported, never silently dropped."""
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    resolved = detect_format(p, text) if fmt == "auto" else fmt
    records = _records_from_text(text, resolved)
    transactions: list[Transaction] = []
    invalid: list[InvalidRow] = []
    for index, raw in enumerate(records, start=1):
        if not isinstance(raw, dict):
            invalid.append(InvalidRow(source, index, "record is not an object",
                                      {"value": raw}))
            continue
        try:
            transactions.append(normalize_record(raw, source, index))
        except ValueError as exc:
            invalid.append(InvalidRow(source, index, str(exc),
                                      {str(k): v for k, v in raw.items()}))
    return transactions, invalid
