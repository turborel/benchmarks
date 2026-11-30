#!/bin/bash
# One measured TPC-H run at scale factor SF (lib/olap-unit.sh).
#   unit.sh SF RUN
set -euo pipefail
source "$(dirname "$0")/../../../lib/common.sh"
FRACTION_SF=$1 exec "$LIB/olap-unit.sh" "tpch$1" "sf$1" "$2"
