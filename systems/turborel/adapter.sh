# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# The Turborel adapter. Sourced by lib/common.sh when SYSTEM is turborel.
# Every hook the shared scripts call is here, or in bench/BENCHMARK.sh.
TURBOREL_BIN=${TURBOREL_BIN:-$(dirname "$(command -v turboreld 2>/dev/null || echo /usr/local/bin/turboreld)")}
# The Turborel checkout the binaries were built from. Its commit goes into
# every manifest.
TURBOREL_SRC=${TURBOREL_SRC:-$HOME/turborel}
# Every run is fully durable, so a session must report these.
SYS_DURABILITY="LOG.COMMIT_SYNC=ON LOG.DURABILITY=DATA"
TR_PORT=${TR_PORT:-17422}
PROCNAMES="turboreld"
# Turborel's checkpoint period, its time trigger CHECKPOINT.AFTER_MS at its
# default of 120 s, which the configs keep. A timed window shorter than this
# is not planned to hold a checkpoint (lib/common.sh ckpt_into).
SYS_CKPT_MIN_PERIOD=120
# The database's owner. srv.sh makes it in a loaded database without one,
# and tr_unkeep sets database settings back to their defaults as the owner.
TR_OWNER=KIT

trq() { "$TURBOREL_BIN/turborel" -p "$TR_PORT" "$@"; }

# Tools the adapter needs, one missing name a line.
sys_tools() {
  local c
  for c in "$TURBOREL_BIN/turboreld" "$TURBOREL_BIN/turborel" "$TCLSH"; do command -v "$c" >/dev/null || echo "$c"; done
  [ -f "$HAMMERDB/modules/turborel-1.0.tm" ] || echo "$HAMMERDB/modules/turborel-1.0.tm (the Tcl client of the HammerDB fork)"
}
# The installed version, without a server.
sys_version() { "$TURBOREL_BIN/turboreld" --version; }
# The commit the binaries were built from. The binary does not print it
# (its --version and the product it names to clients are "turborel VERSION
# (CODENAME)"), so it is TURBOREL_SRC's HEAD, taken only when the server
# binary is newer than that commit, the checkout has no changes, and a
# BUILD file beside the binaries agrees where there is one. A plan that
# pins a commit (PINNED) needs the BUILD file. Otherwise the binary may be
# from another tree, and this fails.
#   sys_commit [PINNED]
sys_commit() {
  local c t m b
  c=$(git -C "$TURBOREL_SRC" rev-parse HEAD 2>/dev/null) || return 1
  if [ -n "$(git -C "$TURBOREL_SRC" status --porcelain --untracked-files=no 2>/dev/null)" ]; then
    echo "TURBOREL_SRC has changes beside its HEAD $c, so the binaries may hold code no commit has" >&2
    return 1
  fi
  t=$(git -C "$TURBOREL_SRC" log -1 --format=%ct HEAD) m=$(stat -c %Y "$TURBOREL_BIN/turboreld") || return 1
  if [ "$m" -le "$t" ]; then
    echo "$TURBOREL_BIN/turboreld is older than $c, the HEAD of TURBOREL_SRC, so it was built from an earlier commit" >&2
    return 1
  fi
  if [ -n "${1:-}" ] && [ ! -f "$TURBOREL_BIN/BUILD" ]; then
    echo "the plan pins commit $1, which needs a BUILD file beside the binaries naming the commit they were built from" >&2
    return 1
  fi
  if [ -f "$TURBOREL_BIN/BUILD" ]; then
    b=$(awk '$1 == "commit:" {print $2}' "$TURBOREL_BIN/BUILD")
    if [ -n "$b" ] && [ "$b" != "$c" ]; then
      echo "$TURBOREL_BIN/BUILD names commit $b, but TURBOREL_SRC is at $c" >&2
      return 1
    fi
  fi
  echo "$c"
}
# The config of a benchmark, by its driver where it has several
# (BENCH_DRIVER). The native analytic runs share one config.
sys_conf() {
  case "$1-${BENCH_DRIVER:-}" in tpch-native|clickbench-*) echo "$BENCH_ROOT/systems/turborel/conf/analytic.toml";;
  tpch-hammerdb) echo "$BENCH_ROOT/systems/turborel/conf/tpch-hammerdb.toml";;
  *) echo "$BENCH_ROOT/systems/turborel/conf/$1.toml";; esac
}

# The ports the server listens on, the main one and a second or none, for SETTINGS.md.
sys_ports() { echo "$TR_PORT|"; }
sys_conf_files() { sys_conf "$1"; }

