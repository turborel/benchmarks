#!/usr/bin/env python3
"""Gather the extracted run files of one case into the tables its plots
and its text use. Every number is the median of the runs, with the spread
from min to max beside it. Relative numbers follow one rule everywhere.
One system is the base. Relative is each other system's throughput over
the base's, or the base's time over the other system's, so higher is
better for the other system and the base is 1.00.

    aggregate.py sysbench DATA AGG --systems "A B ..." --base B [--step S] [--tl-threads T] [--tl-workloads "W ..."]
    aggregate.py tpcc DATA AGG --systems "A B ..." --base B
    aggregate.py olap DATA AGG --systems "A B ..." --base B
    (each also takes --host LABEL, a one-line label of the machine,
    --versions LABEL, one of the versions run, and --adapters "A=SYSTEM ...",
    the adapter of each label that is not an adapter's own name)

DATA holds extract.py's output, one directory for each raw run directory
at the same relative path (sysbench <system>/<workload>/runN/{warmup,tT},
TPC-C <system>/wW-vV/runN, analytic <system>/[CASE/]runN[/{warmup,set1}]).
The systems are the run's labels, in the order given, which is the order
of the legends and of the columns of every table. A label is its adapter's
name unless --adapters names its adapter. Each one's display name, colour
and point shape come from its adapter's meta.toml under BENCH_SYSTEMS_DIR
(the suite's systems directory by default). Labels of one adapter, as
versions of one system, are told apart by their versions in the legends,
by the label too when the versions are the same, and by a ramp of shades,
points and dashes (plot/ramp.py, RULES.md D6). The newest version, by its
version number and else by the order given, keeps the system's colour,
point and solid line, and each older one steps away in lightness, each
shade readable on white and apart from the others. STEP is the step of the sysbench
over-time plot (10 s), T its thread count (64, or the most there are) and
W its workloads (read-write and write-only, or every workload when neither
was run).

The tables go to AGG, with labels.gp holding the legend names, colours,
point shapes and axis choices the plot scripts read. AGG/summary.tsv has
one row for each case and system, AGG/flags.tsv every spread wider than 10
percent of its median and every error rate above 0.1 percent.

Nothing is skipped or guessed. A failed run (extract.py's status), a failed
or timed-out query, a case one system lacks, or unequal run counts between
the systems end the program with status 1 and name each cause. When the
base or every other system lacks results, no relative numbers are made,
which is said and is not a failure.
"""
import argparse, glob, math, os, re, statistics as st, sys, tomllib
# The ramp of versions lies beside this file, which python3 -I leaves off
# the path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ramp  # noqa: E402

ap = argparse.ArgumentParser(usage=__doc__.split('\n\n')[1])
ap.add_argument('kind', choices=('sysbench', 'tpcc', 'olap'))
ap.add_argument('data')
ap.add_argument('agg')
ap.add_argument('--systems', required=True)
ap.add_argument('--base', required=True)
ap.add_argument('--step', type=int, default=10)
ap.add_argument('--tl-threads', type=int)
ap.add_argument('--tl-workloads', default='')
ap.add_argument('--host', default='')
ap.add_argument('--versions', default='')
ap.add_argument('--adapters', default='')
A = ap.parse_args()
kind, d, agg = A.kind, A.data, A.agg
ALL = A.systems.split()
BASE = A.base
if not ALL or len(set(ALL)) != len(ALL):
    sys.exit('aggregate.py: --systems must name each system once')
if BASE not in ALL:
    sys.exit('aggregate.py: the base %s is not among the systems %s' % (BASE, ' '.join(ALL)))
os.makedirs(agg, exist_ok=True)
SPREAD, ERRMAX = 0.10, 0.001
failures, flags = [], []
SYSDIR = os.environ.get('BENCH_SYSTEMS_DIR') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'systems')
SHAPES = {'circle': 7, 'square': 5, 'triangle': 9, 'inverted triangle': 11, 'diamond': 13, 'pentagon': 15}
EDGE = '#333333'


def fail(msg):
    failures.append(msg)


def finish_checks():
    if failures:
        for f in failures:
            print('aggregate.py: ' + f, file=sys.stderr)
        sys.exit('aggregate.py: %d problems, no tables written' % len(failures))


def meta(sysn):
    p = os.path.join(SYSDIR, sysn, 'meta.toml')
    if not os.path.exists(p):
        sys.exit('aggregate.py: system %s has no %s' % (sysn, p))
    with open(p, 'rb') as f:
        m = tomllib.load(f)
    for k in ('display', 'colour', 'shape'):
        if k not in m:
            sys.exit('aggregate.py: %s has no %s' % (p, k))
    if m['shape'] not in SHAPES:
        sys.exit('aggregate.py: %s names shape %s, not one of %s' % (p, m['shape'], ', '.join(SHAPES)))
    for k in ('colour', 'light', 'outline'):
        if k in m and not re.match(r'^#[0-9a-fA-F]{6}$', m[k]):
            sys.exit('aggregate.py: %s %s is not #rrggbb' % (p, k))
    for t in m.get('tints', []):
        if not re.match(r'^#[0-9a-fA-F]{6}$', t):
            sys.exit('aggregate.py: %s tint %s is not #rrggbb' % (p, t))
    return m


