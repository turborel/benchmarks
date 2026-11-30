#!/bin/bash
# One measured ClickBench run (lib/olap-unit.sh).
#   unit.sh ROWS RUN     ROWS 0 for the full table
set -euo pipefail
source "$(dirname "$0")/../../lib/common.sh"
if [ "$1" = 0 ]; then exec "$LIB/olap-unit.sh" cb full "$2"; else exec "$LIB/olap-unit.sh" "cb$1" "rows$1" "$2"; fi
