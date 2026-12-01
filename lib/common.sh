# shellcheck shell=bash
# It sets no shell options, as a sourced file runs under its caller's.
# The suite's shared settings and helpers. Sourced by every script, never
# run. It names no system. Each system's own work is in its adapter,
# systems/$SYSTEM/adapter.sh, sourced here when SYSTEM is set, with the
# benchmark's hooks of that system, systems/$SYSTEM/bench/$BENCHMARK.sh.
#
# The runner (./bench) sets SYSTEM, SYSTEM_LABEL, SYSTEM_VERSION, BENCHMARK
# and RUN_DIR for each unit. SERVER_CPUS, CLIENT_CPUS, BENCH_DISK, DISK and BENCH_WORK may be set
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
# A line for a unit's log, which the run keeps, its paths under the suite
# and the work directory written as public_path writes them.
log() { local m="$*"; m=${m//"$WORK"\//work/}; echo "$(date -u +%H:%M:%S) ${m//"$BENCH_ROOT"\//}"; }
die() { echo "$(basename "$0"): $*" >&2; exit 1; }
# The plan's label of the system at hand, which names its data, snapshots
# and results, so two labels of one system, such as two versions, keep
# theirs apart. A plan that keys a system by its own name gives no label,
# and the label is then that name.
LABEL=${SYSTEM_LABEL:-${SYSTEM:-}}
# A system's version as a file name part.
vkey() { tr -c 'A-Za-z0-9.\n' '_' <<<"$1"; }
# The data directory of a dataset, by label and version.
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
# An untimed rows pass over a directory of query texts, after the timed
# one, each query once on the client cores, its rows to OUT/rows and its
# log to OUT/client.log. It fails unless every text gave its rows.
#   rows_pass QUERY_DIR OUT [TIMEOUT_S]
rows_pass() {
  local n got
  mkdir -p "$2/rows"
  if ! on_clients "$LIB/rows.sh" "$1" "$DB" "$2/rows" "${3:-600}" > "$2/client.log" 2>&1; then
    echo "$SYSTEM: the rows pass over $1 failed; see $2/client.log" >&2; return 1
  fi
  n=$(find "$1" -maxdepth 1 -name 'q*.sql' | wc -l); got=$(find "$2/rows" -maxdepth 1 -name 'q*.p1' | wc -l)
  if [ "$n" != "$got" ] || grep -qE '^Q [^ ]+ pass [0-9]+ (ERROR|TIMEOUT) | failed$' "$2/client.log"; then
    echo "$SYSTEM: the rows pass over $1 gave $got of $n rows files, or an error; see $2/client.log" >&2; return 1
  fi
}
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

# The bytes of a data directory's table and index files, never its logs.
# A running server removes some files of its own as it starts, such as a
# cache it rebuilds, so a file gone between the listing and the count is
# passed over. Any other failure to read one ends the step.
#   relation_bytes DIR
relation_bytes() {
  local files p n total=0
  files=$(sys_relation_files "$1")
  [ -n "$files" ] || die "the $SYSTEM adapter names no relation files in $1"
  while IFS= read -r p; do
    if n=$(stat -c %s -- "$p" 2>/dev/null); then
      total=$(( total + n ))
    elif [ -e "$p" ]; then
      die "could not size $p"
    fi
  done <<<"$files"
  echo "$total"
}

# Read each relation file of a data directory into the OS cache, passing
# over a file gone since the listing, as relation_bytes does.
#   read_relation_files DIR
read_relation_files() {
  local p
  while IFS= read -r p; do
    cat -- "$p" > /dev/null 2>&1 || [ ! -e "$p" ] || die "could not read $p for the prewarm"
  done <<<"$(sys_relation_files "$1")"
}

# The run's prewarm choice for a dataset, and the path of the file that
# holds it. The runner makes it before the first measured unit, with no
# server running, so the memory available is the same for every system.
#   prewarm_choose DS
prewarm_choose() {
  local ds=$1 f s v n big=0 who='' avail
  f=${RUN_DIR:-$WORK}/prewarm/$ds.txt
  mkdir -p "$(dirname "$f")"
  if [ ! -s "$f" ]; then
    compgen -G "$RUN/*.state" > /dev/null && die "a server runs ($(basename "$(compgen -G "$RUN/*.state" | head -1)" .state)), so the memory available for the prewarm choice of $ds is not the machine's"
    {
      # Each is LABEL:SYSTEM=VERSION, or SYSTEM=VERSION when the label is
      # the system's name.
      for s in ${BENCH_SYSTEMS:-$LABEL:$SYSTEM=$SYSTEM_VERSION}; do
        v=${s#*=} s=${s%%=*}
        l=${s%%:*} s=${s#*:}
        n=$(cat "$WORK/snap/$l-$(vkey "$v")-$ds.relbytes" 2>/dev/null ||
            SYSTEM=$s SYSTEM_LABEL=$l SYSTEM_VERSION=$v "$LIB/snap.sh" size "$ds")
        [[ "$n" =~ ^[0-9]+$ ]] || die "no size of $l's $ds, as it has no snapshot; load it again"
        echo "bytes $l $n"
      done
      for s in ${BENCH_REUSED_BYTES:-}; do
        [ "${s%%=*}" = "$ds" ] && echo "bytes reused ${s#*=}"
      done
    } > "$f.tmp"
    while read -r _ s n; do [ "$n" -gt "$big" ] && big=$n who=$s; done < "$f.tmp"
    avail=$(awk '/MemAvailable/{print $2 * 1024}' /proc/meminfo)
    if [ "$big" -gt $(( avail * 8 / 10 )) ]; then
      echo "decision: drop, the largest relation files ($who, $((big >> 20)) MiB) exceed 0.8 of the $((avail >> 30)) GiB available" >> "$f.tmp"
    else
      echo "decision: read, the largest relation files ($who, $((big >> 20)) MiB) fit in 0.8 of the $((avail >> 30)) GiB available" >> "$f.tmp"
    fi
    mv "$f.tmp" "$f"
  fi
  echo "$f"
}

# Bring a dataset's relation files into the OS cache before a run, so every
# run starts the same, or drop the caches when the data cannot be cached
# whole. The choice is made once per run and dataset, before the first
# measured unit (lib/prewarm-choose.sh), for every system alike, from the
# largest of the systems' relation files. snap.sh save
# keeps each system's size beside its snapshot, and a system reused from
# another run brings its size in BENCH_REUSED_BYTES ("DATASET=BYTES ...").
# The data must fit in 0.8 of the memory available when the choice is made.
# The choice is RUN_DIR/prewarm/DATASET.txt, which the manifest keeps.
#   prewarm DS DIR
prewarm() {
  local ds=$1 d=$2 f
  f=${RUN_DIR:-$WORK}/prewarm/$ds.txt
  [ -s "$f" ] || die "no prewarm choice for $ds; the runner makes it before the first measured unit"
  if grep -q '^decision: drop' "$f"; then
    sync; echo 3 > /proc/sys/vm/drop_caches
    echo "dropped caches, by the run's choice for $ds" > "$RUN/$SYSTEM.prewarm"
  else
    read_relation_files "$d"
    echo "read $(( $(relation_bytes "$d") >> 20 )) MiB of relation files, by the run's choice for $ds" > "$RUN/$SYSTEM.prewarm"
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
# A window that writes and is at least the system's checkpoint period long
# is planned to hold a checkpoint, and fails with none. The period is
# CKPT_PERIOD, or the adapter's SYS_CKPT_MIN_PERIOD when that is longer.
#   ckpt_into MANIFEST EPOCH_A EPOCH_B WHAT WRITES(yes|no)
ckpt_into() {
  local c p len planned=no
  c=$(sys_ckpt_count "$2" "$3"); echo "checkpoints: $c" >> "$1"
  [[ "$c" == *"wal 0"* || "$c" != *wal* ]] || echo "warning: $SYSTEM $4: a checkpoint began by the size trigger ($c)" >&2
  p=${CKPT_PERIOD:-0}; [ "${SYS_CKPT_MIN_PERIOD:-0}" -gt "$p" ] && p=$SYS_CKPT_MIN_PERIOD
  len=$(awk -v a="$2" -v b="$3" 'BEGIN {printf "%d", b - a}')
  if [ "${5:-no}" != yes ]; then planned='no, the window writes nothing'
  elif [ "$p" -gt 0 ] && [ "$len" -ge "$p" ]; then planned=yes
  else planned="no, the window's $len s are shorter than the $p s checkpoint period"
  fi
  echo "checkpoint_planned: $planned" >> "$1"
  if [ "$planned" = yes ] && [ "${c%% *}" = 0 ]; then
    echo "$SYSTEM $4: no checkpoint in a $len s window that writes, with a checkpoint every $p s" >&2
    return 1
  fi
}

# Every run is fully durable. The adapter's SYS_DURABILITY lists the
# settings, as "NAME=VALUE" words, that the session's report in a manifest
# ("setting NAME: VALUE") must hold, and one that differs or is missing
# fails the step.
#   durability_check MANIFEST
durability_check() {
  local kv k v got bad=0
  for kv in ${SYS_DURABILITY:-}; do
    k=${kv%%=*} v=${kv#*=}
    got=$(awk -v k="setting $k" -F': ' '$1 == k {print $2; exit}' "$1")
    if [ "$got" != "$v" ]; then echo "$SYSTEM: $k is ${got:-not reported}, the suite runs with $v" >&2; bad=1; fi
  done
  return $bad
}

# The errors the virtual users of a HammerDB run report, by either
# driver's form. PostgreSQL's driver prints the server's message, which
# says ERROR or failed, and Turborel's prints SQLCODE and SQLSTATE.
#   vu_errors CLIENT_LOG
VU_ERROR_RE='^Vuser [0-9]+:.*(error|failed|sqlstate|sqlcode)'
vu_errors() { grep -ciE "$VU_ERROR_RE" "$1" || true; }

# Stop a side client and fail, with a message, when it ended before it was
# stopped.
#   side_stop WHAT PID
side_stop() {
  local rc
  if kill "$2" 2>/dev/null; then wait "$2" 2>/dev/null || true; return 0; fi
  rc=0; wait "$2" || rc=$?
  echo "$SYSTEM: $1 ended before its step did (exit $rc)" >&2
  return 1
}

# A path as the results show it, relative to the suite, the work directory
# or the home directory, so no private path is recorded.
#   public_path PATH
public_path() {
  local p=$1
  case "$p" in
  "$BENCH_ROOT"/*) echo "${p#"$BENCH_ROOT"/}";;
  "$WORK"/*) echo "work/${p#"$WORK"/}";;
  *) basename "$p";;
  esac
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
