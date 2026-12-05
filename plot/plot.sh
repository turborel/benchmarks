#!/bin/bash
# Make every plot and table of one case of a run from its raw results.
#   plot/plot.sh KIND RAW PLOTS --systems "A B ..." --base BASE [--desc TEXT] [--case CASE]
#                [--step S] [--expected FILE] [--host LABEL] [--versions LABEL]
#                [--adapters "A=SYSTEM B=SYSTEM ..."]
# KIND is sysbench, tpcc or olap. RAW holds one directory per system,
# named by the label the run gives it, and the systems are given in the
# order of the legends and tables. --adapters names the adapter of each
# label that is not an adapter's own name, as when a plan measures two
# versions of one system. BASE is the system the relative plots divide by,
# drawn as the dashed line at 1.00. DESC describes the data for sysbench
# ("10M rows x 8 tables") and names the benchmark for olap ("TPC-H SF100").
# CASE picks RAW/<system>/CASE for olap (sf10, or 10 for sf10); with one
# case only it may be left out. STEP is the step of the sysbench over-time
# plot (10 s), for short trial runs. FILE lists the differences of rows
# expected between two systems. LABEL is a one-line label of the machine,
# drawn small on each plot and kept with the tables, and so is the label
# --versions gives, of the systems and tools the run measured with.
#
# Each raw run directory (one holding manifest.txt, under a runN directory)
# is extracted to PLOTS/data, the tables go to PLOTS/agg, and the figures
# to PLOTS as NAME.png and NAME.svg, each with its caption in
# NAME.caption.txt, drawn by plot/figures.py in the look of plot/figstyle.py
# with python3 and matplotlib. For olap the rows of each system are
# compared with the base's first, and any difference the expected file
# does not list stops the plots, removes PLOTS/agg and leaves the
# comparison as PLOTS/results-compared.txt, with status 3. Any other
# failure ends this script with status 1 and names its cause. Without the base's results, or with the base's
# alone (a baseline), each system's own plots are made and the relative
# plots and the rows comparison are left out, which is said and is not a
# failure.
set -euo pipefail
die() { echo "plot.sh: $*" >&2; exit 1; }
usage() { sed -n 2,4p "$0" >&2; exit 2; }
[ $# -ge 3 ] || usage
KIND=$1 RESULTS=$2 PLOTS=$3; shift 3
SYSTEMS='' BASE='' DESC='' CASE='' STEP=10 EXPECTED='' HOST='' VERSIONS='' ADAPTERS=''
while [ $# -gt 0 ]; do
  [ $# -ge 2 ] || die "$1 needs a value"
  case "$1" in
  --systems) SYSTEMS=$2;; --base) BASE=$2;; --desc) DESC=$2;; --case) CASE=$2;;
  --step) STEP=$2;; --expected) EXPECTED=$2;; --host) HOST=$2;; --versions) VERSIONS=$2;; --adapters) ADAPTERS=$2;;
  *) die "unknown option $1";;
  esac
  shift 2
