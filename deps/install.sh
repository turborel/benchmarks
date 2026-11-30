#!/bin/bash
# The steps that build a pinned dependency of deps.toml, printed, or run
# with --run. Each build writes its commit to .bench-dep-commit in the
# installed directory, which ./bench check compares with the pin. The
# steps start from a bare Ubuntu, so they install git and the compiler
# too, and use sudo only when not run as root. HammerDB's pgtcl build takes
# PG_CONFIG as the directory that holds pg_config. Its final stage opens Tk
# to build the GUI image, so it runs under a virtual display, and packs the
# release from every library it names, the Python ones among them. The
# install is its development tree, unpacked, which keeps the drivers and
# modules as files, as the suite reads them.
#   install.sh sysbench|hammerdb [--run]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
read -r REPO COMMIT < <(python3 -I "$ROOT/bench" dep "$1")
steps() {
# shellcheck disable=SC2016 # printed for the steps to run, not expanded here
echo 'SUDO=$([ "$(id -u)" = 0 ] || echo sudo)'
case "$1" in
sysbench) cat <<STEPS
\$SUDO apt-get update
\$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y git build-essential autoconf automake libtool pkg-config libpq-dev
git clone $REPO "\$HOME/sysbench-src" && cd "\$HOME/sysbench-src" && git checkout $COMMIT
./autogen.sh && ./configure --prefix="\$HOME/sysbench" --without-mysql --with-pgsql
make -j"\$(nproc)" && make install
echo $COMMIT > "\$HOME/sysbench/.bench-dep-commit"
echo "export SYSBENCH=\$HOME/sysbench/bin/sysbench SYSBENCH_SHARE=\$HOME/sysbench/share/sysbench"
STEPS
;;
hammerdb) cat <<STEPS
\$SUDO apt-get update
\$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y git build-essential p7zip-full zip unzip minizip zlib1g-dev libpq-dev libx11-dev libxft-dev libxss-dev xvfb python3-dev
git clone $REPO "\$HOME/HammerDB-src" && cd "\$HOME/HammerDB-src" && git checkout $COMMIT
(cd Build/Bawt-2.1.0 && PG_CONFIG=\$(dirname "\$(command -v pg_config)") xvfb-run -a ./Build-Linux.sh x64 Setup/HammerDB-Linux.bawt update Tcl TclS Tk TkS tclpy tclpyS pgtcl)
mkdir -p "\$HOME/HammerDB" && tar -xzf Build/BawtBuild/Linux/x64/Release/Distribution/HammerDB-*-Dev-Linux.tar.gz -C "\$HOME/HammerDB" --strip-components=1
echo $COMMIT > "\$HOME/HammerDB/.bench-dep-commit"
echo "export HAMMERDB=\$HOME/HammerDB HAMMERDB_SRC=\$HOME/HammerDB-src"
STEPS
;;
*) echo "no install steps for $1" >&2; exit 2;;
esac
}
# The steps run from an argument, not a pipe, so no step reads the rest of
# them as its input.
if [ "${2:-}" = --run ]; then bash -euo pipefail -c "$(steps "$1")"; else steps "$1"; fi
