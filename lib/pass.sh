#!/bin/bash
# Run every query of a directory PASSES+1 times, pass 0 the warm-up, in one
# persistent session, each statement timed by the system's runner around
# it (the adapter's sys_pass). Prints Q NAME pass P SECONDS START_EPOCH per
# query.
#   pass.sh QUERY_DIR DB PASSES RESULT_DIR TIMEOUT_S
set -euo pipefail
source "$(dirname "$0")/common.sh"
need sys_pass
sys_pass "$@"
