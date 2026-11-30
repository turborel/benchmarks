#!/bin/bash
# One measured analytic run. Start the server on the loaded data, read its
# files once, then a warm-up pass and one timed pass over the queries in one
# session, under the monitors. Each run is its own unit with its own server
# start and warm-up. The data is not changed by the queries, so it is not
# restored when it is still in place. TPC-H's Q11 FRACTION is 0.0001 / SF,
# put in for the data's SF (FRACTION_SF, 0 for a benchmark without it).
#   olap-unit.sh DS CASE RUN
set -euo pipefail
source "$(dirname "$0")/common.sh"
DS=$1 CASE=$2 RUNN=$3
guard
OUT=$RAW/$SYSTEM/$CASE/run$RUNN
rm -rf "$OUT"; mkdir -p "$OUT"
"$LIB/clean.sh" > "$OUT/clean.txt" || { cat "$OUT/clean.txt"; exit 1; }
QD=$OUT/queries; mkdir -p "$QD"
FR=$(awk -v sf="${FRACTION_SF:-0}" 'BEGIN {printf "%.12f", (sf > 0 ? 0.0001 / sf : 0)}')
for f in "$(queries_dir queries)"/q*.sql; do sed "s/@FRACTION@/$FR/g" "$f" > "$QD/$(basename "$f")"; done
NQ=$(find "$QD" -name 'q*.sql' | wc -l)
export MON_CAP=$(( 2 * NQ * 600 + 300 ))
"$LIB/snap.sh" has "$DS" && [ ! -d "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")" ] && "$LIB/snap.sh" restore "$DS"
"$LIB/srv.sh" start "$DS"
prewarm "$DS" "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
# The pass goes on past a query that fails or times out, so the log shows
# them all, and then the unit fails, naming them. So does a pass that stops
# short because the server or the client died.
mon "$OUT" -- "$LIB/pass.sh" "$QD" "$DB" 1 "$OUT/rows" 600 || true
GOT=$(grep -c '^Q ' "$OUT/client.log" || true)
[ "$GOT" -ge $(( 2 * NQ )) ] || { echo "$SYSTEM $CASE run $RUNN: $GOT of $(( 2 * NQ )) queries ran; see $OUT/client.log" >&2; exit 1; }
BAD=$(awk '$1 == "Q" && $5 !~ /^[0-9.]+$/ {print $2 " pass " $4 " " $5}' "$OUT/client.log")
[ -z "$BAD" ] || { echo "$SYSTEM $CASE run $RUNN: queries failed or timed out:" >&2; echo "$BAD" >&2; exit 1; }
awk '$1=="Q" && $4>0 {n++; s+=$5} END {printf "%d timed queries, sum %.2f s\n", n, s}' "$OUT/client.log" | sed "s/^/$SYSTEM $CASE run $RUNN /"
"$LIB/srv.sh" stop
