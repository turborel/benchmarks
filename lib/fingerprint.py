"""The measurement fingerprint of the suite, the files of a checkout that
decide what a run measures, and the check that two suite commits measure
alike (RULES.md D7).

A run may stand beside another run, reused into it or compared with it,
when the files that decide what both measured are the same, though the
suite's commit differs. Those files are the measured set.
  lib/, every helper a unit runs, but for the Python the runner alone
    imports (LIB_UNMEASURED), which writes documents, makes these checks
    or packs and checks the files a run commits.
  benchmarks/B/ of the benchmark, its workload, steps, queries, texts and
    checks, but for its settings notes and sources, the rows check's
    expected file, and the directories of its other drivers.
  systems/S/ of each system, its adapter, configs, install steps and
    clients, and its hooks and texts of the benchmark, but for meta.toml,
    settings.toml and sources.md, which only plots and SETTINGS.md read,
    and its hooks and texts of other benchmarks and other drivers.
  deps.toml, by the tables of the pins the benchmark runs alone.
The runner itself, the plots, the host collector, the documents and the
tests are not in it. The runner's part in a measurement is the unit list,
whose names, arguments and caps the workload gives, and the checks it
makes again for every reuse and comparison.

A run records the fingerprint of the files it ran in its manifest
(suite.fingerprint), one hash for the shared files and one for each
system. A manifest without one, from before it was kept, is checked by
the files git finds changed between the two commits.
"""
import hashlib
import json
import os
import subprocess
import tomllib

# The rule's version. A fingerprint made by another rule is not compared
# by its hash, and the two commits are compared by git instead.
RULE = 1
LIB_UNMEASURED = {'lib/settings_md.py', 'lib/fingerprint.py', 'lib/comparable.py', 'lib/publish.py'}
BENCH_UNMEASURED = {'settings.toml', 'sources.md', 'expected.txt'}
SYSTEM_UNMEASURED = {'meta.toml', 'settings.toml', 'sources.md'}


def measured(path, bench, driver, drivers, systems):
    """Whether a file of the suite, by its path from the root, decides what
    a run of bench with driver measures on systems. drivers are the
    benchmark's drivers, whose directories but the driver's are left out."""
    p = path.split('/')
    if p[0] == 'lib':
        return path not in LIB_UNMEASURED and '__pycache__' not in p
    if '__pycache__' in p or len(p) < 3:
        return False
    if p[0] == 'benchmarks' and p[1] == bench:
        rest = p[2:]
        if len(rest) == 1:
            return rest[0] not in BENCH_UNMEASURED
        if rest[0] in drivers and rest[0] != driver:
            return False
        return rest[-1] != 'sources.md'
    if p[0] == 'systems' and p[1] in systems:
        rest = p[2:]
        if len(rest) == 1:
            return rest[0] not in SYSTEM_UNMEASURED
        if rest[0] != 'bench':
            return True
        if len(rest) == 2:
            return rest[1] == bench + '.sh'
        if rest[1] != bench:
            return False
        return not (len(rest) > 3 and rest[2] in drivers and rest[2] != driver)
    return False


def roots(bench, systems):
    """The directories the measured set lies in, for git."""
    return ['lib', 'benchmarks/' + bench] + ['systems/' + s for s in sorted(systems)]


def git(root, *args):
    try:
        r = subprocess.run(['git', '-C', root] + list(args), capture_output=True)
    except OSError:
        return None
    return r.stdout if r.returncode == 0 else None


def blob(data):
    """The git blob hash of a file's bytes."""
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def deps_part(text, deps):
    """The pins of deps.toml that the run uses, as one canonical text."""
    d = tomllib.loads(text) if text else {}
    return json.dumps({k: d.get(k) for k in sorted(deps)}, sort_keys=True)


def digest(items):
    h = hashlib.sha256()
    for k, v in sorted(items):
        h.update(k.encode() + b'\0' + v.encode() + b'\n')
    return h.hexdigest()


