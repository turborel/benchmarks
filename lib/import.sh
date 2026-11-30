#!/bin/bash
# Bulk import into a table, through the adapter's sys_import, from stdin or
# a file.
#   import.sh DB TABLE DELIMITER|tsv BATCH [FILE]
set -euo pipefail
source "$(dirname "$0")/common.sh"
need sys_import
sys_import "$@"
