# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# Turborel's ClickBench hooks. Its importer reads RFC 4180 CSV, so the load
# converts hits.tsv into CSV parts first (tsv2csv.c), six importers at once.
DB=CB
CB_FORMAT=csv
CB_TABLE=HITS