ADAPTER = dict(x.split('=', 1) for x in A.adapters.split() if '=' in x)
SIBLINGS = {s: [x for x in ALL if ADAPTER.get(x, x) == ADAPTER.get(s, s)] for s in ALL}


def mix(c, w):
    """The colour c mixed with white, w the share of white."""
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return '#%02x%02x%02x' % tuple(round(x + (255 - x) * w) for x in (r, g, b))


def lum(c):
    """Relative luminance of #rrggbb."""
    def lin(x):
        x /= 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


META = {s: dict(meta(ADAPTER.get(s, s))) for s in ALL}
STYLED = []


def version_key(sysn):
    """A label's place among the versions of its system, by the version
    its runs report, and by the order given when they report none."""
    m = re.search(r'\d+(\.\d+)+', next(iter(sorted(versions.get(sysn, ()))), ''))
    return (tuple(int(x) for x in m.group(0).split('.')) if m else (), ALL.index(sysn))


def style():
    """Each label's colour, outline, light tint, tints, point and dash, by
    the ramp of its system's versions (plot/ramp.py), once the runs and
    their versions are read."""
    if STYLED:
        return
    adapters = list(dict.fromkeys(ADAPTER.get(s, s) for s in ALL))
    brand = {a: meta(a) for a in adapters}
    for a in adapters:
        labels = sorted((s for s in ALL if ADAPTER.get(s, s) == a), key=version_key)
        others = [brand[o]['colour'] for o in adapters if o != a]
        taken = [SHAPES[brand[o]['shape']] for o in adapters if o != a]
        try:
            sh = ramp.shades(brand[a]['colour'], len(labels), others)
            pts, dts = ramp.marks(len(labels), SHAPES[brand[a]['shape']], taken)
        except ValueError as e:
            sys.exit('aggregate.py: %s' % e)
        for i, s in enumerate(labels):
            x, newest = META[s], i == len(labels) - 1
            x.update(colour=sh[i], outline=ramp.outlined(sh[i], brand[a].get('outline', '')), pt=pts[i], dt=dts[i])
            if not newest:
                x['light'] = ramp.toward_white(sh[i], 0.5)
                x['tints'] = ramp.tints(sh[i])
    STYLED.append(True)


def tints(sysn):
    """Tints of a system's colour, lightest first, the last the colour itself."""
    style()
    return ramp.tints(META[sysn]['colour'], META[sysn].get('tints'))


def kv(p):
    r = {}
    with open(p) as f:
        for l in f:
            k, _, v = l.rstrip('\n').partition('\t')
            r.setdefault(k, v)
    return r


def rows(p):
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [l.rstrip('\n').split('\t') for l in f if l.strip() and not l.startswith('#')]


def num(x, what):
    try:
        v = float(x)
    except (TypeError, ValueError):
        v = float('nan')
    if v != v:
        fail('%s is not a number (%r)' % (what, x))
    return v


med, lo, hi = st.median, min, max


def spread(xs):
    m = med(xs)
    return (hi(xs) - lo(xs)) / m if m else 0.0


def note_spread(case, sysn, what, xs):
    if len(xs) > 1 and spread(xs) > SPREAD:
        flags.append((case, sysn, what + ' spread', '%.1f%%' % (100 * spread(xs)),
                      'median %.6g, min %.6g, max %.6g over %d runs' % (med(xs), lo(xs), hi(xs), len(xs))))


def note_rate(case, sysn, what, rate, detail):
    if rate > ERRMAX:
        flags.append((case, sysn, what, '%.3f%%' % (100 * rate), detail))


versions = {}


def runs_of(pattern):
    """Every extracted run matching pattern under DATA, as (path parts, summary)."""
    out = []
    for s in sorted(glob.glob(os.path.join(d, pattern, 'summary.tsv'), recursive=True)):
        parts = os.path.relpath(os.path.dirname(s), d).split(os.sep)
        k = kv(s)
        k['_dir'] = os.path.dirname(s)
        if k.get('status') != 'ok':
            fail('%s failed: %s' % ('/'.join(parts), k.get('reason') or 'no status'))
        versions.setdefault(parts[0], set()).add(k.get('version', ''))
        out.append((parts, k))
    return out


def own_legend(sysn):
    vs = versions.get(sysn, set())
    if len(vs) > 1:
        fail('the runs of %s report different versions: %s' % (sysn, ', '.join(sorted(vs))))
    m = re.search(r'\d+(\.\d+)+', next(iter(vs), ''))
    return META[sysn]['display'] + (' ' + m.group(0) if m else '')


def legend(sysn):
    """A label's legend, its display name and version, and the label beside
    them when another label of the same adapter has the same legend."""
    lg = own_legend(sysn)
    if sum(1 for x in SIBLINGS[sysn] if own_legend(x) == lg) > 1:
        lg += ' (%s)' % sysn
    return lg


