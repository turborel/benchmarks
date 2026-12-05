#!/usr/bin/env python3
"""Draw the figures of one case of a run from aggregate.py's tables, each
as PNG and SVG with a caption file beside it, in the look of figstyle.py.

    figures.py sysbench AGG OUT --desc "10M rows x 8 tables"
    figures.py tpcc AGG OUT
    figures.py olap AGG OUT --desc "TPC-H SF100"

AGG holds the tables and labels.json, OUT gets NAME.png, NAME.svg and
NAME.caption.txt for each figure. Each figure answers one question, which
its title says in plain words with the way that is better, and its caption
says in a sentence or two that an article can use as it is. The relative
figure comes first and is made only when a system beside the base has
results. A server measure that stays at zero throughout is not drawn, and
the caption says so. A panel with nothing drawn, a matplotlib warning or
any other failure ends the program with status 1 and names its cause.
"""
import argparse, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figstyle as fs  # noqa: E402

NUMBERS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']


# --- words -------------------------------------------------------------------

def count(n, what):
    w = NUMBERS[n] if n < len(NUMBERS) else str(n)
    return '%s %s%s' % (w, what, '' if n == 1 else 's')


def runs_text(n, spread='band'):
    """How a value of n runs is drawn, for a caption."""
    if n == 1:
        return 'from one run'
    return 'the median of %s, the %s spanning the fastest to the slowest run' % (count(n, 'run'), spread)


def names(systems):
    xs = [s['legend'] for s in systems]
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def rel_names(lb):
    """The name of the system relative to the base in axis labels, and the
    base's legend."""
    return (lb.rel[0]['name'] if len(lb.rel) == 1 else 'each system'), lb.base['legend']


# --- drawing helpers ---------------------------------------------------------

def intervals(ends, vals, width):
    """Values each held over the interval (end - width, end], as the x and
    y of a step line drawn with where='pre'."""
    return [ends[0] - width] + list(ends), [vals[0]] + list(vals)


def minmax(t, c0):
    """The median, min and max columns from column c0 of table t."""
    return [[fs.fnum(r[c0 + k]) for r in t] for k in range(3)]


def yerr(m, a, z):
    return [[mm - aa for mm, aa in zip(m, a)], [zz - mm for mm, zz in zip(m, z)]]


def stepped(ax, lb, t, c0, s, width):
    """System s's median over time as steps from table t, its time in the
    first column and median, min and max from column c0, with the band of
    the runs when there are several. Returns the last time and the top."""
    if not t:
        raise SystemExit('figures.py: no steps over time of %s' % s['key'])
    sec = [fs.fnum(r[0]) for r in t]
    m, a, z = minmax(t, c0)
    x, m = intervals(sec, m, width)
    if lb.runs > 1:
        fs.band(ax, x, intervals(sec, a, width)[1], intervals(sec, z, width)[1], s['colour'])
    fs.step(ax, x, m, s)
    return sec[-1], max(z)


def hbars(ax, ys, vals, height, colour, s, size=6):
    """Bars of ratios growing from the 1.00 line, each labelled at its end."""
    for y, v in zip(ys, vals):
        lo, hi = min(v, 1.0), max(v, 1.0)
        ax.barh(y, hi - lo, left=lo, height=height, **fs.bar_kw(s, colour))
        ax.text(v * 1.03 if v >= 1 else v / 1.03, y, '%.2f' % v, ha='left' if v >= 1 else 'right', va='center',
                fontsize=size, color=fs.INK)


