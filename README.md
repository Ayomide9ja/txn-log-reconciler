# txn-log-reconciler

Reconcile two transaction logs — an internal ledger against a payment
processor's settlement file, say — and get back every discrepancy,
classified: amount mismatches, status mismatches, records missing on
either side, duplicates, and rows too broken to parse. CSV, JSON and
NDJSON in; JSON report, exceptions CSV and Markdown summary out.
Standard library only, exact `Decimal` money maths, exit codes that
drop straight into cron or CI.

I'm Ayomide Olaniran Timothy ([@Ayomide9ja](https://github.com/Ayomide9ja)),
an AWS Cloud / DevOps engineer with a background in financial
operations. Reconciliation is where those two worlds meet: the money
side needs an answer it can trust to the kobo, and the engineering
side needs it automated, scheduled and loud when something is off.
This is the small, honest version of that job — no database, no
framework, just files in and a report a human can act on. It sits
alongside my [cloudwatch-incident-automation](https://github.com/Ayomide9ja/cloudwatch-incident-automation)
and [terraform-cicd-github-actions](https://github.com/Ayomide9ja/terraform-cicd-github-actions)
projects: automate the check, alert on the exception, keep the audit
trail.

## How it works

```mermaid
flowchart LR
    L["Left log<br/>ledger.csv"] --> N["Normalize<br/>field aliases · status aliases<br/>Decimal amounts · dates"]
    R["Right log<br/>settlement.json"] --> N
    N --> D{"Duplicate ids<br/>inside one file?"}
    D -->|flagged, first wins| M["Pass 1: exact id match<br/>compare amount / currency / status"]
    M --> F["Pass 2: fallback match<br/>amount + currency + date window<br/>+ shared reference/counterparty"]
    F --> O["Reports<br/>JSON · exceptions CSV · Markdown"]
    O --> E{"Discrepancies?"}
    E -->|yes| X["exit 1 — cron/CI notices"]
    E -->|no| Y["exit 0 — clean"]
```

The two systems being compared never agree on column names or status
words (`txn_id` vs `transactionId`, `completed` vs `SUCCESS`), so
normalization is a first-class step, driven by alias tables in
[`readers.py`](src/txn_log_reconciler/readers.py). A new export format
is a new alias, not new logic. Matching rules, categories and the
reasoning behind the fallback pass are in
[docs/reconciliation-rules.md](docs/reconciliation-rules.md).

## Quick start

```bash
git clone https://github.com/Ayomide9ja/txn-log-reconciler.git
cd txn-log-reconciler
pip install .            # or just use PYTHONPATH=src, zero dependencies

txn-reconcile examples/ledger.csv examples/settlement.json \
  --out report.json --exceptions exceptions.csv --summary summary.md
echo "exit code: $?"     # 1 — the examples contain planted discrepancies
```

The example files tell a small story: one settlement 50.00 short
(fee or error?), one transaction still `pending` internally but
settled at the processor, one that never settled, one the ledger has
never seen, one posted twice, and one whose processor id differs from
the ledger id but matches on reference, amount and date window.

With Docker:

```bash
docker build -t txn-log-reconciler .
docker run --rm -v "$PWD/examples:/data" txn-log-reconciler \
  /data/ledger.csv /data/settlement.json --summary /data/summary.md
```

## Options

| Flag | Default | Meaning |
|---|---|---|
| `--tolerance` | `0.01` | Amount difference still counted as a match (rounding/fees) |
| `--date-window-days` | `2` | How far apart value dates may be in fallback matching |
| `--no-fallback` | off | Match on transaction id only |
| `--left-format` / `--right-format` | `auto` | Force `csv`, `json` or `ndjson` |
| `--out` / `--exceptions` / `--summary` | stdout JSON | Report destinations |
| `--no-fail` | off | Exit 0 even when discrepancies are found |

Exit codes: **0** clean, **1** discrepancies found, **2** could not
run (missing file, bad tolerance, unparseable input). That contract is
what makes it safe to schedule: run it nightly after settlement, page
a human only on exit 1, and attach `exceptions.csv` to the ticket.

## Report categories

| Category | Meaning |
|---|---|
| `matched` | Same transaction both sides; amount, currency, status agree |
| `amount_mismatch` | Matched id, amounts differ by more than the tolerance |
| `currency_mismatch` | Matched id, different currencies |
| `status_mismatch` | Matched id, normalized statuses differ |
| `missing_in_right` | In the left log, no counterpart on the right |
| `missing_in_left` | In the right log, no counterpart on the left |
| `duplicate_in_left` / `duplicate_in_right` | Same id twice in one file (possible double-posting) |
| `invalid_row` | Row could not be parsed — reported with its row number, never dropped silently |

Every result carries both source records with their original row
numbers, so an exception can be traced back to the exact line in each
export. Fallback matches are labelled `match_type: "fallback"` so they
get a human eyeball rather than blind trust.

## Design decisions

- **`Decimal` everywhere, never `float`.** `0.1 + 0.2 != 0.3` in
  floating point; in reconciliation that is a false discrepancy
  generator. Amounts parse from strings, including thousands
  separators and accounting-style `(1,234.00)` negatives.
- **Bad rows are data, not crashes.** An unparseable row becomes an
  `invalid_row` exception with its row number. Silently dropping it
  would make the totals lie.
- **Duplicates never match.** Only the first occurrence of an id is
  eligible; the rest are flagged. Matching a duplicated id would hide
  exactly the double-posting reconciliation exists to find.
- **Fallback matching is conservative.** Same currency, amount within
  tolerance, dates inside the window, *and* a shared reference or
  counterparty signal — amount alone is never enough, because two
  unrelated 100.00 payments are common. `--no-fallback` turns it off.
- **Deterministic output.** Results are sorted by category then id;
  the same inputs always produce byte-identical reports, so diffs
  between nightly runs mean something.
- **No real data.** Examples are synthetic; the tool reads files you
  give it and stores nothing.

## Repository layout

```
src/txn_log_reconciler/
  readers.py     # CSV/JSON/NDJSON + alias normalization
  reconcile.py   # two-pass matching engine and Report
  report.py      # JSON / exceptions CSV / Markdown renderers
  cli.py         # txn-reconcile entry point, exit-code contract
  models.py      # normalized Transaction record
examples/        # synthetic ledger.csv + settlement.json with planted issues
tests/           # pytest: readers, engine, CLI end-to-end on the examples
docs/reconciliation-rules.md
Dockerfile       # python:3.12-slim, non-root, entrypoint = the CLI
```

## Development

```bash
make test        # pytest
make demo        # run the examples, write reports to /tmp
make docker      # build the image
```

## Author

Ayomide Olaniran Timothy — AWS Cloud / DevOps engineer
([@Ayomide9ja](https://github.com/Ayomide9ja)). Corrections and
questions welcome; if your export format is not recognized, the alias
tables in `readers.py` are the place to look first.

## License

MIT — see [LICENSE](LICENSE).
