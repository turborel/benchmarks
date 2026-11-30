#!/bin/bash
# Load the sysbench tables into one system and keep them as a snapshot. A
# snapshot already kept is used as it is.
#   load.sh TABLES ROWS
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
T=$1 N=$2 DS=sb${1}x${2}
need sb_init sys_settle
"$LIB/snap.sh" has "$DS" && { log "$SYSTEM $DS: snapshot kept"; exit 0; }
guard
rm -rf "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
OUT=$RUN_DIR/load/$SYSTEM-$DS; mkdir -p "$OUT"
"$LIB/srv.sh" start "$DS"
sb_init
t0=$(ts)
on_clients "$BENCH_ROOT/benchmarks/sysbench/sb.sh" oltp_read_write prepare --tables="$T" --table-size="$N" --threads="$SERVER_N" > "$OUT/prepare.log" 2>&1
sys_settle "$DB" "$OUT/settled.txt" oltp
log "prepared $SYSTEM $DS in $(echo "$(ts) - $t0" | bc) s"
"$LIB/srv.sh" stop
du -sh "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")" | tee "$OUT/size.txt"
"$LIB/snap.sh" save "$DS"