sys_start() {
  local D=$1 CONF V C PID
  CONF=$(sys_conf "$BENCHMARK"); mkdir -p "$D"
  # Database settings are set by the database's owner alone. A loaded
  # database with no users gets the owner KIT, with a random password no
  # one needs, as clients of this machine are trusted (SERVER.TRUST_LOCAL
  # below).
  if [ -e "$D/catalog.0" ] && ! "$TURBOREL_BIN/turboreld" --dir "$D" user list 2>/dev/null | grep -q '(owner)'; then
    head -c 24 /dev/urandom | base64 | "$TURBOREL_BIN/turboreld" --dir "$D" user add "$TR_OWNER" --owner > /dev/null 2>&1
    "$TURBOREL_BIN/turboreld" --dir "$D" user list 2>/dev/null | grep -q "^$TR_OWNER (owner)" || { echo "could not make $TR_OWNER the owner of $D" >&2; return 1; }
  fi
  C=$(sys_commit "") || { echo "set TURBOREL_SRC to the Turborel checkout the binaries were built from, and build them after its HEAD" >&2; return 1; }
  nohup taskset -c "$SERVER_CPUS" "$TURBOREL_BIN/turboreld" --dir "$D" --config "$CONF" \
    --set SERVER.HOST=127.0.0.1 --set SERVER.PORT="$TR_PORT" --set SERVER.TRUST_LOCAL=ON \
    --log "$WORK/logs/turborel.log" >>"$WORK/logs/turborel.out" 2>&1 </dev/null &
  PID=$!
  wait_port "$TR_PORT" 600 || { tail -20 "$WORK/logs/turborel.out"; kill "$PID"; return 1; }
  tr_unkeep "$CONF" || { kill "$PID"; return 1; }
  V=$(sys_version)
  state_write "$PID" turboreld "$V ${C:0:12}" "$CONF" "$D" "$C"
}
# The settings --config and --set give are kept with the database, so a
# copy loaded under an earlier config would keep a value the config now
# leaves to its default. Each setting the database keeps that neither the
# config nor sys_start gives is set back to its default, by the owner.
#   tr_unkeep CONF
tr_unkeep() {
  local given kept s
  given=$(awk '/^\[/ {gsub(/[][ ]/, ""); t = $0; next} /^[A-Z_]+ *=/ {sub(/ *=.*/, ""); print t "." $0}' "$1")
  given+=$'\nSERVER.HOST\nSERVER.PORT\nSERVER.TRUST_LOCAL'
  kept=$(trq -U "${DB:-SYSTEM}" -t -c "SELECT SETTING_NAME FROM INFORMATION_SCHEMA.SETTINGS WHERE VALUE_SOURCE = 'DATABASE' AND TAKES_EFFECT NOT IN ('START', 'CREATION') ORDER BY SETTING_NAME" 2>&1) \
    || { echo "cannot read the settings the database keeps: $kept" >&2; return 1; }
  for s in $(awk 'NF {print $1}' <<<"$kept"); do
    [[ "$s" =~ ^[A-Z_]+\.[A-Z_0-9]+$ ]] || { echo "unexpected setting name '$s' among those the database keeps" >&2; return 1; }
    grep -qx "$s" <<<"$given" && continue
    trq -U "$TR_OWNER" -q -c "SET DATABASE $s = DEFAULT" > /dev/null || { echo "could not set $s back to its default" >&2; return 1; }
  done
}
sys_stop() {
  kill -TERM "$PID" 2>/dev/null || true
  for _ in $(seq 1 6000); do kill -0 "$PID" 2>/dev/null || break; sleep 0.1; done
  ! kill -0 "$PID" 2>/dev/null || { echo "turborel $PID still running" >&2; return 1; }
}
sys_health() { [[ "$(sys_scalar "${DB:-SYSTEM}" "SELECT SETTING_VALUE FROM INFORMATION_SCHEMA.SETTINGS WHERE SETTING_NAME = 'SERVER.WORKERS'")" =~ ^[0-9]+$ ]]; }
# The versions, read from the running server and its binary, as "key: value"
# lines (lib/srv.sh). version is what the plan's version must match, label
# is the short form on plots. The binary prints no build information, so
# the commit is checked against the binary as sys_commit says, and the
# profile, toolchain and allocator come from a BUILD file beside the
# binaries or from TURBOREL_SRC, each marked with where it came from.
sys_versions() {
  local pid exe c b f
  pid=$(awk -F= '/^PID=/{print $2}' "$RUN/turborel.state"); exe=$(readlink -f "/proc/$pid/exe")
  echo "version: $("$exe" --version | awk '{print $2}')"
  echo "server binary: $(basename "$(dirname "$exe")")/$(basename "$exe")"
  echo "server product: $("$exe" --version)"
  # The server names its product to each client, and the client prints it
  # when it connects.
  b=$(trq -U "${DB:-SYSTEM}" < /dev/null 2>&1 | sed -n 's/^Connected to \(.*\) at .*/\1/p' | head -1)
  echo "product over the protocol: ${b:-not printed by the client}"
  echo "client: $("$TURBOREL_BIN/turborel" --version 2>&1 | head -1)"
  c=$(sys_commit "") || return 1
  echo "commit (TURBOREL_SRC's HEAD, older than the binary): $c"
  echo "source tree clean (from TURBOREL_SRC): $([ -z "$(git -C "$TURBOREL_SRC" status --porcelain 2>/dev/null)" ] && echo yes || echo no)"
  echo "server binary modified: $(date -u -d "@$(stat -c %Y "$exe")" +%Y-%m-%dT%H:%M:%SZ)"
  echo "server build id: $(readelf -n "$exe" 2>/dev/null | awk '/Build ID/ {print $3}')"
  f="$(dirname "$exe")/BUILD"
  if [ -f "$f" ] && grep -q '^profile:' "$f"; then
    echo "profile (from BUILD): $(sed -n 's/^profile: *//p' "$f")"
  else
    case "$exe" in */target/release/*) echo "profile (from the binary's path): release";; */target/*/*) echo "profile (from the binary's path): $(basename "$(dirname "$exe")")";; *) echo "profile: unknown, the binary's path does not say";; esac
  fi
  if [ -f "$f" ] && grep -q '^rustc:' "$f"; then
    echo "rustc (from BUILD): $(sed -n 's/^rustc: *//p' "$f")"
  else
    echo "rustc (from TURBOREL_SRC's rust-toolchain.toml): $(sed -n 's/^channel = "\(.*\)"/\1/p' "$TURBOREL_SRC/rust-toolchain.toml" 2>/dev/null)"
  fi
  echo "allocator (from TURBOREL_SRC, the binary does not say): ${TURBOREL_ALLOCATOR:-the default features of turboreld/Cargo.toml}"
  echo "label: Turborel $("$exe" --version | awk '{print $2}') (${c:0:7})"
}