def name(sysn):
    """A label's name in titles, its display name, or its legend when the
    adapter has several labels."""
    return legend(sysn) if len(SIBLINGS[sysn]) > 1 else META[sysn]['display']


def same_counts(case, by_sys, systems):
    for s in systems:
        if s not in by_sys:
            fail('%s has no runs of %s' % (case, s))
    n = {s: len(by_sys.get(s, [])) for s in systems}
    if len(set(n.values())) > 1:
        fail('%s has unequal run counts: %s' % (case, ', '.join('%s %d' % kv_ for kv_ in n.items())))


def present():
    """The systems with results, in the order given, and those relative to
    the base. With the base or every other system missing, there are no
    relative numbers. Each system's own plots are made, the relative ones
    and the rows comparison are not."""
    have = [x for x in ALL if os.path.isdir(os.path.join(d, x))]
    for x in sorted(os.listdir(d)):
        if x not in ALL:
            fail('unexpected system directory %s under %s' % (x, d))
    if not have:
        fail('no results of %s under %s' % (' or '.join(ALL), d))
    rel = [x for x in have if x != BASE] if BASE in have else []
    if have and not rel:
        print('aggregate.py: only %s has results, so there are no relative numbers' % ' and '.join(have), file=sys.stderr)
    return have, rel


NORELAX = 'RELLOG = 0; RELMIN = 1; RELMAX = 1\n'


def relaxis(vals):
    """Log 2 when the values span more than 4x, linear otherwise."""
    return 'RELLOG = %d; RELMIN = %.6g; RELMAX = %.6g\n' % (1 if max(vals) / min(vals) > 4 else 0, min(vals), max(vals))


def gq(x):
    return '"%s"' % str(x).replace('\\', '').replace('"', "'")


def gparray(n, xs):
    """A gnuplot array, or for no values a flag NAME_EMPTY, as gnuplot has no empty arrays."""
    return 'array %s[%d] = [%s]\n' % (n, len(xs), ', '.join(gq(x) for x in xs)) if xs else '%s_EMPTY = 1\n' % n


def gpnums(n, xs, dummy=None):
    """A gnuplot array of numbers. With no values and a dummy, the array holds
    the dummy alone, so a loop over none of it still parses."""
    if not xs and dummy is not None:
        xs = [dummy]
    return 'array %s[%d] = [%s]\n' % (n, len(xs), ', '.join('%.6g' % x for x in xs)) if xs else '%s_EMPTY = 1\n' % n


def system_lines(have, rel, nt=0):
    """The systems for the plot scripts. NS of them, SK their keys, SL their
    legend names, SN their display names, SC, SL2 and SOL their colour, light tint and outline (empty
    for none), SPT and SPS their point type and size, SEB the colour of their
    error bars. Line style 100+j is system j's line, in its version's dash
    pattern, and 120+j its dashed line.
    NO systems have an outline, OI their places in SK.
    NR systems are relative to the base, RI their places in SK, BASEI the
    base's place (0 when it has no results). RSH holds the bar colours of the
    grouped relative bars, nt of them for each relative system."""
    style()
    m = [META[s] for s in have]
    out = 'NS = %d\nNR = %d\nBOTH = %d\n' % (len(have), len(rel), 1 if rel else 0)
    out += gparray('SK', have) + gparray('SL', [legend(s) for s in have]) + gparray('SN', [name(s) for s in have])
    out += gparray('SC', [x['colour'] for x in m]) + gparray('SL2', [x.get('light') or mix(x['colour'], 0.5) for x in m])
    out += gparray('SOL', [x.get('outline', '') for x in m])
    out += gpnums('SPT', [x['pt'] for x in m]) + gpnums('SPS', [float(x.get('point_size', 0.6)) for x in m])
    out += gparray('SEB', ['#999999' if lum(x['colour']) < 0.05 else EDGE for x in m])
    out += gpnums('RI', [have.index(s) + 1 for s in rel], 1)
    oi = [j for j, x in enumerate(m, 1) if x.get('outline')]
    out += 'NO = %d\n' % len(oi) + gpnums('OI', oi, 1)
    out += 'BASEI = %d\n' % (have.index(BASE) + 1 if BASE in have else 0)
    out += 'BASEL = %s\nBASEN = %s\n' % (gq(legend(BASE) if BASE in have else name(BASE)), gq(name(BASE)))
    names = [name(s) for s in rel]
    out += 'RELFOR = %s\n' % gq((names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]) if names else '')
    if nt:
        sh = []
        for s in rel:
            t = tints(s)
            sh += [t[max(len(t) - nt + k, 0)] for k in range(nt)]
        out += gparray('RSH', sh)
    for j, x in enumerate(m, 1):
        pt, ps = x['pt'], float(x.get('point_size', 0.6))
        out += 'set style line %d lc rgb "%s" lw 2 dt %s pt %d ps %g\n' % (100 + j, x['colour'], x['dt'], pt, ps)
        out += 'set style line %d lc rgb "%s" lw 2 dt 2 pt %d ps %g\n' % (120 + j, x['colour'], pt, ps)
    return out


