#!/bin/bash
# Run the plot pipeline on sample data, with no server. The sysbench and
# TPC-C samples are real smoke results in the raw layout; the analytic ones
# are rebuilt from older smoke tables by the sample adapter olap.py of the
# kits these benchmarks came from. Each case must give its PNG and SVG
# plots. A three-system case (a copy of one system under another name)
# shows the plots take any number of systems, and two rows cases show the
# rows gate passes on expected differences and fails on others.
#   tests/plot-samples.sh SAMPLES_DIR      the folder holding data/smoke2,
#                                          data/kit-smoke and samples/prep
# The scratch tree is BENCH_TEST_DIR (work/test-plots), removed at the end
# unless KEEP=1.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRC=${1:?the folder with data/smoke2, data/kit-smoke and samples/prep}
T=${BENCH_TEST_DIR:-$ROOT/work/test-plots}
PLOT=$ROOT/plot/plot.sh
rm -rf "$T"; mkdir -p "$T"
[ "${KEEP:-0}" = 1 ] || trap 'rm -rf "$T"' EXIT
fails=0
ok() { echo "ok   $*"; }
bad() { echo "FAIL $*"; fails=$((fails + 1)); }
# expect NAME PLOTS PNG...: the step passed and made each plot as PNG and SVG.
expect() {
  local name=$1 dir=$2 f; shift 2
  for f in "$@"; do
    if [ ! -s "$dir/$f.png" ] || [ ! -s "$dir/$f.svg" ]; then bad "$name made no $f.png and $f.svg"; return; fi
  done
  ok "$name ($*)"
}
# run NAME LOG ARGS...: plot.sh with ARGS, its output in LOG.
run() { local name=$1 log=$2; shift 2; if "$PLOT" "$@" > "$log" 2>&1; then return 0; else cat "$log"; bad "$name, plot.sh failed"; return 1; fi; }
rename_pg() { [ -d "$1/pg" ] && mv "$1/pg" "$1/postgresql"; true; }

# sysbench and TPC-C, the real smoke results.
mkdir -p "$T/sb" "$T/tpcc"
cp -r "$SRC/data/smoke2/sysbench/sysbench" "$T/sb/raw"; rename_pg "$T/sb/raw"
cp -r "$SRC/data/smoke2/tpcc/tpcc" "$T/tpcc/raw"; rename_pg "$T/tpcc/raw"
run sysbench "$T/sb.log" sysbench "$T/sb/raw" "$T/sb/plots" --systems "turborel postgresql" --base postgresql \
    --desc "20k rows x 2 tables" --step 1 --host "sample host, 8 server cores" &&
  expect sysbench "$T/sb/plots" relative throughput over-time-oltp_update_index
run tpcc "$T/tpcc.log" tpcc "$T/tpcc/raw" "$T/tpcc/plots" --systems "turborel postgresql" --base postgresql &&
  expect tpcc "$T/tpcc/plots" relative over-time-w10-v8 latency-w10-v8

