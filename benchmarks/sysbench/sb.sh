#!/bin/bash
# sysbench with the system's connection options (the adapter's sb_conn),
# and per-second p50, p95, p99 and max latency (sb_pct.lua) on run.
#   sb.sh WORKLOAD prepare|run [sysbench options...]
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
WL=$1 CMD=$2; shift 2
need sb_conn
SHARE=${SYSBENCH_SHARE:-$(dirname "$(dirname "$(readlink -f "$(command -v "$SYSBENCH")")")")/share/sysbench}
mkdir -p "$WORK/sbx"
printf 'dofile("%s/%s.lua")\ndofile("%s/sb_pct.lua")\n' "$SHARE" "$WL" "$BENCH_ROOT/benchmarks/sysbench" > "$WORK/sbx/$WL.lua"
mapfile -t CONN < <(sb_conn)
EXTRA=(); [ "$CMD" = run ] && EXTRA=(--report-interval=1 --percentile=95 --histogram=on)
exec "$SYSBENCH" "${CONN[@]}" "${EXTRA[@]}" "$@" "$WORK/sbx/$WL.lua" "$CMD"
