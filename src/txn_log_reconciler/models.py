# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
"""Core data model for a normalized transaction record."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Transaction:
    """One transaction after field-alias and value normalization.

    ``source`` is ``"left"`` or ``"right"`` (the two files being compared);
    ``row`` is the 1-based record number inside that file, kept so every
    exception in a report can be traced back to the exact input line.
    """

    txn_id: str
    amount: Decimal
    currency: str
    status: str
    value_date: date | None = None
    reference: str = ""
    counterparty: str = ""
    source: str = ""
    row: int = 0

    def to_dict(self) -> dict:
        return {
            "txn_id": self.txn_id,
            "amount": str(self.amount),
            "currency": self.currency,
            "status": self.status,
            "value_date": self.value_date.isoformat() if self.value_date else None,
            "reference": self.reference,
            "counterparty": self.counterparty,
            "source": self.source,
            "row": self.row,
        }


@dataclass
class InvalidRow:
    source: str
    row: int
    reason: str
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"source": self.source, "row": self.row,
                "reason": self.reason, "raw": self.raw}
