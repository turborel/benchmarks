#!/bin/bash
# Download ClickBench's hits table (99,997,497 rows, about 75 GB as TSV)
# from the URL in deps.toml, the one ClickBench's own scripts use.
#   get.sh ROWS     0 for the full table, or only the first ROWS rows
# HITS_TSV=FILE uses a copy of the full table already on the machine, or its
# first ROWS rows. The full table is pinned, and must have the row count
# and SHA-256 of deps.toml. The first N rows, which only the smoke plans
# take, are not pinned. They must be N rows, and their SHA-256 goes beside
# them for the manifest, so two runs can be told apart, but no pin says
# which SHA-256 is right.
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
ROWS=$1
read -r URL FULL SHA < <(python3 -I "$BENCH_ROOT/bench" dep clickbench-hits)
D=$WORK/hits$([ "$ROWS" = 0 ] || echo "-$ROWS"); mkdir -p "$D"
[ -n "${HITS_TSV:-}" ] && [ "$ROWS" = 0 ] && [ ! -e "$D/hits.tsv" ] && ln -s "$(readlink -f "$HITS_TSV")" "$D/hits.tsv"
if [ ! -e "$D/hits.tsv" ]; then
  if [ "$ROWS" != 0 ] && [ -n "${HITS_TSV:-}" ]; then
    head -n "$ROWS" "$HITS_TSV" > "$D/hits.tsv.part"
  elif [ "$ROWS" != 0 ]; then
    curl -sS --fail "$URL" | gzip -dc 2>/dev/null | head -n "$ROWS" > "$D/hits.tsv.part" || true
  else
    curl -sS --fail -o "$D/hits.tsv.gz" "$URL"
    gzip -dc "$D/hits.tsv.gz" > "$D/hits.tsv.part"; rm -f "$D/hits.tsv.gz"
  fi
  mv "$D/hits.tsv.part" "$D/hits.tsv"
fi
if [ ! -f "$D/checked" ]; then
  n=$(wc -l < "$D/hits.tsv")
  if [ "$ROWS" != 0 ]; then
    [ "$n" = "$ROWS" ] || { echo "hits.tsv has $n rows, not $ROWS" >&2; exit 1; }
    sha256sum < "$D/hits.tsv" | cut -d' ' -f1 > "$D/sha256"
  else
    [ "$n" = "$FULL" ] || { echo "hits.tsv has $n rows, not $FULL" >&2; exit 1; }
    h=$(sha256sum < "$D/hits.tsv" | cut -d' ' -f1)
    [ "$h" = "$SHA" ] || { echo "hits.tsv has SHA-256 $h, not $SHA as deps.toml pins" >&2; exit 1; }
    echo "$h" > "$D/sha256"
  fi
  echo "$n rows" > "$D/checked"
fi
cat "$D/checked"
