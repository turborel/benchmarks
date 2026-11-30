#!/bin/bash
# The steps that fetch ClickHouse VERSION, the static binary from the
# project's package site, printed, or run with --run. The archive must be
# the one deps.toml pins, by its SHA-256, which is checked before it is
# unpacked. The suite runs its own server with its own config, so no
# service is installed.
#   install.sh VERSION [--run]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
V=${1:?version}
read -r PV URL SHA < <(python3 -I -c 'import sys, tomllib; d = tomllib.load(open(sys.argv[1], "rb"))["clickhouse-tgz"]; print(d["version"], d["url"], d["sha256"])' "$ROOT/deps.toml")
[ "$V" = "$PV" ] || { echo "deps.toml pins ClickHouse $PV, not $V; pin its archive there first" >&2; exit 2; }
F=${URL##*/}
steps() {
cat <<STEPS
curl -sSfO $URL
echo "$SHA  $F" | sha256sum -c -
tar xzf $F
echo "export CLICKHOUSE=\$PWD/clickhouse-common-static-$V/usr/bin/clickhouse"
STEPS
}
# The steps run from an argument, not a pipe, so no step reads the rest of
# them as its input.
if [ "${2:-}" = --run ]; then bash -euo pipefail -c "$(steps)"; else steps; fi
