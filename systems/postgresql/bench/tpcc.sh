# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# PostgreSQL's TPC-C hooks, for the hammerdb driver through HammerDB's
# TPROC-C driver. HammerDB makes database tpcc and runs its
# stored procedures there.
DB=tpcc
HDB_PREFIX=pg
hdb_conn() { echo "dbset db pg"; echo "diset connection pg_host 127.0.0.1"; echo "diset connection pg_port $PG_PORT"; }
hdb_extra() {
  case "$1" in
  build) echo "diset tpcc pg_storedprocs true"; echo "diset tpcc pg_partition ${PG_PARTITION:-false}";;
  run) echo "diset tpcc pg_storedprocs true";;
  esac
}
