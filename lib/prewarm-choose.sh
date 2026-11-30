#!/bin/bash
# The run's prewarm choice for each dataset given (lib/common.sh
# prewarm_choose), made by the runner before the first measured unit, while
# no server runs. Prints each dataset and its decision.
#   prewarm-choose.sh DS...
set -euo pipefail
source "$(dirname "$0")/common.sh"
for ds in "$@"; do
  f=$(prewarm_choose "$ds")
  echo "$ds $(grep '^decision:' "$f")"
done
