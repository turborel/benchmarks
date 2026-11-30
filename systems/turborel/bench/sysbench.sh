# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# Turborel's sysbench hooks. The tables live in the schema of user SBTEST.
DB=SBTEST
sb_conn() { printf '%s\n' --db-driver=turborel --turborel-host=127.0.0.1 --turborel-port="$TR_PORT"; }
sb_init() { :; }
