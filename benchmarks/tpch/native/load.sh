#!/bin/bash
# Load TPC-H scale factor SF into one system, wait until it settles, keep
# it. The system's DDL (sql/SYSTEM-ddl.sql) makes the tables, one importer
# per .tbl chunk runs at once, each table's row count must match the files,
# then Q15's view, and the adapter's sys_settle. A snapshot already kept is
# used as it is.
#   load.sh SF
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
SF=$1 DS=tpch$1 TBL=$WORK/tpch/sf$1
need sys_create_db sys_exec_file sys_import sys_count sys_settle
"$LIB/snap.sh" has "$DS" && { log "$SYSTEM $DS: snapshot kept"; exit 0; }
[ -f "$TBL/done" ] || die "no generated data in $TBL; the gen unit makes it"
DDL=$(bench_file "sql/$SYSTEM-ddl.sql"); VIEW=$(bench_file "sql/$SYSTEM-view.sql")
guard
rm -rf "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
OUT=$RUN_DIR/load/$SYSTEM-$DS; mkdir -p "$OUT"
"$LIB/srv.sh" start "$DS"
t0=$(ts)
{
  sys_create_db "$DB"; sys_exec_file "$DB" "$DDL"
  for t in region nation supplier customer part partsupp orders lineitem; do t1=$(ts); J=()
    for f in "$TBL/$t.tbl" "$TBL/$t.tbl".*; do
      [ -f "$f" ] || continue
      sed 's/|$//' "$f" | on_clients "$LIB/import.sh" "$DB" "$t" '|' 100000 & J+=($!)
    done; waitall "${J[@]}"
    n=$(sys_count "$DB" "$t"); want=$(cat "$TBL/$t.tbl"* | wc -l)
    [ "$n" = "$want" ] || { echo "$t has $n rows, the files $want" >&2; exit 1; }
    echo "LOAD $t $(echo "$(ts) - $t1" | bc) s rows=$n"
  done
  sys_exec_file "$DB" "$VIEW"
  sys_settle "$DB" "$OUT/settled.txt" olap; cat "$OUT/settled.txt"
  echo "LOADED AND SETTLED in $(echo "$(ts) - $t0" | bc) s"
} 2>&1 | tee "$OUT/load.log"
"$LIB/srv.sh" stop
sync; du -sh "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")" | tee "$OUT/size.txt"
"$LIB/snap.sh" save "$DS"
