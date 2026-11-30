# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# The ClickHouse adapter. Sourced by lib/common.sh when SYSTEM is
# clickhouse. The server is the single static binary, run with the
# suite's own config, and as its own clickhouse user when the suite runs
# as root.
CLICKHOUSE=${CLICKHOUSE:-$(command -v clickhouse 2>/dev/null || echo clickhouse)}
CH_PORT=${CH_PORT:-19000}
CH_HTTP_PORT=${CH_HTTP_PORT:-18123}
# The server's process name. The kernel keeps 15 characters of it, so
# clean.sh matches that much.
PROCNAMES="clickhouse clickhouse-server"
# Every run is fully durable. The tables sync each insert, part directory
# and merge by their own settings (the DDL), read from each table.
SYS_DURABILITY="table.fsync_after_insert=1 table.fsync_part_directory=1 table.min_rows_to_fsync_after_merge=1"

chq() { "$CLICKHOUSE" client --port "$CH_PORT" "$@"; }

sys_tools() { command -v "$CLICKHOUSE" >/dev/null || echo "$CLICKHOUSE"; }
sys_version() { "$CLICKHOUSE" local --version 2>/dev/null | grep -oE '[0-9]+(\.[0-9]+){3}' | head -1; }
sys_commit() { :; }
sys_conf() { echo "$BENCH_ROOT/systems/clickhouse/conf/analytic.xml"; }

# The ports the server listens on, the main one and a second or none, for SETTINGS.md.
sys_ports() { echo "$CH_PORT|$CH_HTTP_PORT"; }
# The config and its users file.
sys_conf_files() { sys_conf "$1"; echo "$BENCH_ROOT/systems/clickhouse/conf/analytic-users.xml"; }

sys_start() {
  local D=$1 CONF U PID
  CONF=$(sys_conf "$BENCHMARK")
  mkdir -p "$D" "$RUN/ch"
  sed "s#@DATA@#$D#g; s#@LOGS@#$WORK/logs#g; s#@TCP@#$CH_PORT#g; s#@HTTP@#$CH_HTTP_PORT#g" "$CONF" > "$RUN/ch/config.xml"
  sed "s#@THREADS@#$SERVER_N#g" "${CONF%.xml}-users.xml" > "$RUN/ch/users.xml"
  touch "$WORK/logs/clickhouse.log" "$WORK/logs/clickhouse.err.log"
  U=$(id -un)
  if [ "$(id -u)" = 0 ]; then
    id clickhouse >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin clickhouse
    chown -R clickhouse "$D" "$RUN/ch" "$WORK"/logs/clickhouse*.log; U=clickhouse
  fi
  CLICKHOUSE_WATCHDOG_ENABLE=0 nohup taskset -c "$SERVER_CPUS" bash -c "$(declare -f as_user); as_user clickhouse \"\$@\"" _ \
    "$CLICKHOUSE" server --config-file="$RUN/ch/config.xml" >>"$WORK/logs/clickhouse.out" 2>&1 </dev/null &
  wait_port "$CH_PORT" 600 || { tail -20 "$WORK/logs/clickhouse.err.log"; return 1; }
  PID=$(pgrep -u "$U" -x clickhouse | head -1 || true); [ -n "$PID" ] || PID=$(pgrep -u "$U" -x clickhouse-serv | head -1)
  state_write "$PID" "$(cat "/proc/$PID/comm")" "$(chq -q 'select version()')" "$CONF" "$D"
}
# The versions, read from the running server, as "key: value" lines
# (lib/srv.sh). version is what the plan's version must match, label is
# the short form on plots.
sys_versions() {
  local v
  v=$(chq -q 'select version()')
  echo "version: $v"
  echo "package: $(dpkg-query -W -f '${Package} ${Version}' clickhouse-server 2>/dev/null || echo "not a package, $(basename "$CLICKHOUSE")")"
  echo "client: $(chq --version 2>&1 | head -1)"
  echo "label: ClickHouse $v"
}
sys_stop() {
  kill -TERM "$PID" 2>/dev/null || true
  for _ in $(seq 1 6000); do kill -0 "$PID" 2>/dev/null || break; sleep 0.1; done
  ! kill -0 "$PID" 2>/dev/null || { echo "clickhouse $PID still running" >&2; return 1; }
}
sys_health() { [ "$(chq -q 'select 1')" = 1 ]; }
sys_relation_files() { find "$1/store" "$1/data" "$1/metadata" -type f 2>/dev/null || true; }
# The durability of the tables and the session settings a run depends on,
# from inside a client session. A table's own settings are in its
# engine_full, and a durability setting holds when every table of the
# database sets it, else its value says which tables do not.
sys_settings() {
  local k
  for k in fsync_after_insert fsync_part_directory min_rows_to_fsync_after_merge; do
    chq -q "SELECT 'setting table.$k', if(countIf(NOT match(engine_full, '$k = 1(,|$)')) = 0 AND count() > 0, '1', concat('not set on ', arrayStringConcat(groupArrayIf(name, NOT match(engine_full, '$k = 1(,|$)')), ' '), if(count() = 0, 'no table', ''))) FROM system.tables WHERE database = '${DB:-default}' AND engine LIKE '%MergeTree' FORMAT TSV" 2>&1 | sed 's/\t/: /'
  done
  chq -q "SELECT concat('setting ', name), value FROM system.settings WHERE name IN ('max_threads', 'use_query_condition_cache', 'use_uncompressed_cache') ORDER BY name FORMAT TSV" 2>&1 | sed 's/\t/: /'
}

sys_scalar() { chq -d "$1" -q "$2" 2>&1; }
sys_exec_file() { chq -d "$1" --multiquery < "$2"; }
sys_rows_file() { chq -d "$1" --multiquery --format PrettySpaceNoEscapes < "$2" 2>&1; }
sys_create_db() { chq -q "CREATE DATABASE $1"; }
# Bulk import of delimited text from stdin, or from a file given as $5.
# A CSV insert keeps leading spaces, which ClickHouse trims by default and
# dbgen's comments begin with.
sys_import() {
  if [ "$3" = tsv ]; then "$CLICKHOUSE" client --port "$CH_PORT" -d "$1" -q "INSERT INTO $2 FORMAT TSV" < "${5:-/dev/stdin}"
  else "$CLICKHOUSE" client --port "$CH_PORT" -d "$1" --format_csv_delimiter="$3" --input_format_csv_trim_whitespaces=0 -q "INSERT INTO $2 FORMAT CSV" < "${5:-/dev/stdin}"; fi
}
sys_count() { sys_scalar "$1" "SELECT count() FROM $2"; }
# After a load the merges are waited for. The tables sync every insert and
# merge (the DDL's settings).
sys_settle() {
  while [ "$(chq -q 'SELECT count() FROM system.merges')" != 0 ]; do sleep 10; done
  echo "merges done" > "$2"
}

# The queries write nothing, and ClickHouse has no log to checkpoint.
sys_ckpt_pace() { exec sleep infinity; }
sys_ckpt_count() { echo 0; }

# The analytic session runner, one HTTP connection kept alive.
#   sys_pass QUERY_DIR DB PASSES RESULT_DIR TIMEOUT_S
sys_pass() { exec python3 -I "$BENCH_ROOT/systems/clickhouse/qsession.py" "$CH_HTTP_PORT" "$2" "$1" "$3" "$4" "$5"; }
sys_rows() { python3 -I "$BENCH_ROOT/systems/clickhouse/qsession.py" "$CH_HTTP_PORT" "$2" "$1" 0 "$3" "$4"; }
