#!/bin/bash
# The steps that fetch ClickHouse VERSION, the static binary from the
# project's package site, printed, or run with --run. The suite runs its
# own server with its own config, so no service is installed.
#   install.sh VERSION [--run]
set -euo pipefail
V=${1:?version}; A=${CH_ARCH:-amd64}
steps() {
cat <<STEPS
curl -sSfO https://packages.clickhouse.com/tgz/stable/clickhouse-common-static-$V-$A.tgz
tar xzf clickhouse-common-static-$V-$A.tgz
echo "export CLICKHOUSE=\$PWD/clickhouse-common-static-$V/usr/bin/clickhouse"
STEPS
}
if [ "${2:-}" = --run ]; then steps | bash -euo pipefail; else steps; fi
