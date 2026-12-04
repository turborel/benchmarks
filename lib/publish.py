#!/usr/bin/env python3
"""A run's results made fit to commit, and the check that no committed
result names the machine it ran on (RULES.md D7, R-SAFE-1).

    python3 lib/publish.py check [--staged] [PATH ...]
    python3 lib/publish.py pack RUN_DIR

check reads each file given, each file under each directory given, or
with no path every file git tracks under results/, and with --staged the
files of results/ staged for the next commit. It prints each finding as
the file, the line and what was found, never the value itself, and exits
1 when there is any. A gzipped file is read through its compression.
pack gzips every file of a run over PACK_OVER bytes, logs aside.

The check finds an IPv4 or IPv6 address, a MAC address or a UUID, this
machine's host name and short host name and each name in
BENCH_HOST_NAMES (words split by spaces), and a path under /root or a
user's directory under /home. The loopback and unspecified addresses
name no machine and stand, as a server's listen setting gives them. A
dotted quad the run's manifest records as a version, such as a four part
release number, stands too. A file of a rows directory holds a query's
answer over a public dataset, whose values may be shaped like addresses,
so only names and paths are looked for there, and so in a binary file,
such as a plot's PNG, whose bytes fall into address shapes by chance. A
file is binary, as git tells, when its first 8 KiB hold a NUL byte.

This module is the runner's alone and decides nothing a unit measures,
so lib/fingerprint.py leaves it out of the measured files.
"""
import gzip
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from hosts import collect  # noqa: E402

# Files over 10 MB are gzipped. The large files of a run are query rows
# and monitor logs, which gzip makes several times smaller, so a clone of
# the results stays small, while the many small files stay plain to read
# on GitHub. gzip is read back by Python's standard library (D8) and by
# zcat, where zstd would need a module the suite does not have.
PACK_OVER = 10 * 2**20
# GitHub refuses a file over 100 MiB, so a packed file still over it goes
# to Git LFS (README.md).
GITHUB_LIMIT = 100 * 2**20
# What a run keeps beside its results that never goes to git (.gitignore).
UNPUBLISHED = ('logs', 'units.log')
# The files the runner and a reader open first stay plain, whatever their size.
PLAIN = ('manifest.json', 'plan.toml', 'SETTINGS.md')

IPV4 = collect.IPV4
IPV6 = collect.IPV6
MAC = collect.MAC
UUID = collect.UUID
HOME = re.compile(r'(?<![\w.~-])/(?:home/[A-Za-z0-9._-]+|root(?![\w.-]))')
QUAD = re.compile(r'^(?:\d{1,3}\.){3}\d{1,3}$')


def unpublished(rel):
    """Whether a path inside a run directory is one git never keeps."""
    return rel.split('/')[0] in UNPUBLISHED


# --- pack ---------------------------------------------------------------------

def gz_write(src, dst):
    """gzip src into dst, the same bytes for the same input, as no name and
    no time go into the header, so a run packed again changes nothing."""
    with open(src, 'rb') as fi, open(dst, 'wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, compresslevel=9, mtime=0) as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)


def pack(run_dir):
    """Gzip each file of a run over PACK_OVER as NAME.gz in its place, logs
    aside. Returns the packed paths and those still over GITHUB_LIMIT."""
    packed, big = [], []
    for root, dirs, files in os.walk(run_dir):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, run_dir)
            if unpublished(rel) or rel in PLAIN or f.endswith('.gz') or os.path.islink(p) or os.path.getsize(p) <= PACK_OVER:
                continue
            gz_write(p, p + '.gz')
            os.remove(p)
            packed.append(rel)
            if os.path.getsize(p + '.gz') > GITHUB_LIMIT:
                big.append(rel + '.gz')
    return packed, big


def unpack_tree(src, dst):
    """Copy a run's directory tree, each packed NAME.gz written back as
    NAME, so every reader of a copied run sees the files the run wrote."""
    shutil.copytree(src, dst, symlinks=True)
    for root, _, files in os.walk(dst):
        for f in files:
            p = os.path.join(root, f)
            if f.endswith('.gz') and not os.path.islink(p) and not os.path.exists(p[:-3]):
                with gzip.open(p, 'rb') as fi, open(p[:-3], 'wb') as fo:
                    shutil.copyfileobj(fi, fo, 1 << 20)
                os.remove(p)


# --- check --------------------------------------------------------------------

def host_names():
    """The names that would name this machine, and those BENCH_HOST_NAMES
    adds, such as the bench servers' own names on the machine that
    commits their results."""
    h = socket.gethostname()
    names = {h, h.split('.')[0]} | set(os.environ.get('BENCH_HOST_NAMES', '').split())
    return sorted(n for n in names if n and n.lower() != 'localhost')


