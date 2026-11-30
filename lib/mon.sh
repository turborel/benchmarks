#!/bin/bash
# Run a client command on CLIENT_CPUS with monitors sampling each second.
#   mon.sh OUT -- COMMAND...
# OUT gets client.log (the command's output), vmstat.log, iostat.log,
# pidstat.log, mpstat.log, server.conf and manifest.txt (the machine,
# versions, the settings the server reports from inside a client session,
# the command, its start, end and exit code). MON_CAP (seconds, default
# 7200) bounds the command. Past it the command is stopped, and killed 60 s
# later if still running.
set -euo pipefail
source "$(dirname "$0")/common.sh"
OUT=$1; shift; [ "$1" = -- ] && shift
CAP=${MON_CAP:-7200}
[ -f "$RUN/$SYSTEM.state" ] || { echo "mon.sh: no $SYSTEM server is running" >&2; exit 1; }
mkdir -p "$OUT"
# The server's state, PID among it, as sys_start wrote it.
# shellcheck source=/dev/null
source "$RUN/$SYSTEM.state"
# shellcheck disable=SC2153 # PID comes from the state file
kill -0 "$PID" 2>/dev/null || { echo "mon.sh: the $SYSTEM server (pid $PID) is gone" >&2; exit 1; }
{
  echo "system:      $SYSTEM"; echo "version:     $VERSION"
  [ -n "$COMMIT" ] && echo "commit:      $COMMIT"
  echo "benchmark:   $BENCHMARK"
  echo "conf_file:   $(public_path "$CONFFILE")"; echo "data_dir:    $(public_path "$DATADIR")"
  echo "server_cpus: $(cpu_expand "$SERVER_CPUS" | paste -sd, -)"; echo "client_cpus: $(cpu_expand "$CLIENT_CPUS" | paste -sd, -)"
  echo "kernel:      $(uname -r)"
  echo "cmdline:     $(python3 -I "$BENCH_ROOT/hosts/collect.py" --cmdline)"
  echo "cpu:         $(lscpu | awk -F: '/Model name/{gsub(/^ +/,"",$2);print $2; exit}')"
  echo "governor:    $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)"
  echo "mem_gb:      $(free -g | awk '/Mem:/{print $2}')"
  echo "hugepages:   $(awk '/HugePages_Total/{t=$2} /HugePages_Free/{f=$2} END{print t" reserved, "t-f" in use"}' /proc/meminfo)"
  echo "fs:          $(python3 -I "$BENCH_ROOT/hosts/collect.py" --mount "$WORK")"
  echo "disk:        $DISK $(xargs < "/sys/block/$DISK/device/model" 2>/dev/null)"
  echo "prewarm:     $(cat "$RUN/$SYSTEM.prewarm" 2>/dev/null || echo none)"
  sys_settings
  echo "command:     $(for a in "$@"; do case "$a" in /*) public_path "$a";; *) echo "$a";; esac; done | paste -sd' ')"
  echo "started_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$OUT/manifest.txt"
durability_check "$OUT/manifest.txt" || exit 1
cp "$CONFFILE" "$OUT/server.conf"
# The sysstat tools print ISO times in the C locale, so the logs parse the
# same anywhere. Each monitor runs as a direct child, so $! is the monitor
# itself, and dies with this script even if the script is killed outright.
export LC_ALL=C S_TIME_FORMAT=ISO
MON=(setpriv --pdeathsig KILL taskset -c "$CLIENT_CPUS")
"${MON[@]}" pidstat -urd -h -C "^${PROCNAME}\$" 1 > "$OUT/pidstat.log" 2>&1 & P1=$!
"${MON[@]}" iostat -x -t -y -m "$DISK" 1 > "$OUT/iostat.log" 2>&1 & P2=$!
"${MON[@]}" vmstat -t -w -n 1 > "$OUT/vmstat.log" 2>&1 & P3=$!
"${MON[@]}" mpstat -P ALL 1 > "$OUT/mpstat.log" 2>&1 & P4=$!
CPID=
stopmon() {
  kill $P1 $P2 $P3 $P4 2>/dev/null || true; wait $P1 $P2 $P3 $P4 2>/dev/null || true
  # The first line of each sysstat log names the machine, so it is dropped.
  for f in pidstat iostat mpstat; do sed -i '1{/^Linux /d}' "$OUT/$f.log"; done
}
# A signal stops the monitors and the client and ends this script at once.
# The client runs in the background and is waited for, so bash takes the
# signal while it runs instead of after it.
trap 'stopmon; [ -n "$CPID" ] && kill -TERM "$CPID" 2>/dev/null; exit 143' TERM INT HUP
trap 'stopmon' EXIT
T0=$(ts); echo "epoch_start: $T0" >> "$OUT/manifest.txt"
# timeout dies with this script (pdeathsig), and in the foreground it
# passes the client its terminal signals, so neither is left behind.
setpriv --pdeathsig KILL timeout --foreground --kill-after=60 "$CAP" taskset -c "$CLIENT_CPUS" "$@" > "$OUT/client.log" 2>&1 &
CPID=$!
set +e; wait "$CPID"; RC=$?; set -e
CPID=
T1=$(ts); stopmon; trap - EXIT
{ echo "epoch_end:   $T1"; echo "exit_code:   $RC"; } >> "$OUT/manifest.txt"
[ "$RC" = 124 ] && echo "mon.sh: $* ran past MON_CAP $CAP s and was stopped" >&2
kill -0 "$PID" 2>/dev/null || { echo "mon.sh: the $SYSTEM server (pid $PID) died during the run" >&2; exit 1; }
exit $RC
