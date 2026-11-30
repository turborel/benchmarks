# shellcheck shell=bash disable=SC2034
# Sourced by lib/common.sh, whose callers read the variables set here.
# It sets no shell options, as a sourced file runs under its caller's.
# The PostgreSQL adapter. Sourced by lib/common.sh when SYSTEM is
# postgresql. The plan's version, such as 19.0, picks the major version's
# programs.
PG_MAJOR=${SYSTEM_VERSION%%.*}
PG_BIN=${PG_BIN:-/usr/lib/postgresql/$PG_MAJOR/bin}
PG_PORT=${PG_PORT:-15432}
PROCNAMES="postgres"
# PostgreSQL takes a checkpoint_timeout of 30 s at least, so a shorter
# window is not planned to hold a checkpoint (ckpt_into).
SYS_CKPT_MIN_PERIOD=30
# Every run is fully durable, so a session must report these.
SYS_DURABILITY="fsync=on synchronous_commit=on full_page_writes=on"

pgq() { as_user postgres "$PG_BIN/psql" -h "$RUN/pg" -p "$PG_PORT" -U postgres -v ON_ERROR_STOP=1 -qAtX "$@"; }

sys_tools() { local c; for c in "$PG_BIN/postgres" "$PG_BIN/psql" "$PG_BIN/pg_ctl" "$PG_BIN/initdb"; do command -v "$c" >/dev/null || echo "$c"; done; }
sys_version() { "$PG_BIN/postgres" --version | awk '{print $3}'; }
sys_commit() { :; }
# The config of a benchmark, by its driver where it has several.
sys_conf() { case "$1" in tpch) echo "$BENCH_ROOT/systems/postgresql/conf/tpch-${BENCH_DRIVER:-hammerdb}.conf";; *) echo "$BENCH_ROOT/systems/postgresql/conf/$1.conf";; esac; }

# PostgreSQL's shared memory in huge pages. The server says how many pages
# it needs for its configuration (shared_buffers and the rest of its shared memory),
# and that many are reserved before it starts and given back after it stops.
hugepages_for_pg() {
  local n
  n=$(as_user postgres "$PG_BIN/postgres" -D "$1" -c config_file="$2" -C shared_memory_size_in_huge_pages 2>/dev/null | tail -1)
  [[ "$n" =~ ^[0-9]+$ ]] || { echo "could not read shared_memory_size_in_huge_pages" >&2; return 1; }
  [ "$(id -u)" = 0 ] || { echo "huge pages need root to reserve ($n pages of 2 MiB)" >&2; return 1; }
  cat /proc/sys/vm/nr_hugepages > "$RUN/pg.hugepages.before"
  sysctl -q -w vm.nr_hugepages="$n"
  # The OS cache can hold the memory in pieces too small for huge pages. It
  # is dropped and memory compacted, then the reservation is tried again.
  # The run's prewarm fills the cache again after the start.
  if [ "$(awk '/HugePages_Total/{print $2}' /proc/meminfo)" -lt "$n" ]; then
    sync; echo 3 > /proc/sys/vm/drop_caches; echo 1 > /proc/sys/vm/compact_memory
    sysctl -q -w vm.nr_hugepages="$n"
  fi
  [ "$(awk '/HugePages_Total/{print $2}' /proc/meminfo)" -ge "$n" ] || {
    echo "only $(awk '/HugePages_Total/{print $2}' /proc/meminfo) of $n huge pages could be reserved" >&2
    sysctl -q -w vm.nr_hugepages="$(cat "$RUN/pg.hugepages.before")"; rm -f "$RUN/pg.hugepages.before"; return 1; }
}
# The ports the server listens on, the main one and a second or none, for SETTINGS.md.
sys_ports() { echo "$PG_PORT|"; }
sys_conf_files() { sys_conf "$1"; }

