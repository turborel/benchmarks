#!/bin/bash
# Build dbgen (the TPC's generator, from the tpch-kit pin in deps.toml) and
# generate scale factor SF into work/tpch/sfSF, in one chunk per client
# core. The TPC sizes the data at about 1 GB a scale factor. The data's
# checksum goes to SHA256 beside the files, for the manifest. It is the
# SHA-256 of each table's SHA-256, the table's chunks read in order, so it
# does not depend on how many chunks made it. The hammerdb driver loads the
# same files.
#   gen.sh SF
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
SF=$1 OUT=$WORK/tpch/sf$1 K=$WORK/tpch-kit
read -r REPO COMMIT < <(python3 -I "$BENCH_ROOT/bench" dep tpch-kit)
PIN=$(python3 -I "$BENCH_ROOT/bench" dep tpch-data "sf$SF") || die "deps.toml pins no checksum for SF $SF"
# The data's checksum must be the pin, for data made now or before.
check_sum() {
  local h
  h=$(awk '{print $2}' "$OUT/SHA256")
  [ "$h" = "$PIN" ] || die "SF $SF data has checksum $h, deps.toml pins $PIN"
}
[ -f "$OUT/done" ] && { check_sum; exit 0; }
if [ ! -x "$K/dbgen/dbgen" ]; then
  rm -rf "$K"; git clone -q "$REPO" "$K"
  git -C "$K" checkout -q "$COMMIT"
  # dbgen's build names a target dialect, which changes only qgen, not the data.
  make -s -j"$(nproc)" -C "$K/dbgen" MACHINE=LINUX DATABASE=POSTGRESQL CC=gcc > /dev/null  # system-name-ok
fi
rm -rf "$OUT"; mkdir -p "$OUT"; cd "$OUT"
N=$(cpu_expand "$CLIENT_CPUS" | wc -l)
if [ "$SF" -le 1 ]; then on_clients "$K/dbgen/dbgen" -q -f -s "$SF" -b "$K/dbgen/dists.dss"
else
  J=(); for c in $(seq 1 "$N"); do on_clients "$K/dbgen/dbgen" -q -f -s "$SF" -C "$N" -S "$c" -b "$K/dbgen/dists.dss" & J+=($!); done; waitall "${J[@]}"
fi
J=(); for t in region nation supplier customer part partsupp orders lineitem; do
  { printf "%s\n" "$t".tbl* | sort -V | xargs cat | sha256sum | sed "s/-\$/$t/" > "$t.sha256"; } & J+=($!)
done; waitall "${J[@]}"
cat region.sha256 nation.sha256 supplier.sha256 customer.sha256 part.sha256 partsupp.sha256 orders.sha256 lineitem.sha256 > SHA256SUMS
rm -f ./*.sha256
echo "sha256 $(sha256sum < SHA256SUMS | cut -d' ' -f1) sf $SF dbgen $(git -C "$K" rev-parse HEAD)" > SHA256
check_sum; touch ./done; du -sh "$OUT"