def versions_of(m, under=False, key=''):
    """The dotted quads a manifest records as versions, under a key that
    names a version or under the tools, the host record left out."""
    out = set()
    if isinstance(m, dict):
        for k, v in m.items():
            if k != 'host':
                out |= versions_of(v, under or k == 'tools' or 'version' in k, k)
    elif isinstance(m, list):
        for v in m:
            out |= versions_of(v, under, key)
    elif isinstance(m, str) and under:
        out |= {x for x in re.findall(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])', m)}
    return out


def run_versions(path, cache):
    """The versions recorded by the manifest of the run a file belongs to,
    the nearest directory above it that holds a manifest.json."""
    d = os.path.dirname(os.path.abspath(path))
    while d and d != os.path.dirname(d):
        if d in cache:
            return cache[d]
        mp = os.path.join(d, 'manifest.json')
        if os.path.exists(mp):
            try:
                cache[d] = versions_of(json.load(open(mp)))
            except (OSError, ValueError):
                cache[d] = set()
            return cache[d]
        d = os.path.dirname(d)
    return set()


def standing_address(s, versions):
    """Whether an address-shaped value names no machine, as loopback,
    unspecified or a recorded version."""
    if s in versions:
        return True
    try:
        a = ipaddress.ip_address(s.split('%')[0])
    except ValueError:
        return True
    return a.is_loopback or a.is_unspecified


def read_text(path):
    """A file's text, through gzip for a .gz, each byte as one character,
    so any byte reads and offsets stay byte offsets."""
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rb') as f:
        return f.read().decode('latin-1')


def scan(text, rows, versions, names):
    """The findings in one file's text, as (line, what), only names and
    paths when rows is true."""
    found = []
    pats = [(HOME, 'a home directory path')]
    if names:
        alt = '|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        pats.append((re.compile(r'(?<![A-Za-z0-9-])(?:%s)(?![A-Za-z0-9-])' % alt, re.I), 'the host name'))
    if not rows:
        pats += [(IPV4, 'an IPv4 address'), (MAC, 'a MAC address'), (UUID, 'a UUID'), (IPV6, 'an IPv6 address')]
    for pat, what in pats:
        for m in pat.finditer(text):
            v = m.group(0)
            if what == 'an IPv4 address' and standing_address(v, versions):
                continue
            if what == 'an IPv6 address' and (not collect.is_ipv6(v) or standing_address(v, versions)):
                continue
            found.append((text.count('\n', 0, m.start()) + 1, what))
    return found


def in_rows(path):
    return 'rows' in os.path.normpath(path).split(os.sep)[:-1]


def check(paths, names=None):
    """The findings in the files at paths, as (path, line, what)."""
    names = host_names() if names is None else names
    cache, out = {}, []
    for p in paths:
        if not os.path.isfile(p) or os.path.islink(p):
            continue
        text = read_text(p)
        for line, what in scan(text, in_rows(p) or '\0' in text[:8192], run_versions(p, cache), names):
            out.append((p, line, what))
    return out


def files_under(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not (root == p and d in UNPUBLISHED))
                out += [os.path.join(root, f) for f in sorted(files) if not (root == p and f in UNPUBLISHED)]
        else:
            out.append(p)
    return out


def git_files(staged):
    args = ['diff', '--cached', '--name-only', '--diff-filter=ACMR', '-z'] if staged else ['ls-files', '-z']
    r = subprocess.run(['git', '-C', ROOT] + args + ['--', 'results'], capture_output=True, check=True)
    return [os.path.join(ROOT, p) for p in r.stdout.decode().split('\0') if p]


def report(found):
    for p, line, what in sorted(found):
        ap = os.path.abspath(p)
        print('%s:%d: %s' % (os.path.relpath(ap, ROOT) if ap.startswith(ROOT + os.sep) else p, line, what))
    if found:
        print('%d finding%s; a result names no machine (RULES.md R-SAFE-1)' % (len(found), '' if len(found) == 1 else 's'))
    return 1 if found else 0


def main(argv):
    if argv[:1] == ['pack'] and len(argv) == 2:
        packed, big = pack(argv[1])
        for p in packed:
            print('packed %s' % p)
        for p in big:
            print('%s is over GitHub\'s 100 MiB limit even packed; track it with Git LFS' % p)
        return 1 if big else 0
    if argv[:1] == ['check']:
        rest = argv[1:]
        staged = '--staged' in rest
        rest = [x for x in rest if x != '--staged']
        return report(check(files_under(rest) if rest else git_files(staged)))
    sys.stderr.write(__doc__.split('\n\n')[1] + '\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
