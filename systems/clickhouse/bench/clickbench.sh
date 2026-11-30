# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# ClickHouse's ClickBench hooks. ClickBench's own table in database hits,
# loaded from hits.tsv in one insert.
DB=hits
CB_FORMAT=tsv
CB_TABLE=hits
