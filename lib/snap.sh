#!/bin/bash
# Keep and restore a loaded dataset, so each run starts from the same files.
# On XFS or btrfs the copy is a reflink and copies no data.
#   snap.sh save DS       work/data/SYSTEM-VERSION-DS -> work/snap/SYSTEM-VERSION-DS
#   snap.sh restore DS    work/snap/... -> work/data/...
#   snap.sh has DS        exits 0 when the snapshot exists
#   snap.sh drop DS       removes the data and the snapshot
set -euo pipefail
source "$(dirname "$0")/common.sh"
act=$1 DS=$2
D=$(ddir "$SYSTEM" "$SYSTEM_VERSION" "$DS"); S=$WORK/snap/$(basename "$D")
[ "$act" = has ] || [ ! -f "$RUN/$SYSTEM.state" ] || { echo "stop $SYSTEM first" >&2; exit 1; }
case "$act" in
save) [ -d "$D" ] || { echo "no $D" >&2; exit 1; }
  rm -rf "$S"; cp -a --reflink=auto "$D" "$S"; sync; log "saved $S";;
restore) [ -d "$S" ] || { echo "no $S" >&2; exit 1; }
  rm -rf "$D"; cp -a --reflink=auto "$S" "$D"; sync; log "restored $D";;
has) [ -d "$S" ];;
drop) for d in "$D" "$S"; do [ -d "$d" ] && { du -sh "$d"; rm -rf "$d"; }; done; true;;
*) sed -n 2,7p "$0"; exit 2;;
esac
