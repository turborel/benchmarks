#!/bin/bash
# Each query of a directory once, untimed, its rows to RESULT_DIR/NAME.p1
# (the adapter's sys_rows).
#   rows.sh QUERY_DIR DB RESULT_DIR TIMEOUT_S
set -euo pipefail
source "$(dirname "$0")/common.sh"
need sys_rows
sys_rows "$@"