def labels(extra):
    with open(os.path.join(agg, 'labels.gp'), 'w') as f:
        f.write(extra)


def table(name, header, body):
    with open(os.path.join(agg, name), 'w') as f:
        f.write('# ' + header + '\n')
        for r in body:
            f.write('\t'.join(str(x) for x in r) + '\n')


def checkpoint_table(items):
    """agg/checkpoints.tsv from (case, system, run, summary) of every timed window, with flags."""
    body = []
    for case, sysn, run, k in items:
        if 'checkpoints' not in k:
            continue
        n, w = int(k['checkpoints']), k.get('checkpoints_wal', '')
        body.append((case, sysn, run, n, w))
        # A window that writes nothing needs no checkpoint, and one planned
        # to hold one fails its unit without it, so only a writing window
        # shorter than the checkpoint period is flagged.
        planned = k.get('checkpoint_planned', '')
        if n == 0 and 'writes nothing' not in planned:
            flags.append((case, sysn, 'no checkpoint in the timed window', '0', run + ('; ' + planned[4:] if planned.startswith('no, ') else '')))
        if w not in ('', '0'):
            flags.append((case, sysn, 'checkpoints begun by the log size trigger', w, run))
    table('checkpoints.tsv', 'case system run checkpoints wal_triggered; checkpoints in each timed window, '
          'wal_triggered only for a system whose log size can trigger one (expected 0)', body)


def write_flags():
    table('flags.tsv', 'case system what value detail; spreads wider than 10% of the median, error rates above 0.1%', flags)
    if flags:
        print('aggregate.py: %d flags in %s' % (len(flags), os.path.join(agg, 'flags.tsv')), file=sys.stderr)


def steps(pairs, width, end):
    """Mean of (sec, value) pairs over each step (b, b + width], 0 <= b < end, keyed by the step's end."""
    acc = {}
    for s, v in pairs:
        if 0 < s <= end:
            acc.setdefault(int(math.ceil(s / width)) * width, []).append(v)
    return {b: sum(v) / len(v) for b, v in acc.items()}


def across(per_run):
    """The median, min and max over runs of each key every run has."""
    keys = set(per_run[0]).intersection(*per_run[1:]) if per_run else set()
    return [(k, med([p[k] for p in per_run]), lo([p[k] for p in per_run]), hi([p[k] for p in per_run])) for k in sorted(keys)]


def g(x):
    return '%.6g' % x


def pct(x):
    return '%.4f' % (100 * x)


HOSTH = (('; host ' + A.host) if A.host else '') + (('; versions ' + A.versions) if A.versions else '')


# --- sysbench -------------------------------------------------------------

