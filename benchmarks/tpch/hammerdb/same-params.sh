#!/bin/bash
# After every system's timed runs at scale factor SF, fail unless each set
# drew the same parameters on every system (benchmarks/tpch/hammerdb/hdbsql.py).
#   same-params.sh SF
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
mkdir -p "$RUN_DIR/checks"
python3 -I "$BENCH_ROOT/benchmarks/tpch/hammerdb/hdbsql.py" same "$RAW" "$1" | tee "$RUN_DIR/checks/params-sf$1.txt"
