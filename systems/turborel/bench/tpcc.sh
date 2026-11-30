# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# Turborel's TPC-C hooks, for the hammerdb driver through the HammerDB
# fork's Turborel TPROC-C driver.
DB=TPCC
HDB_PREFIX=trel
hdb_conn() { echo "dbset db trel"; echo "diset connection trel_host 127.0.0.1"; echo "diset connection trel_port $TR_PORT"; }
# Options of one step beyond the shared ones, none for Turborel.
hdb_extra() { :; }