def do_sysbench():
    SYS, REL = present()
    finish_checks()
    STEP = A.step
    WL = ['oltp_point_select', 'oltp_read_only', 'oltp_read_write', 'oltp_write_only', 'oltp_insert',
          'oltp_update_index', 'oltp_update_non_index', 'oltp_delete']
    WLN = {'oltp_point_select': 'point select', 'oltp_read_only': 'read-only', 'oltp_read_write': 'read-write',
           'oltp_write_only': 'write-only', 'oltp_insert': 'insert', 'oltp_update_index': 'update index',
           'oltp_update_non_index': 'update non-index', 'oltp_delete': 'delete'}
    res = {}
    for parts, k in runs_of('*/*/run*/*'):
        if len(parts) != 4 or parts[0] not in SYS:
            fail('unexpected run directory %s' % '/'.join(parts))
            continue
        sysn, wl, run, t = parts
        if t == 'warmup':
            continue
        if not re.match(r'^t\d+$', t):
            fail('unexpected run directory %s' % '/'.join(parts))
            continue
        if k.get('status') == 'ok':
            res.setdefault((wl, int(t[1:])), {}).setdefault(sysn, []).append(k)
    if not res:
        fail('no sysbench runs under %s' % d)
    for (wl, t), b in sorted(res.items()):
        same_counts('%s at %d threads' % (wl, t), b, SYS)
    finish_checks()
    wls = [w for w in WL if any(k[0] == w for k in res)] + sorted({k[0] for k in res} - set(WL))
    thr = sorted({t for _, t in res})
    for wl in wls:
        for t in thr:
            if (wl, t) not in res:
                fail('%s was not run at %d threads' % (wl, t))
    finish_checks()

    def col(v, key, case):
        return [num(x.get(key), '%s %s of %s' % (case, key, x['_dir'])) for x in v]

    summ, qps = [], {}
    for wl in wls:
        for t in thr:
            case = '%s at %d threads' % (wl, t)
            for sysn in SYS:
                v = res[(wl, t)][sysn]
                q, p95, p99 = col(v, 'qps', case), col(v, 'p95_ms_median_of_seconds', case), col(v, 'p99_ms_median_of_seconds', case)
                tx, er, rc = col(v, 'transactions', case), col(v, 'ignored_errors', case), col(v, 'reconnects', case)
                qps[(wl, t, sysn)] = q
                erate = sum(er) / (sum(tx) + sum(er)) if sum(tx) + sum(er) else 0.0
                rrate = sum(rc) / sum(tx) if sum(tx) else 0.0
                summ.append((wl, t, sysn, len(v), ','.join(x['exit_code'] for x in v), '%.1f' % med(q), '%.1f' % lo(q), '%.1f' % hi(q),
                             '%.2f' % (100 * spread(q)), '%.1f' % med(col(v, 'tps', case)), g(med(p95)), g(lo(p95)), g(hi(p95)),
                             g(med(p99)), g(lo(p99)), g(hi(p99)), '%d' % sum(er), '%d' % sum(rc), pct(erate), pct(rrate)))
                note_spread(case, sysn, 'QPS', q)
                note_spread(case, sysn, 'p95 latency (median of the per-second p95s)', p95)
                note_spread(case, sysn, 'p99 latency (median of the per-second p99s)', p99)
                note_rate(case, sysn, 'ignored error rate', erate, '%d ignored errors over %d transactions' % (sum(er), sum(tx)))
                note_rate(case, sysn, 'reconnect rate', rrate, '%d reconnects over %d transactions' % (sum(rc), sum(tx)))
    finish_checks()
    checkpoint_table([('%s at %d threads' % (wl, t), sysn, os.path.basename(os.path.dirname(x['_dir'])), x)
                      for (wl, t), bs in sorted(res.items()) for sysn in SYS for x in bs[sysn]])
    table('summary.tsv', 'workload threads system runs exit_codes qps_median qps_min qps_max qps_spread_pct tps_median '
          'p95_ms_median p95_ms_min p95_ms_max p99_ms_median p99_ms_min p99_ms_max ignored_errors reconnects '
          'error_rate_pct reconnect_rate_pct; latencies are the median over each run of its per-second percentiles, '
          'then the median, min and max of that over the runs; rates are over all runs' + HOSTH, summ)
    rel, body = [], []
    for i, wl in enumerate(wls if REL else []):
        cells = []
        for s in REL:
            for t in thr:
                r = med(qps[(wl, t, s)]) / med(qps[(wl, t, BASE)])
                cells.append('%.4f' % r)
                rel.append(r)
        body.append([i, WLN.get(wl, wl)] + cells)
    if REL:
        table('rel.tsv', 'index workload, then for each of %s and each thread count its QPS / %s QPS, medians of runs'
              % (', '.join(REL), BASE), body)
    for wl in wls:
        body = []
        for i, t in enumerate(thr):
            cells = []
            for sysn in SYS:
                q = qps[(wl, t, sysn)]
                cells += ['%.1f' % med(q), '%.1f' % lo(q), '%.1f' % hi(q)]
            body.append([i, t] + cells)
        table('abs-%s.tsv' % wl, 'index threads, then median min max QPS of each of %s' % ', '.join(SYS), body)

    # Over time at one thread count, for each step the mean QPS and the median
    # of the per-second p95 latencies, then the median, min and max over runs.
    tlt = A.tl_threads or (64 if 64 in thr else max(thr))
    if tlt not in thr:
        fail('no runs at %d threads for the over-time plot' % tlt)
    tlw = [w for w in (A.tl_workloads.split() or ['oltp_read_write', 'oltp_write_only']) if w in wls] or wls
    for wl in tlw:
        for sysn in SYS:
            per_q, per_p = [], []
            for k in res.get((wl, tlt), {}).get(sysn, []):
                tp = [(num(r[0], 'second'), num(r[2], 'QPS'), num(r[4], 'p95')) for r in rows(os.path.join(k['_dir'], 'tput.tsv'))]
                end = max(s for s, _, _ in tp) // STEP * STEP
                per_q.append(steps([(s, q) for s, q, _ in tp], STEP, end))
                p = {}
                for s, _, x in tp:
                    if 0 < s <= end:
                        p.setdefault(int(math.ceil(s / STEP)) * STEP, []).append(x)
                per_p.append({b: med(v) for b, v in p.items()})
            q, p = across(per_q), dict((r[0], r[1:]) for r in across(per_p))
            table('tl-%s-%s.tsv' % (wl, sysn), 'sec (end of each %d s step) qps_median qps_min qps_max p95_ms_median p95_ms_min p95_ms_max; '
                  'p95 is the median of the per-second p95s in the step' % STEP,
                  [(b, '%.1f' % m, '%.1f' % a, '%.1f' % z) + tuple(g(x) for x in p[b]) for b, m, a, z in q if b in p])
    finish_checks()
    write_flags()
    labels((relaxis(rel) if rel else NORELAX) + system_lines(SYS, REL, len(thr)) + gparray('WLK', wls) +
           gparray('WLN', [WLN.get(w, w) for w in wls]) + 'array THR[%d] = [%s]\n' % (len(thr), ', '.join(str(t) for t in thr)) +
           gparray('TLW', tlw) + 'TLT = %d\nSTEP = %d\n' % (tlt, STEP))


