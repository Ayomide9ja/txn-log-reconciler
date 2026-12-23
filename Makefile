# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
.PHONY: test demo docker

test:
	python3 -m pytest tests/ -q

demo:
	PYTHONPATH=src python3 -m txn_log_reconciler \
		examples/ledger.csv examples/settlement.json \
		--out /tmp/report.json --exceptions /tmp/exceptions.csv \
		--summary /tmp/summary.md; \
	echo "exit code: $$? (1 expected: examples contain discrepancies)"; \
	cat /tmp/summary.md

docker:
	docker build -t txn-log-reconciler .
