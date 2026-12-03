#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
CGO_ENABLED=0 go build -o "$BENCH_WORK/fsyncer" "$BENCH_CELL_DIR/fsyncer.go"
# Record what pit says about this static program.
mkdir -p "$BENCH_WORK/prep"
BENCH_RUN_DIR="$BENCH_WORK/prep" pit_private --profile fast --nosync skip --check-bin "$BENCH_WORK/fsyncer" > /dev/null || true
cp "$BENCH_WORK/prep/pit/out.txt" "$BENCH_WORK/static-check.txt"