# --- TPC-C ----------------------------------------------------------------

def do_tpcc():
    SYS, REL = present()
    finish_checks()
    TX = [('neword', 'new order'), ('payment', 'payment'), ('delivery', 'delivery'), ('slev', 'stock level'), ('ostat', 'order status')]
    res = {}
    for parts, k in runs_of('*/*/run*'):
        if len(parts) != 3 or parts[0] not in SYS or not re.match(r'^w\d+-v\d+(-\w+)?$', parts[1]):
            fail('unexpected run directory %s' % '/'.join(parts))
            continue
        if k.get('status') == 'ok':
            res.setdefault(parts[1], {}).setdefault(parts[0], []).append(k)
    if not res:
        fail('no TPC-C runs under %s' % d)
    for case, b in res.items():
        same_counts(case, b, SYS)
    finish_checks()
    cases = sorted(res, key=lambda c: tuple(int(x) for x in re.findall(r'\d+', c)))
    cname = {c: '%s warehouses, %s VUs' % tuple(re.findall(r'\d+', c)[:2]) for c in cases}
    summ, nopm = [], {}
    for case in cases:
        for sysn in SYS:
            v = res[case][sysn]
            c = cname[case]
            n = [num(x.get('nopm'), 'NOPM of ' + x['_dir']) for x in v]
            ns = [num(x.get('nopm_sampled'), 'sampled NOPM of ' + x['_dir']) for x in v]
            p95 = [num(x.get('neword_p95_ms'), 'new order p95 of ' + x['_dir']) for x in v]
            p99 = [num(x.get('neword_p99_ms'), 'new order p99 of ' + x['_dir']) for x in v]
            er = [num(x.get('vu_errors'), 'errors of ' + x['_dir']) for x in v]
            calls = [num(x.get('calls'), 'calls of ' + x['_dir']) for x in v]
            nopm[(case, sysn)] = n
            erate = sum(er) / sum(calls) if sum(calls) else (1.0 if sum(er) else 0.0)
            summ.append((case, sysn, len(v), ','.join(x['exit_code'] for x in v), '%.0f' % med(n), '%.0f' % lo(n), '%.0f' % hi(n),
                         '%.2f' % (100 * spread(n)), '%.0f' % med(ns), g(med(p95)), g(lo(p95)), g(hi(p95)), g(med(p99)), g(lo(p99)), g(hi(p99)),
                         '%d' % sum(er), '%d' % sum(calls), pct(erate), ','.join(x.get('consistency', '') for x in v)))
            note_spread(c, sysn, 'NOPM', n)
            note_spread(c, sysn, 'new order p95 (time profile)', p95)
            note_spread(c, sysn, 'new order p99 (time profile)', p99)
            note_rate(c, sysn, 'virtual user error rate', erate, '%d error lines over %d calls' % (sum(er), sum(calls)))
            for x, a, b in zip(v, n, ns):
                if abs(b - a) > 0.01 * a:
                    flags.append((c, sysn, 'sampled NOPM differs from HammerDB', '%.1f%%' % (100 * (b - a) / a),
                                  'nopm.log gives %.0f, HammerDB %.0f, in %s' % (b, a, x['_dir'])))
    finish_checks()
    checkpoint_table([(cname[c], sysn, os.path.basename(x['_dir']), x) for c in cases for sysn in SYS for x in res[c][sysn]])
    table('summary.tsv', 'case system runs exit_codes nopm_median nopm_min nopm_max nopm_spread_pct nopm_sampled_median '
          'neword_p95_ms_median min max neword_p99_ms_median min max vu_errors calls error_rate_pct consistency; NOPM is '
          'HammerDB\'s result line, nopm_sampled that of nopm.log over the same window; latencies are HammerDB\'s time '
          'profile at the end of each run; hammerdbcli exits 1 after good runs, so exit codes are only recorded' + HOSTH, summ)
    rel = []
    if REL:
        body = []
        for i, c in enumerate(cases):
            rs = [med(nopm[(c, s)]) / med(nopm[(c, BASE)]) for s in REL]
            rel += rs
            body.append([i, cname[c]] + ['%.4f' % r for r in rs])
        table('rel.tsv', 'index case, then for each of %s its NOPM / %s NOPM, medians of runs' % (', '.join(REL), BASE), body)
    wlen = []
    for case in cases:
        lens = [num(x.get('window_len_s'), 'window length of ' + x['_dir']) for s in SYS for x in res[case][s]]
        wlen.append(med(lens))
        for sysn in SYS:
            per_n, per_c, per_w, per_k = [], [], [], []
            for k in res[case][sysn]:
                ws, wl = num(k.get('window_start_s'), 'window start'), num(k.get('window_len_s'), 'window length')
                per_n.append({int(round(num(r[0], 'second') / 10.0)) * 10: num(r[1], 'NOPM') for r in rows(os.path.join(k['_dir'], 'nopm.tsv'))})
                per_c.append(steps([(num(r[0], 'second') - ws, num(r[1], 'CPU')) for r in rows(os.path.join(k['_dir'], 'mpstat.tsv'))], 10, wl))
                per_w.append(steps([(num(r[0], 'second') - ws, num(r[4], 'MB/s')) for r in rows(os.path.join(k['_dir'], 'iostat.tsv'))], 10, wl))
                per_k.append(steps([(num(r[0], 'second') - ws, num(r[11], 'page cache %')) for r in rows(os.path.join(k['_dir'], 'vmstat.tsv'))], 10, wl))
            table('nopm-%s-%s.tsv' % (case, sysn), 'sec (from the window start) NOPM median min max over runs, every step of nopm.log',
                  [(s, '%.0f' % m, '%.0f' % a, '%.0f' % z) for s, m, a, z in across(per_n)])
            c, w = across(per_c), dict((r[0], r[1]) for r in across(per_w))
            pk = dict((r[0], r[1]) for r in across(per_k))
            table('res-%s-%s.tsv' % (case, sysn), 'sec (end of each 10 s step) server_cores_busy_pct disk_write_MB_s page_cache_pct_of_ram, medians of runs',
                  [(s, '%.1f' % m, '%.2f' % w[s], '%.1f' % pk.get(s, float('nan'))) for s, m, _, _ in c if s in w])
        body = []
        for i, (tx, tn) in enumerate(TX):
            cells = []
            for sysn in SYS:
                for pc in ('p95', 'p99'):
                    xs = [num(x.get('%s_%s_ms' % (tx, pc)), '%s %s of %s' % (tx, pc, x['_dir'])) for x in res[case][sysn]]
                    cells += [g(med(xs)), g(lo(xs)), g(hi(xs))]
            body.append([i, tn] + cells)
        table('lat-%s.tsv' % case, 'index transaction, then p95 and p99 ms (median min max) of each of %s; '
              'HammerDB time profile at the end of each run, from a uniform sample of each virtual user\'s calls, '
              'which keeps no times of day, so no response time over time' % ', '.join(SYS), body)
    finish_checks()
    write_flags()
    labels((relaxis(rel) if rel else NORELAX) + system_lines(SYS, REL) + gparray('CASEK', cases) + gparray('CASEN', [cname[c] for c in cases]) +
           'array WLEN[%d] = [%s]\n' % (len(cases), ', '.join('%.0f' % x for x in wlen)))


