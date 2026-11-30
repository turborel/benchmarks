#!/bin/bash
# The steps that install PostgreSQL VERSION from the project's own apt
# repository (PGDG), printed, or run with --run. VERSION is major.minor.
# The package is VERSION-1.pgdgRELEASE+1 for the Ubuntu release the steps
# run on, or PG_PACKAGE names another. lsb-release comes first, as the
# release is read with lsb_release. The suite runs its own server, so a
# packaged one that systemd started is stopped.
#   install.sh VERSION [--run]
set -euo pipefail
V=${1:?version}; M=${V%%.*}
steps() {
cat <<STEPS
SUDO=\$([ "\$(id -u)" = 0 ] || echo sudo)
\$SUDO apt-get update
\$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y lsb-release ca-certificates curl
PKG=${PG_PACKAGE:-$V-1.pgdg\$(lsb_release -rs)+1}
\$SUDO install -d /usr/share/postgresql-common/pgdg
\$SUDO curl -sSfo /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc https://www.postgresql.org/media/keys/ACCC4CF8.asc
echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt \$(lsb_release -cs)-pgdg main" | \$SUDO tee /etc/apt/sources.list.d/pgdg.list
\$SUDO apt-get update
\$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y postgresql-$M=\$PKG postgresql-client-$M=\$PKG libpq-dev
if [ -d /run/systemd/system ]; then \$SUDO systemctl disable --now postgresql; fi
echo "export PG_BIN=/usr/lib/postgresql/$M/bin"
STEPS
}
# The steps run from an argument, not a pipe, so no step reads the rest of
# them as its input.
if [ "${2:-}" = --run ]; then bash -euo pipefail -c "$(steps)"; else steps; fi
