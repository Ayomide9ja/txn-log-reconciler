# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
import json
from pathlib import Path

from txn_log_reconciler.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_example_files_produce_expected_story(tmp_path):
    out = tmp_path / "report.json"
    exceptions = tmp_path / "exceptions.csv"
    summary = tmp_path / "summary.md"
    code = main([str(EXAMPLES / "ledger.csv"),
                 str(EXAMPLES / "settlement.json"),
                 "--out", str(out), "--exceptions", str(exceptions),
                 "--summary", str(summary)])
    assert code == 1  # discrepancies exist, so CI/cron would notice
    counts = json.loads(out.read_text())["summary"]["counts"]
    assert counts["matched"] == 4           # 1001, 1003, 1005 (fallback), 1007
    assert counts["amount_mismatch"] == 1   # 1002 settled 50.00 short
    assert counts["status_mismatch"] == 1   # 1004 pending vs settled
    assert counts["missing_in_right"] == 1  # 1006 never settled
    assert counts["missing_in_left"] == 1   # TXN-2001 unknown to the ledger
    assert counts["duplicate_in_left"] == 1  # 1007 posted twice
    assert "amount_mismatch" in exceptions.read_text()
    assert "matched" not in exceptions.read_text().splitlines()[1]
    assert "Reconciliation summary" in summary.read_text()


def test_clean_files_exit_zero(tmp_path):
    left = tmp_path / "l.csv"
    right = tmp_path / "r.csv"
    body = "txn_id,amount,currency,status\nT1,10.00,NGN,completed\n"
    left.write_text(body)
    right.write_text(body)
    assert main([str(left), str(right), "--no-fail"]) == 0
    assert main([str(left), str(right)]) == 0


def test_missing_file_exits_two(tmp_path):
    assert main([str(tmp_path / "nope.csv"),
                 str(tmp_path / "also-nope.csv")]) == 2