# The table and index files of a data directory, never the log.
sys_relation_files() { find "$1" -maxdepth 1 -type f \( -name 'catalog.*' -o -name data \); find "$1/groups" -type f 2>/dev/null || true; }
# The settings a run depends on, read from inside a client session of the
# running server, as "setting key: value" lines for the manifest.
sys_settings() {
  trq -U "${DB:-SYSTEM}" -t -c "SELECT SETTING_NAME, SETTING_VALUE FROM INFORMATION_SCHEMA.SETTINGS WHERE SETTING_NAME IN ('LOG.COMMIT_SYNC', 'LOG.DURABILITY', 'LOG.SYNC_AFTER_MS', 'SERVER.WORKERS', 'SERVER.MAX_CONNECTIONS', 'MEMORY.LIMIT_BYTES', 'MEMORY.BUDGET_BYTES', 'STORAGE.POOL_BYTES', 'STORAGE.SYSTEM_CACHE_BYTES', 'CHECKPOINT.AFTER_BYTES', 'CHECKPOINT.AFTER_CHANGES', 'CHECKPOINT.AFTER_MS', 'EXECUTOR.DEGREE', 'MEMORY.WORK_BYTES') ORDER BY SETTING_NAME" 2>&1 \
    | awk -F'|' 'NF >= 2 {gsub(/ /, "", $1); gsub(/^ +| +$/, "", $2); print "setting " $1 ": " $2}'
}

# The SQL client. A schema is a user of the same name.
sys_scalar() { trq -U "$1" -t -c "$2" 2>&1 | awk 'NF{print $1; exit}'; }
sys_exec_file() { trq -U "$1" --stop-on-error -q -f "$2" -c COMMIT; }
# A script's rows as "a | b" lines.
sys_rows_file() { trq -U "$1" -t -f "$2" 2>&1; }
sys_create_db() { trq -U "$1" -c "CREATE SCHEMA AUTHORIZATION $1" -c COMMIT; }
# Bulk import from stdin, or from a file given as $5.
sys_import() { trq -U "$1" --import "${5:-/dev/stdin}" --table "${2^^}" --delimiter "$3" --batch "$4" --stop-on-error; }
sys_count() { sys_scalar "$1" "SELECT COUNT(*) FROM ${2^^}"; }