sys_start() {
  local D=$1 CONF PID
  CONF=$(sys_conf "$BENCHMARK")
  if [ ! -e "$D/PG_VERSION" ]; then
    mkdir -p "$D"; [ "$(id -u)" = 0 ] && chown postgres "$D"
    as_user postgres "$PG_BIN/initdb" -D "$D" -U postgres --auth=trust -E UTF8 --locale=C > "$WORK/logs/pg-initdb.log"
  fi
  hugepages_for_pg "$D" "$CONF"
  mkdir -p "$RUN/pg"; touch "$WORK/logs/pg.log"
  [ "$(id -u)" = 0 ] && chown postgres "$RUN/pg" "$WORK/logs/pg.log"
  # CKPT_PERIOD, half the unit's timed window, sets checkpoint_timeout and
  # checkpoint_warning for the run, so the config's values are those of the
  # full plans. PostgreSQL takes 30 s at least.
  local ck=""
  [ -n "${CKPT_PERIOD:-}" ] && ck="-c checkpoint_timeout=$(( CKPT_PERIOD < 30 ? 30 : CKPT_PERIOD ))s -c checkpoint_warning=$(( CKPT_PERIOD < 30 ? 30 : CKPT_PERIOD ))s"
  [ -n "${PG_GATHER:-}" ] && ck="$ck -c max_parallel_workers_per_gather=$PG_GATHER"
  taskset -c "$SERVER_CPUS" bash -c "$(declare -f as_user); as_user postgres \"\$@\"" _ "$PG_BIN/pg_ctl" -D "$D" -w -t 3600 \
    -o "-c config_file=$CONF -c port=$PG_PORT -c unix_socket_directories=$RUN/pg $ck" -l "$WORK/logs/pg.log" start >/dev/null
  PID=$(head -1 "$D/postmaster.pid")
  state_write "$PID" postgres "$(sys_version)" "$CONF" "$D"
}
sys_stop() {
  as_user postgres "$PG_BIN/pg_ctl" -D "$DATADIR" -w -t 3600 -m fast stop >/dev/null
  if [ -f "$RUN/pg.hugepages.before" ]; then sysctl -q -w vm.nr_hugepages="$(cat "$RUN/pg.hugepages.before")"; rm -f "$RUN/pg.hugepages.before"; fi
}
sys_health() { [ "$(pgq -c 'select 1')" = 1 ]; }
# The versions, read from the running server, as "key: value" lines
# (lib/srv.sh). version is what the plan's version must match, label is
# the short form on plots.
sys_versions() {
  local v
  v=$(pgq -c 'show server_version' | awk '{print $1}')
  echo "version: $v"
  echo "server: $(pgq -c 'select version()')"
  echo "package: $(dpkg-query -W -f '${Package} ${Version}' "postgresql-$PG_MAJOR" 2>/dev/null || echo 'not a package')"
  echo "configure: $("$PG_BIN/pg_config" --configure 2>/dev/null || echo 'no pg_config')"
  echo "client: $("$PG_BIN/psql" --version), libpq $(dpkg-query -W -f '${Version}' libpq5 2>/dev/null || echo unknown)"
  echo "label: PostgreSQL $v"
}

# The table and index files of a data directory, never the WAL.
sys_relation_files() { find "$1/base" "$1/global" -type f; }
# The settings a run depends on, from inside a client session.
sys_settings() {
  pgq -F ': ' -c "select 'setting ' || name, setting || coalesce(unit, '') from pg_settings where name in ('fsync', 'synchronous_commit', 'full_page_writes', 'wal_sync_method', 'huge_pages', 'huge_pages_status', 'shared_buffers', 'checkpoint_timeout', 'max_wal_size', 'work_mem', 'max_parallel_workers_per_gather') order by name" 2>&1
}

# The SQL client. A benchmark's tables are in their own database.
sys_scalar() { pgq -d "$1" -c "$2" 2>&1; }
sys_exec_file() { pgq -d "$1" -f "$2"; }
sys_rows_file() { pgq -d "$1" -F ' | ' -f "$2" 2>&1; }
sys_create_db() { pgq -c "create database $1"; }
# Bulk import from stdin, or from a file given as $5, by COPY in text
# format. The batch size is not used, as COPY streams.
sys_import() {
  local d=$3; [ "$d" = tsv ] && d='\t'
  pgq -d "$1" -c "copy $2 from stdin with (format text, delimiter E'$d')" < "${5:-/dev/stdin}"
}
sys_count() { sys_scalar "$1" "select count(*) from $2"; }
# PostgreSQL gathers its statistics by VACUUM ANALYZE after a load.
sys_settle() { pgq -d "$1" -c "vacuum analyze"; echo "vacuum analyze done" > "$2"; }

# PostgreSQL's own time trigger, checkpoint_timeout in the config, takes the
# checkpoints, so the pacer only waits.
sys_ckpt_pace() { exec sleep infinity; }
# The checkpoints that began in a window, from the log_checkpoints lines,
# then "wal N", those the WAL size trigger began. The rule expects none.
sys_ckpt_count() {
  awk '/LOG:  checkpoint starting: (time|wal|immediate)/ {w = ($0 ~ /starting: [a-z ]*wal/) ? 1 : 0; print $1 " " $2 " " $3 "|" w}' "$WORK/logs/pg.log" \
    | while IFS='|' read -r t w; do echo "$(date -d "$t" +%s.%N) $w"; done \
    | awk -v a="$1" -v b="$2" '$1 >= a && $1 <= b {n++; w += $2} END {print n + 0, "wal", w + 0}'
}

# Each query once, untimed, its rows to RESULT_DIR/NAME.p1 as CSV. psql
# writes NULL as a sentinel drawn for the call, and lib/csvnull.py rewrites
# the rows in the form every runner writes.
#   sys_rows QUERY_DIR DB RESULT_DIR TIMEOUT_S
sys_rows() {
  local f n rc=0 null
  mkdir -p "$3"; null=$(python3 -I -c 'import secrets; print("NULL-" + secrets.token_hex(16))')
  for f in "$1"/q*.sql; do
    n=$(basename "$f" .sql)
    if ! { echo "set statement_timeout = '${4}s';"; cat "$f"; echo ";"; } | pgq -d "$2" --csv -P "null=$null" -q > "$3/$n.raw" \
        || ! python3 -I "$BENCH_ROOT/lib/csvnull.py" "$null" < "$3/$n.raw" > "$3/$n.p1"; then
      echo "$n failed"; rc=1
    fi
    rm -f "$3/$n.raw"
  done
  return $rc
}