done
P=$(cd "$(dirname "$0")" && pwd)
command -v python3 >/dev/null || die "missing python3"
python3 -I -c 'import matplotlib' 2>/dev/null || die "missing matplotlib for python3 (the python3-matplotlib package)"
[ -d "$RESULTS" ] || die "no results directory $RESULTS"
[ -n "$SYSTEMS" ] || die "--systems is needed"
[ -n "$BASE" ] || die "--base is needed"
[[ " $SYSTEMS " == *" $BASE "* ]] || die "the base $BASE is not among the systems $SYSTEMS"
[[ "$STEP" =~ ^[1-9][0-9]*$ ]] || die "--step must be a whole number of seconds, not $STEP"
[ -z "$EXPECTED" ] || [ -f "$EXPECTED" ] || die "no expected file $EXPECTED"
case "$KIND" in
sysbench) [ -n "$DESC" ] || die "sysbench needs --desc, a description of the data, like \"10M rows x 8 tables\"";;
tpcc) ;;
olap)
  [ -n "$DESC" ] || die "olap needs --desc, the benchmark's name, like \"TPC-H SF100\""
  [ -z "$CASE" ] || [[ $CASE == sf* ]] || [[ ! $CASE =~ ^[0-9]+$ ]] || CASE=sf$CASE
  if [ -z "$CASE" ]; then
    mapfile -t CS < <(find "$RESULTS"/*/ -mindepth 1 -maxdepth 1 -type d ! -name 'run[0-9]*' -printf '%f\n' 2>/dev/null | sort -u)
    [ ${#CS[@]} -le 1 ] || die "several cases under $RESULTS (${CS[*]}); name one with --case"
    CASE=${CS[0]:-}
  fi;;
*) die "unknown kind $KIND, want sysbench, tpcc or olap";;
esac
mkdir -p "$PLOTS"
PLOTS=$(cd "$PLOTS" && pwd)
rm -rf "$PLOTS/data" "$PLOTS/agg"
rm -f "$PLOTS"/*.png "$PLOTS"/*.svg "$PLOTS"/*.caption.txt

# Extract every raw run directory. For olap only the case's runs count,
# and the check pass beside them holds rows, not timings.
for x in "$RESULTS"/*/; do
  x=$(basename "$x")
  [[ " $SYSTEMS " == *" $x "* ]] || die "results of $x under $RESULTS, which is not among the systems $SYSTEMS"
done
n=0 HAVE=
for s in $SYSTEMS; do
  top=$RESULTS/$s${CASE:+/$CASE}
  [ -d "$top" ] || { echo "plot.sh: no results for $s in $top"; continue; }
  HAVE="$HAVE $s"
  while IFS= read -r m; do
    d=$(dirname "$m"); rel=${d#"$RESULTS"/}
    [[ /$rel/ =~ /run[0-9]+/ ]] || continue
    python3 -I "$P/extract.py" "$KIND" "$d" "$PLOTS/data/$rel" || die "extract.py failed on $d"
    n=$((n + 1))
  done < <(find "$top" -name manifest.txt | sort)
done
[ $n -gt 0 ] || die "no run directories with manifest.txt under $RESULTS"
read -ra _have <<<"$HAVE"; HAVE="${_have[*]}"
REL=0
if [[ " $HAVE " == *" $BASE "* ]]; then for s in $HAVE; do [ "$s" = "$BASE" ] || REL=1; done; fi
[ "$REL" = 1 ] || echo "plot.sh: only $HAVE has results, so the relative plots and the rows comparison are left out"

AGG=(--systems "$SYSTEMS" --base "$BASE" --host "$HOST" --versions "$VERSIONS" --adapters "$ADAPTERS")
# The adapter of a label, for the expected differences, which name systems.
adapter() { local x; for x in $ADAPTERS; do [ "${x%%=*}" = "$1" ] && { echo "${x#*=}"; return; }; done; echo "$1"; }
case "$KIND" in
sysbench) python3 -I "$P/aggregate.py" sysbench "$PLOTS/data" "$PLOTS/agg" "${AGG[@]}" --step "$STEP" || die "aggregate.py failed; see above";;
tpcc) python3 -I "$P/aggregate.py" tpcc "$PLOTS/data" "$PLOTS/agg" "${AGG[@]}" || die "aggregate.py failed; see above";;
olap)
  python3 -I "$P/aggregate.py" olap "$PLOTS/data" "$PLOTS/agg" "${AGG[@]}" || die "aggregate.py failed; see above"
  # The rows gate, each system against the base. The query texts let
  # compare.py judge a reorder.
  : > "$PLOTS/agg/results-compared.txt"
  if [ "$REL" != 1 ]; then
    echo "no system beside the base has results, so no rows were compared" > "$PLOTS/agg/results-compared.txt"
  else
    for s in $HAVE; do
      [ "$s" != "$BASE" ] || continue
      a=$RESULTS/$s${CASE:+/$CASE} b=$RESULTS/$BASE${CASE:+/$CASE}
      # A run that kept no rows cannot be checked, so it fails.
      for d in "$a" "$b"; do
        [ -n "$(find "$d" -type d -name rows -print -quit)" ] || die "no rows directories under $d, so the rows of $s and $BASE cannot be compared"
      done
      set +e
      python3 -I "$P/compare.py" "$a" "$b" --names "$s" "$BASE" --systems "$(adapter "$s")" "$(adapter "$BASE")" \
        ${EXPECTED:+--expected "$EXPECTED"} ${CASE:+--case "$CASE"} \
        >> "$PLOTS/agg/results-compared.txt"
      rc=$?; set -e
      tail -1 "$PLOTS/agg/results-compared.txt" | sed "s/^/$s against $BASE, /"
      # Rows that differ leave no tables or plots to report, only the
      # comparison, and exit 3, which the runner records as the rows check.
      if [ $rc -ne 0 ]; then
        mv "$PLOTS/agg/results-compared.txt" "$PLOTS/results-compared.txt"; rm -rf "$PLOTS/agg"
        echo "plot.sh: the rows of $s and $BASE differ; see $PLOTS/results-compared.txt" >&2; exit 3
      fi
    done
  fi;;
esac

# The figures, as PNG and SVG with a caption file each (plot/figures.py).
# A matplotlib warning, a panel with nothing drawn or no figures at all
# fail the step as an error does.
log=$PLOTS/agg/figures.log
python3 -I "$P/figures.py" "$KIND" "$PLOTS/agg" "$PLOTS" ${DESC:+--desc "$DESC"} > "$log" 2>&1 \
  || { cat "$log" >&2; die "figures.py failed making the figures"; }
if grep -qi 'warning' "$log"; then cat "$log" >&2; die "figures.py warned making the figures"; fi
grep -v '^figures.py: made ' "$log" | sed 's/^/plot.sh: /' || true
for term in png svg; do
  ls "$PLOTS"/*."$term" >/dev/null 2>&1 || die "figures.py made no $term figures"
done
if [ -s "$PLOTS/agg/flags.tsv" ] && [ "$(grep -vc '^#' "$PLOTS/agg/flags.tsv")" -gt 0 ]; then
  echo "flags, for the report: $(grep -vc '^#' "$PLOTS/agg/flags.tsv") in $PLOTS/agg/flags.tsv"
fi
echo "plots in $PLOTS"
