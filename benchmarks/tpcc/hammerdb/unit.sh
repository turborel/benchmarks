#!/bin/bash
# One measured TPC-C unit through HammerDB's TPROC-C driver. Restore the
# schema, start the server, bring its files into the cache (or drop the
# caches when the data is larger than memory), then HammerDB's timed driver
# under the monitors, with its time profile, the NOPM sampler (nopm.sh) and
# a checkpoint every half timed window (lib/ckpt.sh). After the run the
# checkpoints that began in the timed window are counted, the virtual users'
# errors are counted, and the TPC-C consistency conditions are checked. A
# failed condition fails the unit.
#   unit.sh WAREHOUSES VUS RAMPUP_MIN DURATION_MIN RUN ALLWAREHOUSE
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
W=$1 V=$2 R=$3 M=$4 RUNN=$5 ALL=$6 DS=tpcc$1 B=$BENCH_ROOT/benchmarks/tpcc
export MON_CAP=$(( (R + M) * 60 + 900 ))
need sys_rows_file
guard
OUT=$RAW/$SYSTEM/w$W-v$V/run$RUNN
rm -rf "$OUT"; mkdir -p "$OUT"
"$LIB/clean.sh" > "$OUT/clean.txt" || { cat "$OUT/clean.txt"; exit 1; }
"$LIB/snap.sh" restore "$DS"
# A time-triggered checkpoint every half timed window, on the systems that have one.
export CKPT_PERIOD=$(( M * 60 / 2 ))
"$LIB/srv.sh" start "$DS"
prewarm "$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS")"
"$LIB/hdb-tcl.sh" tpcc run "$W" "$V" "$R" "$M" "$ALL" > "$OUT/run.tcl"
side "$B/hammerdb/nopm.sh" > "$OUT/nopm.log" 2>&1 & NP=$!
side "$LIB/ckpt.sh" pace $(( M * 60 / 2 )) & CK=$!
cd "$HAMMERDB"
# hammerdbcli auto exits 1 even after a good run, so success is its result line.
TMP=$OUT mon "$OUT" -- ./hammerdbcli auto "$OUT/run.tcl" || true
kill $NP $CK; wait $NP $CK 2>/dev/null || true
printf 'rampup_min:  %s\nduration_min: %s\n' "$R" "$M" >> "$OUT/manifest.txt"
rm -f "$OUT"/*.db  # HammerDB copies its own databases into TMP
grep -q "TEST RESULT" "$OUT/client.log" || { echo "$SYSTEM w$W v$V run$RUNN: HammerDB gave no result; see $OUT/client.log" >&2; exit 1; }
# The timed window is the last DURATION_MIN minutes before HammerDB's
# "Test complete". It ends near epoch_end less the time profile's gathering,
# so the window is taken from the NOPM samples, by the ramp-up after the first.
A=$(awk 'NR == 1 {print $1}' "$OUT/nopm.log")
WA=$(echo "$A + $R * 60" | bc); WB=$(echo "$WA + $M * 60" | bc)
ckpt_into "$OUT/manifest.txt" "$WA" "$WB" "w$W v$V run$RUNN"
echo "vu_errors:   $(grep -ciE '^Vuser [0-9]+:.*(error|failed)' "$OUT/client.log" || true)" >> "$OUT/manifest.txt"
sys_rows_file "$DB" "$B/consistency.sql" > "$OUT/consistency.raw" 2>&1 || true
awk -F'|' 'NF >= 2 {gsub(/^ +| +$/, "", $1); gsub(/ /, "", $2); n++; if ($2 != "0") bad = bad $1 " = " $2 "; "} END {
  if (n != 4) print "consistency: FAILED, " n " of 4 conditions checked"
  else if (bad != "") print "consistency: FAILED " bad
  else print "consistency: ok" }' "$OUT/consistency.raw" > "$OUT/consistency.txt"
grep -q "consistency: ok" "$OUT/consistency.txt" || { echo "$SYSTEM w$W v$V run$RUNN: $(cat "$OUT/consistency.txt"); see $OUT/consistency.raw" >&2; exit 1; }
grep -E "TEST RESULT" "$OUT/client.log" | tail -1 | sed "s/^/$SYSTEM w$W v$V run$RUNN /"
grep -E "^(checkpoints|vu_errors)" "$OUT/manifest.txt" | sed "s/^/$SYSTEM w$W v$V run$RUNN /"
"$LIB/srv.sh" stop