def relative(lb, out, made, cats, groups, unit, ttl, caption, left, gm=None, size=6):
    """The relative figure, horizontal bars of ratios from the base's 1.00
    line on a log 2 axis, one row of bars for each category and in each row
    one bar for each group (system, colour, legend, values). gm is a last
    row set apart, a list of (system, colour, value)."""
    nb = len(groups)
    rows = len(cats) + (2 if gm else 0)
    h = 0.8 / nb
    height = 0.75 + 0.6 + rows * max(nb * 0.115, 0.15 if len(cats) > 10 else 0.32)
    fig, axs = fs.figure(height, left=left, top=0.75, right=0.3)
    ax = axs[0][0]
    vals = [v for g in groups for v in g[3]] + [g[2] for g in gm or []]
    lo, hi = fs.ratio_axis(ax, vals)
    for b, (s, colour, _, v) in enumerate(groups):
        off = (b - (nb - 1) / 2.0) * h
        hbars(ax, [i + off for i in range(len(cats))], v, h * 0.88, colour, s, size)
    ticks, labels = list(range(len(cats))), list(cats)
    for b, (s, colour, v) in enumerate(gm or []):
        hbars(ax, [rows - 1 + (b - (len(gm) - 1) / 2.0) * h], [v], h * 0.88, colour, s, size + 1)
    if gm:
        ticks.append(rows - 1)
        labels.append('geometric mean')
        ax.axhline(len(cats), color=fs.GRID, lw=0.8)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels)
    if gm:
        ax.get_yticklabels()[-1].set_fontweight('bold')
    ax.set_ylim(rows - 0.5, -0.6)
    fs.no_ygrid(ax)
    ax.tick_params(axis='y', length=0, labelsize=6.5 if len(cats) > 25 else 7)
    who, base = rel_names(lb)
    ax.set_xlabel('%s, log scale, higher is better' % unit)
    fs.direction(ax, lo, hi, '%s faster' % who, '%s slower' % who)
    fs.title(fig, ttl)
    hs = [fs.handle(s, 'bar', colour) for s, colour, _, _ in groups]
    hl = [g[2] for g in groups]
    if gm and len(gm) == 1:
        hs.append(fs.handle({}, 'bar', fs.EDGE))
        hl.append('geometric mean')
    fs.legend(fig, hs, hl, ncol=min(len(hs), 4))
    fs.footer(fig, lb)
    fs.save(fig, out, 'relative', caption, made)


# --- sysbench ----------------------------------------------------------------

def sysbench(lb, agg, out, desc, made):
    if lb.rel:
        sysbench_relative(lb, agg, out, desc, made)
    sysbench_throughput(lb, agg, out, desc, made)
    for wl in lb.tl_workloads:
        sysbench_over_time(lb, agg, out, desc, made, wl)


def sysbench_relative(lb, agg, out, desc, made):
    rows = fs.table(os.path.join(agg, 'rel.tsv'))
    thr = lb.threads
    tname = ['%d thread%s' % (t, '' if t == 1 else 's') for t in thr]
    groups = []
    for r_i, s in enumerate(lb.rel):
        for k in range(len(thr)):
            b = r_i * len(thr) + k
            groups.append((s, s['tints'][k], tname[k] if len(lb.rel) == 1 else '%s, %s' % (s['legend'], tname[k]),
                           [fs.fnum(r[2 + b]) for r in rows]))
    who, base = rel_names(lb)
    relative(lb, out, made, [r[1] for r in rows], groups, '%s queries/s / %s queries/s' % (who, base),
             'sysbench throughput of %s relative to %s, higher is better' % (lb.relfor, base),
             'Queries per second of %s divided by those of %s for each sysbench workload over %s, by client threads, '
             'each the median of %s. Bars right of the 1.00 line mean %s is faster, bars left of it slower, '
             'on a log scale where twice as fast and twice as slow are as long.'
             % (names(lb.rel), base, desc, count(lb.runs, 'run'), who), left=1.15, size=5.5)


