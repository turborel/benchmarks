#!/bin/bash
# The result check. The 22 texts of the system's own HammerDB driver, read
# from the pinned fork (HAMMERDB_SRC, else HAMMERDB) by hdbsql.py, with
# TPC-H's validation parameters, once on one system, keeping the rows for
# plot/compare.py. Q15 runs the driver's three statements in order, the
# view made, read and dropped. Not timed, and run after the timed units so
# it does not warm them.
#   check.sh SF
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
SF=$1 DS=hdbh$1
need hdb_driver
guard
OUT=$RAW/$SYSTEM/sf$SF/check
rm -rf "$OUT"; mkdir -p "$OUT/rows"
python3 -I "$BENCH_ROOT/benchmarks/tpch/hammerdb/hdbsql.py" check "${HAMMERDB_SRC:-$HAMMERDB}/$(hdb_driver)" "$SF" "$OUT/queries"
"$LIB/snap.sh" restore "$DS"
"$LIB/srv.sh" start "$DS"
on_clients "$LIB/rows.sh" "$OUT/queries" "$DB" "$OUT/rows" 3600 > "$OUT/client.log" 2>&1 || echo "the rows runner failed" >> "$OUT/client.log"
if [ "$(find "$OUT/rows" -maxdepth 1 -type f | wc -l)" != 22 ] || grep -qiE "failed|error" "$OUT/client.log"; then
  echo "$SYSTEM sf$SF check: see $OUT/client.log" >&2; exit 1
fi
log "$SYSTEM sf$SF result check done"
"$LIB/srv.sh" stop
