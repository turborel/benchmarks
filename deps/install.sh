#!/bin/bash
# The steps that build a pinned dependency of deps.toml, printed, or run
# with --run. Each build writes its commit to .bench-dep-commit in the
# installed directory, which ./bench check compares with the pin.
#   install.sh sysbench|hammerdb [--run]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
read -r REPO COMMIT < <(python3 -I "$ROOT/bench" dep "$1")
steps() {
case "$1" in
sysbench) cat <<STEPS
sudo apt-get install -y autoconf automake libtool pkg-config libpq-dev
git clone $REPO "\$HOME/sysbench-src" && cd "\$HOME/sysbench-src" && git checkout $COMMIT
./autogen.sh && ./configure --prefix="\$HOME/sysbench" --without-mysql --with-pgsql
make -j && make install
echo $COMMIT > "\$HOME/sysbench/.bench-dep-commit"
echo "export SYSBENCH=\$HOME/sysbench/bin/sysbench"
STEPS
;;
hammerdb) cat <<STEPS
sudo apt-get install -y build-essential p7zip-full zip unzip minizip zlib1g-dev libpq-dev libx11-dev libxft-dev libxss-dev
git clone $REPO "\$HOME/HammerDB-src" && cd "\$HOME/HammerDB-src" && git checkout $COMMIT
(cd Build/Bawt-2.1.0 && ./Build-Linux.sh x64 Setup/HammerDB-Linux.bawt update Tcl Tk pgtcl)
cp -a Build/BawtBuild/Linux/x64/Release/Distribution/HammerDB-* "\$HOME/HammerDB"
echo $COMMIT > "\$HOME/HammerDB/.bench-dep-commit"
echo "export HAMMERDB=\$HOME/HammerDB"
STEPS
;;
*) echo "no install steps for $1" >&2; exit 2;;
esac
}
if [ "${2:-}" = --run ]; then steps "$1" | bash -euo pipefail; else steps "$1"; fi