# Settle a database after a load. Wait while its maintenance works; for an
# analytic load until every table's rows are in frozen column store groups
# (no column keeps a group of 65536 rows or more in the table's tree), then
# have the statistics gathered by reading them, and wait again. Fails if the
# rows do not freeze in an hour, and records whether they froze.
#   sys_settle DB OUTFILE oltp|olap
sys_settle() {
  local u=$1 f=$2 pid i t frozen=0
  pid=$(awk -F= '/^PID=/{print $2}' "$RUN/turborel.state")
  "$LIB/wait-idle.sh" "$pid"
  if [ "$3" = olap ]; then
    for i in $(seq 1 360); do
      if trq -U "$u" -c "SELECT TABLE_NAME, COLUMN_NAME, SUM(ROW_COUNT) FROM INFORMATION_SCHEMA.COLUMN_STORAGE WHERE TABLE_SCHEMA = '$u' AND ENCODING = 'ROW' GROUP BY TABLE_NAME, COLUMN_NAME HAVING SUM(ROW_COUNT) >= 65536" 2>&1 | grep -q '(0 rows'; then
        frozen=1; break
      fi
      # The maintenance freezes a table's rows when the table is read, not
      # while the server is idle, so each table is read once per round.
      for t in $(trq -U "$u" -c "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = '$u' AND TABLE_TYPE = 'BASE TABLE'" | awk 'NR>2 && !/^\(/{print $1}'); do
        trq -U "$u" -c "SELECT COUNT(*) FROM $t" > /dev/null 2>&1
      done
      sleep 10
    done
    if [ "$frozen" = 1 ]; then echo "frozen: yes, after $(( (i - 1) * 10 )) s of rounds" > "$f.freeze"
    else echo "frozen: no, rows still in the tree after 3600 s" > "$f.freeze"; cat "$f.freeze" >&2; return 1; fi
    "$LIB/wait-idle.sh" "$pid"
  fi
  trq -U "$u" -q -c "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMN_STATISTICS WHERE TABLE_SCHEMA = '$u'" > /dev/null
  sleep 5
  "$LIB/wait-idle.sh" "$pid"
  {
    trq -U "$u" -c "SELECT TABLE_NAME, ENGINE_NAME, ROW_COUNT, BYTES FROM INFORMATION_SCHEMA.TABLE_STATISTICS WHERE TABLE_SCHEMA = '$u' ORDER BY TABLE_NAME"
    trq -U "$u" -c "SELECT TABLE_NAME, MIN(GATHERED) AS FIRST_GATHERED, COUNT(*) AS COLUMNS_, SUM(CASE WHEN ROW_COUNT IS NULL THEN 1 ELSE 0 END) AS COLUMNS_WITHOUT_STATISTICS FROM INFORMATION_SCHEMA.COLUMN_STATISTICS WHERE TABLE_SCHEMA = '$u' GROUP BY TABLE_NAME ORDER BY TABLE_NAME"
    if [ "$3" = olap ]; then
      trq -U "$u" -c "SELECT TABLE_NAME, KEPT, SUM(R) AS ROWS_ FROM (SELECT TABLE_NAME, CASE WHEN ENCODING = 'ROW' THEN 'ROW' ELSE 'FROZEN' END AS KEPT, ROW_COUNT AS R FROM INFORMATION_SCHEMA.COLUMN_STORAGE WHERE TABLE_SCHEMA = '$u' AND ENCODING <> 'LENGTHS') AS T GROUP BY TABLE_NAME, KEPT ORDER BY TABLE_NAME, KEPT"
    fi
  } > "$f" 2>&1
}

# Turborel's own time trigger, CHECKPOINT.AFTER_MS at its default, starts
# its checkpoints, so the pacer only waits.
sys_ckpt_pace() { exec sleep infinity; }
# The checkpoints that began in a window, from the checkpoint_taken
# diagnostics of the server log.
sys_ckpt_count() {
  { grep '"event":"checkpoint_taken"' "$WORK/logs/turborel.log" || true; } | sed -E 's/.*"time":"([^"]+)".*/\1/' \
    | while read -r t; do date -d "$t" +%s.%N; done | awk -v a="$1" -v b="$2" '$1 >= a && $1 <= b {n++} END {print n + 0}'
}

# The analytic session runner, one persistent session over the native
# protocol with the Tcl client of the HammerDB fork.
#   sys_pass QUERY_DIR DB PASSES RESULT_DIR TIMEOUT_S
sys_pass() { TURBOREL_TM_DIR=$HAMMERDB/modules exec "$TCLSH" "$BENCH_ROOT/systems/turborel/qsession.tcl" "$TR_PORT" "$2" "$1" "$3" "$4" "$5"; }
# Each query once, untimed, its rows to RESULT_DIR/NAME.p1.
#   sys_rows QUERY_DIR DB RESULT_DIR TIMEOUT_S
sys_rows() { TURBOREL_TM_DIR=$HAMMERDB/modules "$TCLSH" "$BENCH_ROOT/systems/turborel/qsession.tcl" "$TR_PORT" "$2" "$1" 0 "$3" "$4"; }
