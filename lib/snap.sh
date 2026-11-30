#!/bin/bash
# Keep and restore a loaded dataset, so each run starts from the same files.
# On XFS or btrfs the copy is a reflink and copies no data.
#   snap.sh save DS       work/data/SYSTEM-VERSION-DS -> work/snap/SYSTEM-VERSION-DS
#   snap.sh restore DS    work/snap/... -> work/data/...
#   snap.sh has DS        exits 0 when the snapshot exists
#   snap.sh drop DS       removes the data and the snapshot
#   snap.sh size DS       prints the snapshot's relation file bytes, kept
#                         beside it as NAME.relbytes for the run's prewarm
set -euo pipefail
source "$(dirname "$0")/common.sh"
act=$1 DS=$2
D=$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS"); S=$WORK/snap/$(basename "$D")
# has and size only read the snapshot, so they may run beside the server.
case "$act" in has|size) ;; *) [ ! -f "$RUN/$SYSTEM.state" ] || { echo "stop $SYSTEM first" >&2; exit 1; };; esac
case "$act" in
save) [ -d "$D" ] || { echo "no $D" >&2; exit 1; }
  rm -rf "$S" "$S.relbytes"; cp -a --reflink=auto "$D" "$S"; sync; relation_bytes "$S" > "$S.relbytes"; log "saved $S";;
restore) [ -d "$S" ] || { echo "no $S" >&2; exit 1; }
  rm -rf "$D"; cp -a --reflink=auto "$S" "$D"; sync; log "restored $D";;
has) [ -d "$S" ];;
size) [ -d "$S" ] || { echo "no $S" >&2; exit 1; }
  [ -s "$S.relbytes" ] || relation_bytes "$S" > "$S.relbytes"; cat "$S.relbytes";;
drop) for d in "$D" "$S"; do [ -d "$d" ] && { du -sh "$d"; rm -rf "$d"; }; done; rm -f "$S.relbytes";;
*) sed -n 2,9p "$0"; exit 2;;
esac
