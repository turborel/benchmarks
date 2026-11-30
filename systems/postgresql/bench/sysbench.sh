# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# PostgreSQL's sysbench hooks. The tables live in database sbtest, owned
# by role sbtest, which sb_init makes before the load.
DB=sbtest
sb_conn() { printf '%s\n' --db-driver=pgsql --pgsql-host=127.0.0.1 --pgsql-port="$PG_PORT" --pgsql-user=sbtest --pgsql-password=sbtest --pgsql-db=sbtest; }
sb_init() {
  [ "$(pgq -c "select 1 from pg_roles where rolname='sbtest'")" = 1 ] && return 0
  pgq -c "create role sbtest login password 'sbtest'" -c "create database sbtest owner sbtest"
}
