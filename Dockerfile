# txn-log-reconciler — by Ayomide Olaniran Timothy (@Ayomide9ja)
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && useradd --create-home reconciler
USER reconciler

# Mount the logs to compare and pass their paths, e.g.
#   docker run --rm -v "$PWD/examples:/data" txn-log-reconciler \
#     /data/ledger.csv /data/settlement.json
ENTRYPOINT ["txn-reconcile"]
CMD ["--help"]
