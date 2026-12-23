# Reconciliation rules

How `txn-reconcile` decides that two records are the same money
movement — and what it does when it cannot. Written by Ayomide
Olaniran Timothy ([@Ayomide9ja](https://github.com/Ayomide9ja)).

## 1. Normalization comes first

Before any comparison, each record is mapped onto one canonical shape:

- **Field aliases** — `txn_id` / `transactionId` / `payment_id` are the
  same field; so are `amount` / `value`, `currency` / `ccy`,
  `status` / `state`, and the various date and reference spellings.
  The full tables live in `src/txn_log_reconciler/readers.py`.
- **Status aliases** — `SUCCESS`, `completed`, `paid` and `posted` all
  normalize to `settled`; `processing` to `pending`; `declined` to
  `failed`; `refunded` to `reversed`. An unrecognized status passes
  through lowercased, so it still compares honestly.
- **Money is `Decimal`**, parsed from the original string. Thousands
  separators and accounting negatives `(1,234.00)` are accepted.
  Floating point is never involved.
- **Dates** accept ISO dates/timestamps and common `DD/MM/YYYY`-style
  formats. An unparseable date becomes `None` (the record can still
  match by id; it just ranks last in fallback matching).

A row with no id, no amount, no currency or an unparseable amount is
an `invalid_row` exception carrying its row number. It is never
silently dropped — dropped rows make totals lie.

## 2. Duplicates are flagged, never matched

If the same `txn_id` appears twice in one file, the first occurrence
is eligible to match and every later one is reported as
`duplicate_in_left` / `duplicate_in_right`. A duplicated id usually
means a double-posting or a re-exported file; either way a human
should see it, and matching it would paper over it.

## 3. Pass 1 — exact id match

Records with the same `txn_id` on both sides are paired and compared
in this order (first difference wins the category):

1. currency differs → `currency_mismatch`
2. amounts differ by more than `--tolerance` → `amount_mismatch`
3. normalized statuses differ → `status_mismatch`
4. otherwise → `matched`

The tolerance exists for rounding and small fee deductions. Set it to
`0` for a strict comparison, or to your known fee when reconciling
gross against net — but know that a wide tolerance hides real
shortfalls, so keep it as tight as your process allows.

## 4. Pass 2 — fallback match

Whatever is left gets one more chance, because the two systems
sometimes mint different ids for the same movement. A fallback pair
must satisfy **all** of:

- same currency;
- amounts within `--tolerance`;
- value dates within `--date-window-days` (default 2), when both
  records have dates;
- a shared signal: equal normalized `reference` **or** equal
  normalized `counterparty`.

Amount alone is deliberately not enough — unrelated payments of the
same round amount are common, and a wrong match is worse than a
reported exception. Candidates are chosen greedily, closest date
first, and each right-side record can be claimed once. Fallback pairs
still go through the currency/amount/status comparison and are
labelled `match_type: "fallback"` in the report. `--no-fallback`
disables the pass entirely.

## 5. What remains is missing

Unmatched left records are `missing_in_right`; unmatched right
records are `missing_in_left`. In a ledger-vs-settlement run those
read as "recorded but never settled" and "settled but never
recorded" — the two lists an operations team actually works from.

## 6. Exit codes and scheduling

| Exit | Meaning |
|---:|---|
| 0 | Clean — everything reconciled |
| 1 | Discrepancies found (suppress with `--no-fail`) |
| 2 | Could not run — missing/unparseable input, bad arguments |

Schedule it after settlement, alert on exit 1, attach
`exceptions.csv`. Output ordering is deterministic (category, then
id), so tonight's report diffs cleanly against last night's.
