#!/bin/bash
# Checkpoints by one rule for every system, one every half timed window, by
# time. A system with its own time trigger sets it in its config, and its
# pacer only waits. A system without one has a pacer that starts a
# checkpoint every PERIOD seconds, first at half a period.
#   ckpt.sh pace PERIOD_SECONDS     (runs until killed)
#   ckpt.sh count EPOCH_START EPOCH_END
# count prints the checkpoints that began in the window, as the system
# reports them, "N", or "N wal W" with W those its size trigger began.
set -euo pipefail
source "$(dirname "$0")/common.sh"
case "$1" in
pace) sys_ckpt_pace "$2";;
count) sys_ckpt_count "$2" "$3";;
*) sed -n 2,9p "$0"; exit 2;;
esac
