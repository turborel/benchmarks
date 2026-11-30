#!/bin/bash
# Build the TPC-C schema in one system with HammerDB's TPROC-C driver,
# settle it, keep it. A snapshot already kept is used as it is.
#   load.sh WAREHOUSES
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
W=$1 DS=tpcc$1
need sys_settle
"$LIB/snap.sh" has "$DS" && { log "$SYSTEM $DS: snapshot kept"; exit 0; }
guard
rm -rf "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
OUT=$RUN_DIR/load/$SYSTEM-$DS; mkdir -p "$OUT"
"$LIB/srv.sh" start "$DS"
"$LIB/hdb-tcl.sh" tpcc build "$W" > "$OUT/build.tcl"
t0=$(ts)
(cd "$HAMMERDB" && TMP=$OUT on_clients ./hammerdbcli auto "$OUT/build.tcl") > "$OUT/build.log" 2>&1 || true
rm -f "$OUT"/*.db "$OUT"/*.DB  # HammerDB copies its own databases into TMP
grep -q "SCHEMA COMPLETE" "$OUT/build.log" || { echo "build failed, see $OUT/build.log" >&2; exit 1; }
log "built $SYSTEM W=$W in $(echo "$(ts) - $t0" | bc) s"
sys_settle "$DB" "$OUT/settled.txt" oltp
"$LIB/srv.sh" stop
du -sh "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")" | tee "$OUT/size.txt"
"$LIB/snap.sh" save "$DS"
