# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# PostgreSQL's TPC-H hooks, for the hammerdb driver through HammerDB's
# TPROC-H driver. HammerDB's build makes user tpch and its
# database tpch, and so does hdb_prepare. Each session runs with up to
# SERVER_CPUS less one parallel workers, one value for the server's
# max_parallel_workers_per_gather (sys_start) and HammerDB's
# pg_degree_of_parallel.
DB=tpch
PG_GATHER=$(( SERVER_N - 1 ))
HDB_PREFIX=pg
hdb_conn() { echo "dbset db pg"; echo "diset connection pg_host 127.0.0.1"; echo "diset connection pg_port $PG_PORT"; }
hdb_extra() { [ "$1" = run ] && echo "diset tpch pg_degree_of_parallel $PG_GATHER"; true; }
# The driver whose query texts the timed sets run, in the fork's tree.
hdb_driver() { echo src/postgresql/pgolap.tcl; }
# As CreateUserDatabase in src/postgresql/pgolap.tcl does.
hdb_prepare() { pgq -c "create user tpch password 'tpch'"; pgq -c "create database tpch owner tpch"; }
