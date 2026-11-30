# shellcheck shell=bash
# The suite's shared settings and helpers. Sourced by every script, never
# run. It names no system. Each system's own work is in its adapter,
# systems/$SYSTEM/adapter.sh, sourced here when SYSTEM is set, with the
# benchmark's hooks of that system, systems/$SYSTEM/bench/$BENCHMARK.sh.
#
# The runner (./bench) sets SYSTEM, SYSTEM_VERSION, BENCHMARK and RUN_DIR
# for each unit. SERVER_CPUS, CLIENT_CPUS, BENCH_DISK, DISK and BENCH_WORK may be set
# by the plan's [host] or the environment, and are found here otherwise.
BENCH_ROOT=${BENCH_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
LIB=$BENCH_ROOT/lib

# An empty list expands to nothing and succeeds, as on a machine without
# isolated cores.
cpu_expand() { tr ',' '\n' <<<"$1" | while IFS=- read -r a b; do if [ -n "$a" ]; then seq "$a" "${b:-$a}"; fi; done; }
cpu_join() { sort -n | paste -sd, -; }
_online=$(cpu_expand "$(cat /sys/devices/system/cpu/online)")
_isol=$(cpu_expand "$(cat /sys/devices/system/cpu/isolated 2>/dev/null)")
if [ -z "${SERVER_CPUS:-}" ]; then
  if [ -n "$_isol" ]; then SERVER_CPUS=$(comm -12 <(sort <<<"$_online") <(sort <<<"$_isol") | cpu_join)
  else _n=$(wc -l <<<"$_online"); SERVER_CPUS=$(head -n $(( _n / 2 )) <<<"$_online" | cpu_join); fi
fi
[ -z "${CLIENT_CPUS:-}" ] && CLIENT_CPUS=$(comm -23 <(sort <<<"$_online") <(cpu_expand "$SERVER_CPUS" | sort) | cpu_join)
# shellcheck disable=SC2034 # read by the scripts that source this
SERVER_N=$(cpu_expand "$SERVER_CPUS" | wc -l)
# Isolated cores are not balanced by the kernel, so spread.py pins the
# server's threads over them. On cores the kernel balances it is not needed.
if [ -z "${SPREAD:-}" ]; then
  SPREAD=0; [ -n "$(comm -12 <(cpu_expand "$SERVER_CPUS" | sort) <(sort <<<"$_isol"))" ] && SPREAD=1
fi
unset _online _isol _n
export SERVER_CPUS CLIENT_CPUS SPREAD

WORK=${BENCH_WORK:-$BENCH_ROOT/work}
RUN=$WORK/run
mkdir -p "$WORK/data" "$WORK/snap" "$WORK/logs" "$RUN"
# The data disk, the plan's [host] disk (BENCH_DISK) or else the work
# directory's, is the device iostat watches.
DEV=$(basename "$(readlink -f "$(findmnt -no SOURCE -T "${BENCH_DISK:-$WORK}")")")
DISK=${DISK:-$( [ -e "/sys/class/block/$DEV/partition" ] && basename "$(readlink -f "/sys/class/block/$DEV/..")" || echo "$DEV")}
HAMMERDB=${HAMMERDB:-$HOME/HammerDB}
SYSBENCH=${SYSBENCH:-$(command -v sysbench 2>/dev/null || echo sysbench)}
TCLSH=${TCLSH:-tclsh}

ts() { date +%s.%N; }
log() { echo "$(date -u +%H:%M:%S) $*"; }
die() { echo "$(basename "$0"): $*" >&2; exit 1; }
# A system's version as a file name part.
vkey() { tr -c 'A-Za-z0-9.\n' '_' <<<"$1"; }
# The data directory of a dataset, by system and version.
ddir() { echo "$WORK/data/$1-$(vkey "$2")-$3"; }
# The run's raw results.
# shellcheck disable=SC2034 # read by the scripts that source this
RAW=${RUN_DIR:+$RUN_DIR/raw}
# PostgreSQL and ClickHouse run as their own users when the suite runs as
# root; an adapter names the user.
as_user() { local u=$1; shift; if [ "$(id -u)" = 0 ]; then runuser -u "$u" -- "$@"; else "$@"; fi; }
on_clients() { taskset -c "$CLIENT_CPUS" "$@"; }
# A measured step under the monitors. It is stopped if its caller dies.
mon() { setpriv --pdeathsig TERM "$LIB/mon.sh" "$@"; }
# A side client beside a measured step (NOPM sampler, checkpoint pacer), on
# the client cores, killed if its caller dies.
side() { setpriv --pdeathsig KILL taskset -c "$CLIENT_CPUS" "$@"; }
# Wait for every job given, failing if any failed (a bare wait does not).
waitall() { local p rc=0; for p in "$@"; do wait "$p" || rc=1; done; return $rc; }
wait_port() {
  for _ in $(seq 1 $(( $2 * 10 ))); do ss -ltn "sport = :$1" | grep -q LISTEN && return 0; sleep 0.1; done
  echo "port $1 did not open in $2 s" >&2; return 1
}
# The state file of the running server, which mon.sh and stop read.
#   state_write PID PROCNAME VERSION CONFFILE DATADIR [COMMIT]
state_write() {
  printf 'SYSTEM=%s\nVERSION="%s"\nPID=%s\nPROCNAME=%s\nCONFFILE=%s\nDATADIR=%s\nCOMMIT=%s\n' \
    "$SYSTEM" "$3" "$1" "$2" "$4" "$5" "${6:-}" > "$RUN/$SYSTEM.state"
}
# A benchmark file, the system's own copy first, so a new system brings its
# dialect in its own directory: systems/S/bench/B/REL, then
# benchmarks/B/REL.
bench_file() {
  local p
  for p in "$BENCH_ROOT/systems/$SYSTEM/bench/$BENCHMARK/$1" "$BENCH_ROOT/benchmarks/$BENCHMARK/$1"; do
    [ -e "$p" ] && { echo "$p"; return 0; }
  done
  echo "no $1 for $SYSTEM in benchmarks/$BENCHMARK or systems/$SYSTEM/bench/$BENCHMARK" >&2; return 1
}
# The queries of a benchmark in the system's dialect. A system without a
# dialect of its own runs the standard text.
#   queries_dir [SET]      SET is queries by default
queries_dir() {
  local q=${1:-queries} p
  for p in "$BENCH_ROOT/systems/$SYSTEM/bench/$BENCHMARK/$q" "$BENCH_ROOT/benchmarks/$BENCHMARK/$q/$SYSTEM" \
           "$BENCH_ROOT/benchmarks/$BENCHMARK/$q/standard"; do
    [ -d "$p" ] && { echo "$p"; return 0; }
  done
  echo "no $q for $SYSTEM in benchmarks/$BENCHMARK" >&2; return 1
}
# A hook the adapter must give; its absence fails loudly.
need() { local f; for f in "$@"; do declare -F "$f" >/dev/null || die "systems/$SYSTEM has no $f for $BENCHMARK"; done; }

# Bring a dataset's relation files into the OS cache before a run, so every
# run starts the same. Only the table and index files the adapter names are
# read, never logs or write-ahead logs. A dataset larger than 0.8 of the
# available memory cannot be cached whole, so the caches are dropped
# instead, for every system alike, and the ramp-up warms them. What was done
# goes to the manifest.
#   prewarm DIR
prewarm() {
  local d=$1 files bytes avail
  files=$(sys_relation_files "$d")
  [ -n "$files" ] || die "the $SYSTEM adapter names no relation files in $d"
  bytes=$(xargs -d '\n' du -cb <<<"$files" | tail -1 | cut -f1)
  avail=$(awk '/MemAvailable/{print $2 * 1024}' /proc/meminfo)
  if [ "$bytes" -gt $(( avail * 8 / 10 )) ]; then
    sync; echo 3 > /proc/sys/vm/drop_caches
    echo "dropped caches; data $((bytes >> 30)) GiB is larger than 0.8 of the $((avail >> 30)) GiB available" > "$RUN/$SYSTEM.prewarm"
  else
    xargs -d '\n' cat <<<"$files" > /dev/null
    echo "read $((bytes >> 20)) MiB of relation files" > "$RUN/$SYSTEM.prewarm"
  fi
}

# Refuse to start while a server of the suite runs, and stop the step's
# server however the step ends.
guard() {
  local f
  for f in "$RUN"/*.state; do
    [ -f "$f" ] && { echo "a $(basename "$f" .state) server of the suite is running; stop it with lib/srv.sh stop" >&2; exit 1; }
  done
  trap '"$LIB/srv.sh" stop >/dev/null 2>&1 || true' EXIT
  trap 'exit 143' TERM INT HUP
}

# Every timed window's checkpoints into its manifest, by the system's own
# count, with a warning when the system says one began by its size trigger.
#   ckpt_into MANIFEST EPOCH_A EPOCH_B WHAT
ckpt_into() {
  local c
  c=$(sys_ckpt_count "$2" "$3"); echo "checkpoints: $c" >> "$1"
  [[ "$c" == *"wal 0"* || "$c" != *wal* ]] || echo "warning: $SYSTEM $4: a checkpoint began by the size trigger ($c)" >&2
}

if [ -n "${SYSTEM:-}" ]; then
  [ -f "$BENCH_ROOT/systems/$SYSTEM/adapter.sh" ] || die "no adapter systems/$SYSTEM/adapter.sh"
  # shellcheck source=/dev/null # the adapter of the system at hand
  source "$BENCH_ROOT/systems/$SYSTEM/adapter.sh"
  if [ -n "${BENCHMARK:-}" ] && [ -f "$BENCH_ROOT/systems/$SYSTEM/bench/$BENCHMARK.sh" ]; then
    # shellcheck source=/dev/null # the system's hooks of the benchmark at hand
    source "$BENCH_ROOT/systems/$SYSTEM/bench/$BENCHMARK.sh"
  fi
fi