def tree(root, bench, driver, drivers, systems, deps):
    """The fingerprint of the files as they are in the checkout at root,
    or None when it is not a git checkout, as git lists the files."""
    out = git(root, 'ls-files', '-z', '--', *roots(bench, systems))
    if out is None:
        return None
    files = {}
    for path in out.decode().split('\0'):
        full = os.path.join(root, path)
        if path and os.path.isfile(full):
            with open(full, 'rb') as f:
                files[path] = blob(f.read())
    with open(os.path.join(root, 'deps.toml')) as f:
        dp = deps_part(f.read(), deps)
    shared = [(p, b) for p, b in files.items() if measured(p, bench, driver, drivers, ())] + [('deps.toml', dp)]
    per = {s: digest([(p, b) for p, b in files.items() if p.startswith('systems/%s/' % s) and measured(p, bench, driver, drivers, (s,))])
           for s in systems}
    return dict(rule=RULE, shared=digest(shared), systems=per)


def known(root, commit):
    return bool(commit) and git(root, 'cat-file', '-e', commit + '^{commit}') is not None


def changed(root, a, b, bench, driver, drivers, systems, deps):
    """The measured files that differ between commits a and b, by git, a
    table of deps.toml as deps.toml [NAME]."""
    out = git(root, 'diff', '--name-only', a, b, '--', *roots(bench, systems)) or b''
    paths = [p for p in out.decode().splitlines() if measured(p, bench, driver, drivers, systems)]
    da, db = (tomllib.loads((git(root, 'show', c + ':deps.toml') or b'').decode()) for c in (a, b))
    paths += ['deps.toml [%s]' % k for k in sorted(deps) if da.get(k) != db.get(k)]
    return paths


def same_parts(fa, fb, systems):
    """Whether two recorded fingerprints agree on the shared files and on
    each system's, or None when either is missing or of another rule."""
    if not fa or not fb or fa.get('rule') != RULE or fb.get('rule') != RULE:
        return None
    if any(s not in fa.get('systems', {}) or s not in fb.get('systems', {}) for s in systems):
        return None
    return fa['shared'] == fb['shared'] and all(fa['systems'][s] == fb['systems'][s] for s in systems)


def suite_problem(root, a, b, other, bench, driver, drivers, systems, deps):
    """Why the suite of a run (a, its manifest's suite) did not measure as
    the other's (b) does, or None. other names the other side in the
    reason, as "this run" or "run ID". Each is {commit, dirty, fingerprint}.
    A tree with changes beside its commit refuses, as no commit says what
    it ran."""
    ca, cb = a.get('commit') or '', b.get('commit') or ''
    if a.get('dirty'):
        return 'ran suite commit %s with changes, so no commit says what it measured' % (ca[:12] or 'unknown')
    if b.get('dirty'):
        return 'ran suite commit %s, and %s has changes beside its suite commit %s' % (ca[:12] or 'unknown', other, cb[:12] or 'unknown')
    if ca and ca == cb:
        return None
    same = same_parts(a.get('fingerprint'), b.get('fingerprint'), systems)
    if same is True:
        return None
    diff = changed(root, ca, cb, bench, driver, drivers, systems, deps) if known(root, ca) and known(root, cb) else None
    if diff:
        return 'ran suite commit %s, whose measured files differ from those of %s\'s suite commit %s (%s%s)' % (
            ca[:12], other, cb[:12], ', '.join(diff[:5]), ' and %d more' % (len(diff) - 5) if len(diff) > 5 else '')
    if same is False:
        return 'ran suite commit %s, whose measured files differ from those of %s\'s suite commit %s by their fingerprint' % (
            ca[:12] or 'unknown', other, cb[:12] or 'unknown')
    if diff is None:
        return 'ran suite commit %s, which cannot be checked against %s\'s suite commit %s, as this checkout lacks one of them ' \
               'and a manifest has no fingerprint of its measured files' % (ca[:12] or 'unknown', other, cb[:12] or 'unknown')
    return None