# --- analytic -------------------------------------------------------------

def do_olap():
    SYS, REL = present()
    finish_checks()
    # A run is the directory named runN; its timed rows are pass 1 and up of
    # the run itself, or of its sets other than the warm-up.
    units = {}
    for parts, k in runs_of('**'):
        if parts[0] not in SYS:
            fail('unexpected system directory %s' % parts[0])
            continue
        ri = next((i for i, p in enumerate(parts) if re.match(r'^run\d+$', p)), None)
        if ri is None:
            fail('%s is not under a runN directory' % '/'.join(parts))
            continue
        key = (parts[0], '/'.join(parts[1:ri]), parts[ri])
        timed = parts[ri + 1:] != ['warmup']
        for r in rows(os.path.join(k['_dir'], 'queries.tsv')):
            if r[4] != 'ok':
                fail('%s query %s pass %s: %s' % ('/'.join(parts), r[0], r[1], r[4]))
        units.setdefault(key, []).append((timed, k))
    prefixes = {p for _, p, _ in units}
    if len(prefixes) > 1:
        fail('runs of more than one case under %s: %s' % (d, ', '.join(sorted(prefixes))))
    if not units:
        fail('no analytic runs under %s' % d)
    finish_checks()
    perrun = {}      # (system, run) -> {query: seconds}
    timeline = {}    # (system, run) -> (queries [(start, seconds, name)], resources [(sec, cpu, read MB/s)])
    for (sysn, _, run), us in sorted(units.items()):
        vals, segs, resl, origin = {}, [], [], None
        for timed, k in sorted(us, key=lambda u: float(u[1]['epoch_start'])):
            if not timed:
                continue
            e0 = float(k['epoch_start'])
            qs = [r for r in rows(os.path.join(k['_dir'], 'queries.tsv')) if r[1] != '0']
            for r in qs:
                vals.setdefault(r[0], []).append(num(r[2], '%s %s' % (k['_dir'], r[0])))
            if not qs:
                continue
            if origin is None:
                origin = e0 + num(qs[0][3], 'start')
            segs += [(e0 + num(r[3], 'start') - origin, num(r[2], 'seconds'), r[0]) for r in qs]
            a, b = segs[0][0], segs[-1][0] + segs[-1][1]
            cpu = {int(num(r[0], 'second')): num(r[1], 'CPU') for r in rows(os.path.join(k['_dir'], 'mpstat.tsv'))}
            rd = {int(num(r[0], 'second')): num(r[3], 'read MB/s') for r in rows(os.path.join(k['_dir'], 'iostat.tsv'))}
            pc = {int(num(r[0], 'second')): num(r[11], 'page cache %') for r in rows(os.path.join(k['_dir'], 'vmstat.tsv'))}
            resl += [(e0 + s - origin, cpu[s], rd[s], pc.get(s, float('nan'))) for s in sorted(cpu) if s in rd and a - 1 <= e0 + s - origin <= b + 1]
        if not vals:
            fail('%s %s has no timed queries' % (sysn, run))
        perrun[(sysn, run)] = {q: med(v) for q, v in vals.items()}
        timeline[(sysn, run)] = (segs, resl)
    finish_checks()
    qset = None
    by_sys = {}
    for (sysn, run), v in perrun.items():
        by_sys.setdefault(sysn, []).append(run)
        if qset is None:
            qset = set(v)
        elif set(v) != qset:
            fail('%s %s ran queries %s, other runs %s' % (sysn, run, ' '.join(sorted(set(v) ^ qset)), 'did not'))
    same_counts('the analytic runs', by_sys, SYS)
    finish_checks()
    qs = sorted(qset)
    allv = {(q, s): [perrun[(s, r)][q] for r in sorted(by_sys[s])] for q in qs for s in SYS}
    for q in qs:
        for s in SYS:
            if min(allv[(q, s)]) <= 0:
                fail('%s %s took 0 seconds as printed, so it has no ratio' % (s, q))
    finish_checks()
    relv, body, summ = {s: [] for s in REL}, [], []
    for i, q in enumerate(qs):
        cells = []
        for s in SYS:
            v = allv[(q, s)]
            cells += [g(med(v)), g(lo(v)), g(hi(v))]
            summ.append((q, s, len(v), g(med(v)), g(lo(v)), g(hi(v)), '%.2f' % (100 * spread(v))))
            note_spread(q, s, 'seconds', v)
        rs = [med(allv[(q, BASE)]) / med(allv[(q, s)]) for s in REL]
        for s, r in zip(REL, rs):
            relv[s].append(r)
        body.append([i, q] + cells + ['%.4f' % r for r in rs])
    gm = {s: math.exp(sum(map(math.log, relv[s])) / len(relv[s])) for s in REL}
    table('queries.tsv', 'index query, then median min max seconds of each of %s, then for each of %s relative (%s time / its time)'
          % (', '.join(SYS), ', '.join(REL) or 'none', BASE), body)
    table('summary.tsv', 'query system runs seconds_median seconds_min seconds_max spread_pct; each run counts the median of its timed passes' + HOSTH, summ)
    if REL:
        table('rel.tsv', 'index query, then for each of %s relative (%s time / its time, medians of runs); the last row is the geometric mean'
              % (', '.join(REL), BASE),
              [[i, q] + ['%.4f' % relv[s][i] for s in REL] for i, q in enumerate(qs)] + [[len(qs), 'geomean'] + ['%.4f' % gm[s] for s in REL]])
    table('total.tsv', 'key value', [('%s_sum_of_medians_s' % s, '%.3f' % sum(med(allv[(q, s)]) for q in qs)) for s in SYS] +
          [('%s_geomean_relative' % s, '%.4f' % gm[s]) for s in REL] + [('runs', len(by_sys[SYS[0]]))])
    # The over-time panels show the run whose timed queries took the median
    # total (the lower middle one of an even count).
    tend, ymin, ymax = [], [], []
    for s in SYS:
        runs = sorted(by_sys[s], key=lambda r: sum(perrun[(s, r)].values()))
        segs, resl = timeline[(s, runs[(len(runs) - 1) // 2])]
        tend.append(max(a + b for a, b, _ in segs))
        ymin.append(min(b for _, b, _ in segs))
        ymax.append(max(b for _, b, _ in segs))
        table('tl-%s.tsv' % s, 'sec (from the start of the first timed query) query_seconds query, the run of median total time, '
              'then the end of the last query', [('%.3f' % a, g(b), n) for a, b, n in segs] + [('%.3f' % tend[-1], g(segs[-1][1]), 'end')])
        table('res-%s.tsv' % s, 'sec server_cores_busy_pct disk_read_MB_s page_cache_pct_of_ram, the same run',
              [('%.0f' % a, '%.1f' % b, '%.2f' % c, '%.1f' % d) for a, b, c, d in resl])
    write_flags()
    allrel = [r for s in REL for r in relv[s] + [gm[s]]]
    labels((relaxis(allrel) if allrel else NORELAX) + system_lines(SYS, REL) + gparray('QN', qs) + 'NQ = %d\n' % len(qs) +
           'array TEND[%d] = [%s]\n' % (len(tend), ', '.join('%.4g' % x for x in tend)) +
           'QMIN = %.4g\nQMAX = %.4g\n' % (min(ymin), max(ymax)))


{'sysbench': do_sysbench, 'tpcc': do_tpcc, 'olap': do_olap}[kind]()