# The analytic samples, rebuilt in the raw layout, each under its case.
K=$SRC/data/kit-smoke PREP=$SRC/samples/prep
python3 -I "$PREP/olap.py" hammerdb "$K/tpch-postgres/work/plots/tpch-hdb-sf1" "$T/tpch-hammerdb/raw" 1 > /dev/null
rename_pg "$T/tpch-hammerdb/raw"
for x in tpch:tpch-clickhouse/work/plots/tpch1:0:sf1 cb:clickbench-clickhouse/work/plots/cb1000000:-1:rows1000000; do
  IFS=: read -r n p shift case <<<"$x"
  python3 -I "$PREP/olap.py" passes "$K/$p" "$T/$n/tmp" "$shift" > /dev/null
  for s in "$T/$n/tmp"/*/; do mkdir -p "$T/$n/raw/$(basename "$s")/$case"; mv "$s/run1" "$T/$n/raw/$(basename "$s")/$case/"; done
  rm -rf "$T/$n/tmp"
done
# The samples kept no rows, and the rows gate fails a run without them, so
# each query gets the same one-row result on every system.
same_rows() {
  local log r
  find "$1" -name client.log | while read -r log; do
    r=$(dirname "$log"); mkdir -p "$r/rows" "$r/queries"
    # The suite's own runner logs Q NAME pass N, and HammerDB query N completed.
    awk '$1 == "Q" && $4 == 1 {print $2} match($0, /query [0-9]+ completed/) {split(substr($0, RSTART, RLENGTH), w, " "); printf "q%02d\n", w[2]}' "$log" | sort -u | while read -r q; do
      printf 'select count(*) from t\n' > "$r/queries/$q.sql"; printf '99\n' > "$r/rows/$q.p1"
    done
  done
}
same_rows "$T/tpch-hammerdb/raw"; same_rows "$T/tpch/raw"; same_rows "$T/cb/raw"
run tpch-hammerdb "$T/tpch-hammerdb.log" olap "$T/tpch-hammerdb/raw" "$T/tpch-hammerdb/plots" --systems "turborel postgresql" --base postgresql --desc "TPC-H SF1, HammerDB TPROC-H driver" --case 1 &&
  expect tpch-hammerdb "$T/tpch-hammerdb/plots" relative seconds over-time
run tpch "$T/tpch.log" olap "$T/tpch/raw" "$T/tpch/plots" --systems "turborel clickhouse" --base clickhouse --desc "TPC-H SF1" &&
  expect tpch "$T/tpch/plots" relative seconds over-time

# The rows gate. Rows that match, and one difference the expected file
# lists, pass; a difference it does not list fails the plots.
printf '1948194877894919561.61\n' > "$T/cb/raw/turborel/rows1000000/run1/rows/q03.p1"; printf '%s\n' -2657217693603.6587 > "$T/cb/raw/clickhouse/rows1000000/run1/rows/q03.p1"
# ClickHouse's exact check of q03, a sum and a count whose quotient is
# Turborel's mean, as the untimed checks pass writes it.
mkdir -p "$T/cb/raw/clickhouse/rows1000000/run1/checks/rows"
printf '194819487789491956161,100\n' > "$T/cb/raw/clickhouse/rows1000000/run1/checks/rows/q03.p1"
run clickbench "$T/cb.log" olap "$T/cb/raw" "$T/cb/plots" --systems "turborel clickhouse" --base clickhouse --desc "ClickBench, first 1M rows" \
    --expected "$ROOT/benchmarks/clickbench/expected.txt" --host "sample host" &&
  expect clickbench "$T/cb/plots" relative seconds over-time
if grep -q "q03 differs, as expected" "$T/cb/plots/agg/results-compared.txt"; then ok "rows gate allows an expected difference"
else bad "rows gate did not report q03 as expected"; fi
printf '1\n' > "$T/cb/raw/turborel/rows1000000/run1/rows/q01.p1"; printf '2\n' > "$T/cb/raw/clickhouse/rows1000000/run1/rows/q01.p1"
if "$PLOT" olap "$T/cb/raw" "$T/cb/bad" --systems "turborel clickhouse" --base clickhouse --desc ClickBench \
    --expected "$ROOT/benchmarks/clickbench/expected.txt" > "$T/cb-bad.log" 2>&1; then bad "rows gate passed an unexpected difference"
elif grep -q "rows of turborel and clickhouse differ" "$T/cb-bad.log"; then ok "rows gate fails on an unexpected difference"
else cat "$T/cb-bad.log"; bad "rows gate failed for another reason"; fi

# A baseline alone: its own plots, no relative ones.
mkdir -p "$T/base/raw"; cp -r "$T/sb/raw/postgresql" "$T/base/raw/"
run baseline "$T/base.log" sysbench "$T/base/raw" "$T/base/plots" --systems "turborel postgresql" --base postgresql --desc "20k rows x 2 tables" --step 1 &&
  if [ -e "$T/base/plots/relative.png" ]; then bad "baseline made a relative plot"; else expect baseline "$T/base/plots" throughput; fi

# Three systems. A copy of Turborel's results under another name, with its
# own colour and shape, in a systems folder of the scratch tree.
mkdir -p "$T/systems"
for s in "$ROOT"/systems/*/; do mkdir -p "$T/systems/$(basename "$s")"; cp "$s/meta.toml" "$T/systems/$(basename "$s")/"; done
mkdir -p "$T/systems/third"
printf 'display = "Third"\ncolour = "#2E8B57"\nshape = "diamond"\npoint_size = 0.7\n' > "$T/systems/third/meta.toml"
cp -r "$T/sb/raw/turborel" "$T/sb/raw/third"
BENCH_SYSTEMS_DIR=$T/systems run "three systems, sysbench" "$T/sb3.log" sysbench "$T/sb/raw" "$T/sb3" --systems "turborel postgresql third" \
    --base postgresql --desc "20k rows x 2 tables" --step 1 && expect "three systems, sysbench" "$T/sb3" relative throughput
cp -r "$T/tpch/raw/turborel" "$T/tpch/raw/third"
BENCH_SYSTEMS_DIR=$T/systems run "three systems, olap" "$T/tpch3.log" olap "$T/tpch/raw" "$T/tpch3" --systems "turborel clickhouse third" \
    --base clickhouse --desc "TPC-H SF1" && expect "three systems, olap" "$T/tpch3" relative seconds over-time
cp -r "$T/tpcc/raw/turborel" "$T/tpcc/raw/third"
BENCH_SYSTEMS_DIR=$T/systems run "three systems, tpcc" "$T/tpcc3.log" tpcc "$T/tpcc/raw" "$T/tpcc3" --systems "turborel postgresql third" \
    --base postgresql && expect "three systems, tpcc" "$T/tpcc3" relative over-time-w10-v8

# A system without meta.toml fails loudly.
mkdir -p "$T/nometa/raw"; cp -r "$T/sb/raw/turborel" "$T/nometa/raw/ghost"
if "$PLOT" sysbench "$T/nometa/raw" "$T/nometa/plots" --systems "ghost postgresql" --base postgresql --desc x --step 1 > "$T/nometa.log" 2>&1; then
  bad "a system without meta.toml was plotted"
else ok "a system without meta.toml fails"; fi

if [ "$fails" = 0 ]; then echo "all plot checks passed"; else echo "$fails plot checks failed"; exit 1; fi
