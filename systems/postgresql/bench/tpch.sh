# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# PostgreSQL's TPC-H hooks, for the hammerdb driver through HammerDB's
# TPROC-H driver. HammerDB's build makes user tpch and its
# database tpch, and so does hdb_prepare. Each session runs with up to
# SERVER_CPUS less one parallel workers.
DB=tpch
HDB_PREFIX=pg
hdb_conn() { echo "dbset db pg"; echo "diset connection pg_host 127.0.0.1"; echo "diset connection pg_port $PG_PORT"; }
hdb_extra() { [ "$1" = run ] && echo "diset tpch pg_degree_of_parallel $(( SERVER_N - 1 ))"; true; }
# The driver whose query texts the timed sets run, in the fork's tree.
hdb_driver() { echo src/postgresql/pgolap.tcl; }
# As CreateUserDatabase in src/postgresql/pgolap.tcl does.
hdb_prepare() { pgq -c "create user tpch password 'tpch'"; pgq -c "create database tpch owner tpch"; }
