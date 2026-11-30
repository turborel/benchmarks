#!/bin/bash
# The install proved from a bare Ubuntu 24.04, as a new user of the suite
# would run it. The official ubuntu-base rootfs, checked by its SHA-256, is
# unpacked in DIR and entered as the mapped root of an unprivileged user
# namespace, so neither root nor a container runtime is needed. The suite
# checkout is mounted read-only at /suite, inside.sh runs every install
# step there and logs each as "=== ok NAME" or "=== FAIL NAME", and the log
# goes to DIR/prove.log. The rootfs is removed at the end. It takes a C
# compiler, curl, unshare and some 20 GB free in DIR.
#   tests/install/prove.sh DIR
set -euo pipefail
URL=https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-amd64.tar.gz
SHA=e77b6f10c2590cef872b33ee9f635a0e3fd1f57fb074c0e52b5c7f56147a0c86
[ $# -eq 1 ] || { sed -n 2,10p "$0" >&2; exit 2; }
H=$(cd "$(dirname "$0")" && pwd) S=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$1"; D=$(cd "$1" && pwd) R=$1/root
T=$D/$(basename "$URL")
[ -f "$T" ] || curl -sSfo "$T" "$URL"
echo "$SHA  $T" | sha256sum -c --quiet -
[ ! -e "$R" ] || unshare -r rm -rf "$R"
# The one mapped user can own no other ids, so the files are all its own.
mkdir "$R"; unshare -r tar xzf "$T" -C "$R" --no-same-owner --exclude='dev/*'
gcc -O2 -shared -fPIC -o "$R/opt/shim.so" "$H/shim.c"
echo /opt/shim.so > "$R/etc/ld.so.preload"
echo 'APT::Sandbox::User "root";' > "$R/etc/apt/apt.conf.d/99sandbox"
# No service starts inside, and PostgreSQL's package makes no cluster.
printf '#!/bin/sh\nexit 101\n' > "$R/usr/sbin/policy-rc.d"; chmod +x "$R/usr/sbin/policy-rc.d"
mkdir -p "$R/etc/postgresql-common/createcluster.d" "$R/suite"
echo "create_main_cluster = false" > "$R/etc/postgresql-common/createcluster.d/no-main.conf"
cp /etc/resolv.conf "$R/etc/resolv.conf"; cp "$H/inside.sh" "$R/opt/inside.sh"
rc=0
# The inner script takes its paths as arguments, so it is single-quoted.
# shellcheck disable=SC2016
unshare -r -m -p -f --kill-child bash -c '
set -e
R=$1 S=$2
mount --rbind /dev "$R/dev"; mount --rbind /sys "$R/sys"; mount -t proc proc "$R/proc"
mount --bind "$S" "$R/suite"; mount -o remount,bind,ro "$R/suite"
mount -t tmpfs tmpfs "$R/tmp"
exec chroot "$R" /usr/bin/env -i HOME=/root PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 bash /opt/inside.sh
' _ "$R" "$S" > "$D/prove.log" 2>&1 || rc=$?
unshare -r rm -rf "$R"
grep '^=== \(ok\|FAIL\)' "$D/prove.log"
! grep -q '^=== FAIL' "$D/prove.log" && [ $rc -eq 0 ]
