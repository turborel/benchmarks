#!/bin/bash
# One measured unit. Restore the tables, start the server, read its files
# once, warm up, then one step per thread count, each under the monitors,
# with a checkpoint every half step (lib/ckpt.sh). After each step the
# checkpoints that began in it are counted into its manifest.
#   unit.sh TABLES ROWS WORKLOAD "THREADS" SECONDS WARMUP_SECONDS RUN
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
T=$1 N=$2 WL=$3 THR=$4 SECS=$5 WARM=$6 RUNN=$7 DS=sb${1}x${2}
export MON_CAP=$(( SECS > WARM ? SECS + 300 : WARM + 300 ))
guard
OUT=$RAW/$SYSTEM/$WL/run$RUNN
rm -rf "$OUT"; mkdir -p "$OUT"
"$LIB/clean.sh" > "$OUT/clean.txt" || { cat "$OUT/clean.txt"; exit 1; }
"$LIB/snap.sh" restore "$DS"
# A time-triggered checkpoint every half step, on the systems that have one.
export CKPT_PERIOD=$(( SECS / 2 ))
"$LIB/srv.sh" start "$DS"
prewarm "$DS" "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
SB=(--tables="$T" --table-size="$N")
# A workload that only reads writes no log, so no checkpoint is planned in it.
case "$WL" in oltp_point_select|oltp_read_only|select_random_points|select_random_ranges) WRITES=no;; *) WRITES=yes;; esac
step() { # DIR THREADS SECONDS TIMED(yes|no)
  local pace
  side "$LIB/ckpt.sh" pace $(( $3 / 2 )) & pace=$!
  mon "$1" -- "$BENCH_ROOT/benchmarks/sysbench/sb.sh" "$WL" run "${SB[@]}" --threads="$2" --time="$3" || { kill $pace; echo "$SYSTEM $WL $2 threads: sysbench failed; see $1/client.log" >&2; exit 1; }
  side_stop "the checkpoint pacer of $WL at $2 threads" "$pace"
  grep -q "queries:" "$1/client.log" || { echo "$SYSTEM $WL $2 threads: no sysbench result in $1/client.log" >&2; exit 1; }
  sed -n 's/^epoch_\(start\|end\): *//p' "$1/manifest.txt" | paste -sd' ' | { read -r a b; ckpt_into "$1/manifest.txt" "$a" "$b" "$WL $2 threads" "$([ "$4" = yes ] && echo "$WRITES" || echo no)"; }
}
step "$OUT/warmup" "$SERVER_N" "$WARM" no
for t in $THR; do
  step "$OUT/t$t" "$t" "$SECS" yes
  grep -E "queries:|ignored errors:|reconnects:" "$OUT/t$t/client.log" | sed "s/^ */$SYSTEM $WL $t threads run $RUNN /"
done
"$LIB/srv.sh" stop
