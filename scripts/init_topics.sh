#!/usr/bin/env sh
set -eu

BROKER="${KAFKA:-redpanda:9092}"
RAW_PARTS="${RAW_PARTITIONS:-12}"

echo "Initializing TransactIQ topics on ${BROKER} (RAW_PARTITIONS=${RAW_PARTS})..."

create_topic() {
  name="$1"
  parts="$2"
  rpk topic create "$name" --brokers "$BROKER" --partitions "$parts" --replicas 1 2>/dev/null || \
    echo "Topic ${name} already exists (or check rpk output)."
}

create_topic "txn.raw" "$RAW_PARTS"
create_topic "txn.scored" "$RAW_PARTS"
create_topic "txn.dlq" 3

echo "Current topics:"
rpk topic list --brokers "$BROKER"
