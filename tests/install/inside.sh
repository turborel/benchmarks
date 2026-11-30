#!/bin/bash
# The install steps of tests/install/prove.sh, run inside its rootfs with
# the suite at /suite. Each step is logged as "=== ok NAME" or
# "=== FAIL NAME (STATUS)", and the run goes on after a failure, so one log
# shows every step. The versions are the ones the plans in runs/ name.
set -uo pipefail
cd /suite || exit 1; exec </dev/null
step() { local n=$1; shift; echo "=== $n"; if "$@"; then echo "=== ok $n"; else echo "=== FAIL $n ($?)"; fi; }
plan_version() { sed -n "s/^$1 = \"\(.*\)\"$/\1/p" runs/*.toml | sort -u | head -1; }
PG=$(plan_version postgresql) CH=$(plan_version clickhouse)
step "sudo" bash -c 'apt-get update -q && apt-get install -y -q sudo'
# The requirements line of README.md, as a user would paste it.
TOOLS=$(grep -o 'sudo DEBIAN_FRONTEND=noninteractive apt-get install -y git build-essential[^`]*' README.md)
step "README tools line" bash -c "sudo apt-get update -q && $TOOLS"
export TCLSH=/usr/bin/tclsh8.6 BENCH_WORK=/work BENCH_RESULTS=/results
mkdir -p /work /results
step "sysbench fork" nice -n 19 bash deps/install.sh sysbench --run
step "HammerDB fork" nice -n 19 bash deps/install.sh hammerdb --run
step "PostgreSQL $PG" bash systems/postgresql/install.sh "$PG" --run
step "ClickHouse $CH" bash -c "mkdir -p /opt/ch && cd /opt/ch && bash /suite/systems/clickhouse/install.sh $CH --run"
step "ClickHouse wrong version refused" bash -c '! bash systems/clickhouse/install.sh 1.1.1.1 --run'
step "tsv2csv" gcc -O2 -o /work/tsv2csv benchmarks/clickbench/tsv2csv.c
export SYSBENCH=$HOME/sysbench/bin/sysbench SYSBENCH_SHARE=$HOME/sysbench/share/sysbench HAMMERDB=$HOME/HammerDB HAMMERDB_SRC=$HOME/HammerDB-src
export PG_BIN=/usr/lib/postgresql/${PG%%.*}/bin CLICKHOUSE=/opt/ch/clickhouse-common-static-$CH/usr/bin/clickhouse
step "dbgen SF1" nice -n 19 bash benchmarks/tpch/gen.sh 1
"$CLICKHOUSE" --version; "$PG_BIN/postgres" --version; "$SYSBENCH" --version
# Every plan is ready but for Turborel, whose binaries are built from its
# own checkout, not installed here, so its problems alone are left out.
# bench check exits 1 for Turborel's problems alone, so its status is not
# read, only the problems it prints.
ready() {
  local p
  p=$(./bench check "runs/smoke/$1.toml" | grep '^problem: ' | grep -v '^problem: turborel: ' || true)
  [ -z "$p" ] || { echo "$p"; return 1; }
}
for b in sysbench tpcc tpch tpch-hammerdb clickbench; do step "check $b" ready "$b"; done