def sysbench_throughput(lb, agg, out, desc, made):
    """Queries per second by client threads, one panel for each workload."""
    wls, thr, S = lb.workloads, lb.threads, lb.systems
    n = len(wls)
    rows = 2 if n > 4 else 1
    cols = int(math.ceil(n / rows))
    height = 0.75 + 0.6 + rows * 1.55 + (rows - 1) * 0.35
    fig, axs = fs.figure(height, rows, cols, sharex=True, top=0.75, bottom=0.6, left=0.62, hspace=0.42, wspace=0.32)
    spread = False
    for i in range(rows * cols):
        ax = axs[i // cols][i % cols]
        if i >= n:
            ax.set_visible(False)
            continue
        t = fs.table(os.path.join(agg, 'abs-%s.tsv' % wls[i]['key']))
        top = 0
        for j, s in enumerate(S):
            m, a, z = minmax(t, 2 + 3 * j)
            spread = spread or any(zz > aa for aa, zz in zip(a, z))
            ax.errorbar(range(len(t)), m, yerr=yerr(m, a, z), ecolor=s.get('outline') or s['colour'], elinewidth=0.7,
                        capsize=2, capthick=0.7, **fs.line_kw(s, 1.3, marker=True))
            top = max(top, max(z))
        fs.counts_axis(ax, 'y', top * 1.12)
        ax.set_title(wls[i]['name'])
        if i % cols == 0:
            ax.set_ylabel('queries/s')
        if i // cols == rows - 1 or i + cols >= n:
            ax.set_xlabel('client threads')
            ax.tick_params(axis='x', labelbottom=True)
    axs[0][0].set_xticks(range(len(thr)))
    axs[0][0].set_xticklabels([str(t) for t in thr])
    axs[0][0].set_xlim(-0.35, len(thr) - 0.65)
    fs.title(fig, 'sysbench queries per second by client threads, higher is better')
    fs.legend(fig, [fs.handle(s, 'point') for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    fs.save(fig, out, 'throughput',
            'Queries per second of %s for each sysbench workload over %s as client threads grow, %s.'
            % (names(S), desc, runs_text(lb.runs, 'error bars') if spread else 'from runs that agreed'), made)


def sysbench_over_time(lb, agg, out, desc, made, wl):
    """Queries per second and p95 latency over the measured run, at one
    thread count, sharing the time axis."""
    S = lb.systems
    wname = {w['key']: w['name'] for w in lb.workloads}.get(wl, wl)
    height = 0.75 + 0.55 + 2 * 1.45 + 0.4
    fig, axs = fs.figure(height, 2, 1, sharex=True, top=0.75, bottom=0.55, left=0.7, hspace=0.3)
    end, tq, tp = 0, 0, 0
    for s in S:
        t = fs.table(os.path.join(agg, 'tl-%s-%s.tsv' % (wl, s['key'])))
        e, q = stepped(axs[0][0], lb, t, 1, s, lb.step)
        _, p = stepped(axs[1][0], lb, t, 4, s, lb.step)
        end, tq, tp = max(end, e), max(tq, q), max(tp, p)
    axs[0][0].set_title('queries per second, higher is better')
    axs[0][0].set_ylabel('queries/s')
    fs.counts_axis(axs[0][0], 'y', tq * 1.12)
    axs[1][0].set_title('p95 latency, lower is better')
    axs[1][0].set_ylabel('ms')
    fs.counts_axis(axs[1][0], 'y', tp * 1.15)
    axs[1][0].set_xlim(0, end)
    axs[1][0].set_xlabel('seconds into the measured run')
    fs.title(fig, 'Is sysbench %s steady over the run? %d client threads' % (wname, lb.tl_threads))
    fs.legend(fig, [fs.handle(s) for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    fs.save(fig, out, 'over-time-' + wl,
            'Queries per second and p95 latency of %s over the measured sysbench %s run over %s at %d client threads, '
            'averaged over each %d s step, %s. The p95 of a step is the median of its per-second p95s.'
            % (names(S), wname, desc, lb.tl_threads, lb.step, runs_text(lb.runs)), made)


# --- TPC-C -------------------------------------------------------------------

def tpcc(lb, agg, out, made):
    if lb.rel:
        rows = fs.table(os.path.join(agg, 'rel.tsv'))
        who, base = rel_names(lb)
        groups = [(s, s['colour'], s['legend'], [fs.fnum(r[2 + i]) for r in rows]) for i, s in enumerate(lb.rel)]
        relative(lb, out, made, [r[1] for r in rows], groups, '%s new orders/min / %s new orders/min' % (who, base),
                 'TPC-C new orders per minute of %s relative to %s, higher is better' % (lb.relfor, base),
                 'New orders per minute of %s divided by those of %s for each TPC-C case of the HammerDB TPROC-C driver, '
                 'each the median of %s. Bars right of the 1.00 line mean %s is faster, bars left of it slower.'
                 % (names(lb.rel), base, count(lb.runs, 'run'), who), left=1.65, size=7)
    for c in lb.cases:
        ck, cn = c['key'], c['name']
        cw = cn.replace(', ', ' and ').replace('VUs', 'virtual users')
        tpcc_over_time(lb, agg, out, made, c, cw)
        res = {s['key']: fs.table(os.path.join(agg, 'res-%s-%s.tsv' % (ck, s['key']))) for s in lb.systems}
        resources(lb, out, made, res, 'resources-' + ck, 10, 'write', (0, c['window_s']), 'seconds into the timed window',
                  'What the server does during TPC-C, %s' % cn,
                  'during the timed window of TPC-C with %s, over each 10 s step and the median of the runs' % cw)
        tpcc_latency(lb, agg, out, made, c, cw)


def tpcc_over_time(lb, agg, out, made, c, cw):
    """New orders per minute over the timed window."""
    S = lb.systems
    fig, axs = fs.figure(0.62 + 0.55 + 2.1, top=0.62, bottom=0.55, left=0.7)
    ax = axs[0][0]
    top = max(stepped(ax, lb, fs.table(os.path.join(agg, 'nopm-%s-%s.tsv' % (c['key'], s['key']))), 1, s, 10)[1]
              for s in S)
    fs.counts_axis(ax, 'y', top * 1.12)
    ax.set_xlim(0, c['window_s'])
    ax.set_ylabel('new orders/min, higher is better')
    ax.set_xlabel('seconds into the timed window')
    fs.title(fig, 'Is TPC-C throughput steady over the run? %s' % c['name'])
    fs.legend(fig, [fs.handle(s) for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    fs.save(fig, out, 'over-time-' + c['key'],
            'New orders per minute of %s over the timed window of TPC-C with %s, over each 10 s step, %s.'
            % (names(S), cw, runs_text(lb.runs)), made)


def tpcc_latency(lb, agg, out, made, c, cw):
    """The p95 and p99 response time of each transaction, the systems side
    by side, the p99 in the system's light tint."""
    S = lb.systems
    t = fs.table(os.path.join(agg, 'lat-%s.tsv' % c['key']))
    fig, axs = fs.figure(0.62 + 0.45 + 2.2, top=0.62, bottom=0.45, left=0.7)
    ax = axs[0][0]
    w = 0.8 / (2 * len(S))
    handles, hl, top = [], [], 0
    for j, s in enumerate(S):
        for p, (pc, colour) in enumerate((('p95', s['colour']), ('p99', s['light']))):
            xs = [i + (2 * j + p - (2 * len(S) - 1) / 2.0) * w for i in range(len(t))]
            m, a, z = minmax(t, 2 + 6 * j + 3 * p)
            ax.bar(xs, m, width=w * 0.92, **fs.bar_kw(s, colour))
            if lb.runs > 1:
                ax.errorbar(xs, m, yerr=yerr(m, a, z), fmt='none', ecolor=fs.WHISKER, elinewidth=0.6, capsize=1.5,
                            capthick=0.6)
            top = max(top, max(z))
            handles.append(fs.handle(s, 'bar', colour))
            hl.append('%s %s' % (s['legend'], pc) if len(S) > 1 else pc)
    ax.set_xticks(range(len(t)))
    ax.set_xticklabels([r[1] for r in t])
    ax.tick_params(axis='x', length=0)
    fs.counts_axis(ax, 'y', top * 1.12)
    ax.set_ylabel('response time, ms')
    fs.title(fig, 'TPC-C response time by transaction, %s, lower is better' % c['name'])
    fs.legend(fig, handles, hl, ncol=min(len(handles), 4))
    fs.footer(fig, lb)
    fs.save(fig, out, 'latency-' + c['key'],
            'The 95th and 99th percentile response time of each TPC-C transaction of %s with %s over the whole run, %s. '
            "HammerDB's time profile keeps no time of day, so there is none over time."
            % (names(S), cw, runs_text(lb.runs, 'error bars')), made)


# --- the server beneath a run --------------------------------------------------

MEASURES = [('cpu', 1, 'server CPU busy', '%'), ('disk', 2, 'disk %s', 'MB/s'), ('cache', 3, 'page cache', '% of RAM')]


def idle(key, vals):
    """Whether a measure is left out, at zero throughout, or for a disk
    under 1 MB/s, the few kilobytes of the monitors' own writes."""
    fin = [v for v in vals if not math.isnan(v)]
    return not fin or max(fin) == 0 or (key == 'disk' and max(fin) < 1)


def resources(lb, out, made, res, name, width, disk, xlim, xlabel, ttl, during):
    """CPU, disk and page cache of the server, one panel for each measure
    that is not idle, the systems overlaid. res maps each system to rows of
    (sec, CPU %, disk MB/s, page cache %), each over the width seconds
    before sec."""
    S = lb.systems
    if not any(res[s['key']] for s in S):
        print('figures.py: no server samples for %s, the run being under one sample step, so it is not drawn' % name)
        return
    ms = [(k, c, label % disk if '%s' in label else label, unit) for k, c, label, unit in MEASURES]
    keep = [m for m in ms if not idle(m[0], [fs.fnum(r[m[1]]) for s in S for r in res[s['key']]])]
    left_out = [m for m in ms if m not in keep]
    height = 0.75 + 0.55 + len(keep) * 1.05 + (len(keep) - 1) * 0.3
    fig, axs = fs.figure(height, len(keep), 1, sharex=True, top=0.75 if len(S) > 1 else 0.5, bottom=0.55, left=0.7,
                         hspace=0.45)
    for ax, (key, col, label, unit) in zip([a[0] for a in axs], keep):
        top = 0
        for s in S:
            rs = [r for r in res[s['key']] if not math.isnan(fs.fnum(r[col]))]
            if not rs:
                continue
            x, y = intervals([fs.fnum(r[0]) for r in rs], [fs.fnum(r[col]) for r in rs], width)
            # One system's measures take their own colours, several systems
            # their systems' colours, the measure told by its panel.
            if len(S) == 1:
                fs.step(ax, x, y, s, colour=fs.MEASURE[key], width=1.1)
                ax.fill_between(x, 0, y, step='pre', color=fs.MEASURE[key], alpha=0.12, linewidth=0)
            else:
                fs.step(ax, x, y, s, width=1.1)
            top = max(top, max(y))
        ax.set_title('%s, %s' % (label, unit))
        if unit.startswith('%'):
            ax.set_ylim(0, 100)
            ax.set_yticks([0, 50, 100])
        else:
            fs.counts_axis(ax, 'y', top * 1.15)
    axs[-1][0].set_xlim(*xlim)
    axs[-1][0].set_xlabel(xlabel)
    fs.title(fig, ttl if len(S) > 1 else '%s, %s' % (ttl, S[0]['legend']))
    if len(S) > 1:
        fs.legend(fig, [fs.handle(s) for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    shown = [m[2] for m in keep]
    shown = ', '.join(shown[:-1]) + ' and ' + shown[-1] if len(shown) > 1 else shown[0]
    note = ''
    if left_out:
        note = ' The %s stayed %s throughout and %s not drawn.' % (
            ' and '.join(m[2] for m in left_out), 'under 1 MB/s' if [m[0] for m in left_out] == ['disk'] else 'at or near zero',
            'is' if len(left_out) == 1 else 'are')
    fs.save(fig, out, name, '%s of %s %s.%s' % (shown[0].upper() + shown[1:], names(S), during, note), made)


# --- analytic ------------------------------------------------------------------

def olap(lb, agg, out, bench, made):
    # The benchmark's name for titles, and what follows it, a driver or a
    # part of the data, for captions.
    name, _, via = bench.partition(', ')
    of = '%s query' % name + ((' over the ' + via) if 'driver' in via else (' on the ' + via) if via else '')
    if lb.rel:
        olap_relative(lb, agg, out, made, name, of)
    olap_seconds(lb, agg, out, made, name, of)
    olap_over_time(lb, agg, out, made, name, of)
    S = lb.systems
    res = {s['key']: fs.table(os.path.join(agg, 'res-%s.tsv' % s['key'])) for s in S}
    first = min([fs.fnum(r[0]) for s in S for r in res[s['key']]] or [0])
    resources(lb, out, made, res, 'resources', 1, 'read', (min(0, first - 1), max(lb.tend)),
              'seconds from the first timed query', 'What the server does during the %s queries' % name,
              'during the timed %s queries, each second, from the run of median total time' % name)


def olap_relative(lb, agg, out, made, name, of):
    """Each query's speed relative to the base, sorted from the fastest to
    the slowest, and the geometric mean set apart."""
    rows = fs.table(os.path.join(agg, 'rel.tsv'))
    body, gm = rows[:-1], rows[-1]
    body.sort(key=lambda r: -fs.fnum(r[2]))
    nr = len(lb.rel)
    groups = [(s, s['colour'], s['legend'], [fs.fnum(r[2 + i]) for r in body]) for i, s in enumerate(lb.rel)]
    gms = [(s if nr > 1 else {}, s['colour'] if nr > 1 else fs.EDGE, fs.fnum(gm[2 + i])) for i, s in enumerate(lb.rel)]
    who, base = rel_names(lb)
    relative(lb, out, made, [r[1] for r in body], groups, '%s time / %s time' % (base, who),
             'Which %s queries is %s faster or slower on than %s, and by how much?' % (name, lb.relfor, base),
             'The speed of %s on each %s relative to %s, the time of %s divided by that of %s, each the median of %s, '
             'sorted from the fastest to the slowest. Bars right of the 1.00 line mean %s is faster, bars left of it slower, '
             'and the last bar is the geometric mean over all queries.'
             % (names(lb.rel), of, base, base, who, count(lb.runs, 'run'), who), left=1.0, gm=gms, size=5.5)


def olap_seconds(lb, agg, out, made, name, of):
    """Seconds per query on a log axis over the data's own span, the
    systems side by side."""
    S = lb.systems
    t = fs.table(os.path.join(agg, 'queries.tsv'))
    nq, ns = len(t), len(S)
    rot = nq > 30
    fig, axs = fs.figure(0.62 + (0.75 if rot else 0.5) + 2.2, top=0.62, bottom=0.75 if rot else 0.5, left=0.7)
    ax = axs[0][0]
    fs.seconds_axis(ax, min(fs.fnum(r[3 + 3 * j]) for r in t for j in range(ns)),
                    max(fs.fnum(r[4 + 3 * j]) for r in t for j in range(ns)))
    floor = ax.get_ylim()[0]
    w = 0.8 / ns
    spread = False
    for j, s in enumerate(S):
        xs = [i + (j - (ns - 1) / 2.0) * w for i in range(nq)]
        m, a, z = minmax(t, 2 + 3 * j)
        ax.bar(xs, [v - floor for v in m], bottom=floor, width=w * 0.88, **fs.bar_kw(s))
        if any(zz > aa for aa, zz in zip(a, z)):
            spread = True
            ax.errorbar(xs, m, yerr=yerr(m, a, z), fmt='none', ecolor=fs.WHISKER, elinewidth=0.6, capsize=0)
    ax.set_xticks(range(nq))
    ax.set_xticklabels([r[1] for r in t], rotation=90 if rot else 0, fontsize=6.5 if rot else 7)
    ax.tick_params(axis='x', length=0)
    ax.set_xlim(-0.6, nq - 0.4)
    ax.set_ylabel('seconds, log scale')
    fs.title(fig, '%s seconds per query, lower is better' % name)
    fs.legend(fig, [fs.handle(s, 'bar') for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    fs.save(fig, out, 'seconds',
            'Seconds per %s of %s on a log scale, %s.'
            % (of, names(S), runs_text(lb.runs, 'error bars') if spread else 'the median of the runs, which agreed'), made)


def olap_over_time(lb, agg, out, made, name, of):
    """The timed queries in run order, each a step as wide and as high as
    its time, one panel for each system on shared axes."""
    S = lb.systems
    height = 0.75 + 0.55 + len(S) * 1.35 + (len(S) - 1) * 0.3
    fig, axs = fs.figure(height, len(S), 1, sharex=True, sharey=True, top=0.5, bottom=0.55, left=0.7, hspace=0.4)
    xmax = max(lb.tend)
    for ax, s in zip([a[0] for a in axs], S):
        tl = fs.table(os.path.join(agg, 'tl-%s.tsv' % s['key']))
        segs = tl[:-1]
        x = [fs.fnum(r[0]) for r in segs] + [fs.fnum(tl[-1][0])]
        y = [fs.fnum(r[1]) for r in segs]
        y.append(y[-1])
        ax.fill_between(x, 1e-9, y, step='post', color=s['colour'], alpha=0.18, linewidth=0)
        fs.step(ax, x, y, s, where='post', width=1.1)
        # The longest queries, named over their steps where they are wide
        # enough to hold a name.
        for r in sorted(segs, key=lambda r: -fs.fnum(r[1]))[:4]:
            if fs.fnum(r[1]) >= 0.04 * xmax:
                ax.text(fs.fnum(r[0]) + fs.fnum(r[1]) / 2, fs.fnum(r[1]) * 1.12, r[2], ha='center', va='bottom',
                        fontsize=6, color=fs.INK)
        ax.set_title(s['legend'])
        ax.set_ylabel('query time, log scale')
    fs.seconds_axis(axs[0][0], lb.qmin, lb.qmax * 1.6)
    axs[-1][0].set_xlim(0, xmax)
    axs[-1][0].set_xlabel('seconds from the first timed query')
    fs.title(fig, 'Which %s queries take the run\'s time? Each query in run order, lower is better' % name)
    fs.footer(fig, lb)
    fs.save(fig, out, 'over-time',
            'Each timed %s of %s in the order the run sent them, drawn as a step as wide as its time and as high as its '
            'time on a log scale, from the run of median total time, with the longest named.' % (of, names(S)), made)


def main():
    ap = argparse.ArgumentParser(usage=__doc__.split('\n\n')[1])
    ap.add_argument('kind', choices=('sysbench', 'tpcc', 'olap'))
    ap.add_argument('agg')
    ap.add_argument('out')
    ap.add_argument('--desc', default='')
    a = ap.parse_args()
    fs.strict()
    if a.kind in ('sysbench', 'olap') and not a.desc:
        sys.exit('figures.py: %s needs --desc' % a.kind)
    lb = fs.Labels(a.agg)
    if lb.kind != a.kind:
        sys.exit('figures.py: %s holds tables of %s, not %s' % (a.agg, lb.kind, a.kind))
    if not lb.rel:
        print('figures.py: no system beside the base has results, so no relative figure')
    os.makedirs(a.out, exist_ok=True)
    made = []
    if a.kind == 'sysbench':
        sysbench(lb, a.agg, a.out, a.desc, made)
    elif a.kind == 'tpcc':
        tpcc(lb, a.agg, a.out, made)
    else:
        olap(lb, a.agg, a.out, a.desc, made)
    if not made:
        sys.exit('figures.py: no figures made')
    print('figures.py: made %s' % ', '.join(made))


if __name__ == '__main__':
    main()
