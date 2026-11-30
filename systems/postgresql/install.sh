#!/bin/bash
# The steps that install PostgreSQL VERSION from the project's own apt
# repository (PGDG), printed, or run with --run. VERSION is major.minor;
# the package is VERSION-1.pgdgRELEASE+1 for the Ubuntu release the steps
# run on, or PG_PACKAGE names another. The suite runs its own server, so
# the packaged one is stopped.
#   install.sh VERSION [--run]
set -euo pipefail
V=${1:?version}; M=${V%%.*}
PKG=${PG_PACKAGE:-$V-1.pgdg$(lsb_release -rs 2>/dev/null || echo RELEASE)+1}
steps() {
cat <<STEPS
sudo apt-get install -y lsb-release ca-certificates curl
sudo install -d /usr/share/postgresql-common/pgdg
sudo curl -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc https://www.postgresql.org/media/keys/ACCC4CF8.asc
echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt \$(lsb_release -cs)-pgdg main" | sudo tee /etc/apt/sources.list.d/pgdg.list
sudo apt-get update
sudo apt-get install -y postgresql-$M=$PKG postgresql-client-$M=$PKG libpq-dev
sudo systemctl disable --now postgresql
echo "export PG_BIN=/usr/lib/postgresql/$M/bin"
STEPS
}
if [ "${2:-}" = --run ]; then steps | bash -euo pipefail; else steps; fi
