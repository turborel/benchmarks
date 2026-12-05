#!/usr/bin/env python3
"""Draw the figures of one case of a run from aggregate.py's tables, each
as PNG and SVG with a caption file beside it, in the look of figstyle.py.

    figures.py sysbench AGG OUT --desc "10M rows x 8 tables"
    figures.py tpcc AGG OUT
    figures.py olap AGG OUT --desc "TPC-H SF100"

AGG holds the tables and labels.json, OUT gets NAME.png, NAME.svg and
NAME.caption.txt for each figure. Each figure answers one question, which
its caption says in a sentence or two that an article can use as it is,
with the way that is better, which each panel also says. The relative
figure comes first and is made only when a system beside the base has
results. A server measure that stays at zero throughout is not drawn, and
the caption says so. A panel with nothing drawn, words over words, a
matplotlib warning or any other failure ends the program with status 1
and names its cause.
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


def lines_note(lb):
    """How the lines of several systems read apart, for a caption."""
    if len(lb.systems) < 2:
        return ''
    return ' The dashed line is %s.' % lb.base['legend']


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


def systems_legend(ax, S):
    """The systems' lines named in a frame at the panel's top right."""
    fs.legend(ax, [fs.handle(s) for s in S], [s['legend'] for s in S], ncol=len(S) if len(S) <= 3 else 2)


def hbars(ax, ys, vals, height, colour, s, pattern=None, size=6.5):
    """Bars of ratios growing from the 1.00 line, each labelled at its end."""
    for y, v in zip(ys, vals):
        lo, hi = min(v, 1.0), max(v, 1.0)
        bars = ax.barh(y, hi - lo, left=lo, height=height, **fs.bar_kw(s, colour))
        fs.hatch(ax, bars, pattern, colour)
        ax.text(v * 1.03 if v >= 1 else v / 1.03, y, '%.2f' % v, ha='left' if v >= 1 else 'right', va='center',
                fontsize=size, color=fs.INK)


def relative(lb, out, made, cats, groups, unit, caption, left, gm=None, size=6.5):
    """The relative figure, horizontal bars of ratios from the base's 1.00
    line on a log 2 axis, one row of bars for each category and in each row
    one bar for each group (system, colour, legend, hatching, values). gm
    is a last row set apart, a list of (system, colour, value). The legend
    stands in rows kept empty at the top of the panel."""
    nb = len(groups)
    rows = len(cats) + (2 if gm else 0)
    h = 0.8 / nb
    per = max(nb * 0.12, 0.16 if len(cats) > 10 else 0.32)
    hs = [fs.handle(s, 'bar', colour, pattern) for s, colour, _, pattern, _ in groups]
    hl = [g[2] for g in groups]
    if gm and len(gm) == 1:
        hs.append(fs.handle({}, 'bar', fs.EDGE))
        hl.append('geometric mean')
    ncol = min(len(hs), 4)
    room = (0.14 + math.ceil(len(hs) / float(ncol)) * 0.2) / per + 0.3
    height = 0.45 + 0.75 + (rows + room) * per
    fig, axs = fs.figure(height, left=left, top=0.45, right=0.2)
    ax = axs[0][0]
    vals = [v for g in groups for v in g[4]] + [g[2] for g in gm or []]
    lo, hi = fs.ratio_axis(ax, vals)
    for b, (s, colour, _, pattern, v) in enumerate(groups):
        off = (b - (nb - 1) / 2.0) * h
        hbars(ax, [i + off for i in range(len(cats))], v, h * 0.86, colour, s, pattern, size)
    ticks, labels = list(range(len(cats))), list(cats)
    for b, (s, colour, v) in enumerate(gm or []):
        hbars(ax, [rows - 1 + (b - (len(gm) - 1) / 2.0) * h], [v], h * 0.86, colour, s, None, size + 1)
    if gm:
        ticks.append(rows - 1)
        labels.append('geometric mean')
        ax.axhline(len(cats), color=fs.FAINT, lw=0.6)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels)
    if gm:
        ax.get_yticklabels()[-1].set_fontweight('bold')
    ax.set_ylim(rows - 0.5, -0.6 - room)
    fs.categories(ax, 'y')
    ax.tick_params(axis='y', labelsize=fs.SIZE - (2 if len(cats) > 25 else 1))
    who, base = rel_names(lb)
    ax.set_xlabel('%s, log scale, higher is better' % unit)
    fs.direction(ax, lo, hi, '%s faster' % who, '%s slower' % who)
    fs.legend(ax, hs, hl, ncol=ncol)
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
                           fs.HATCHES[k % len(fs.HATCHES)], [fs.fnum(r[2 + b]) for r in rows]))
    who, base = rel_names(lb)
    relative(lb, out, made, [r[1] for r in rows], groups, '%s queries/s / %s queries/s' % (who, base),
             'How much faster or slower is %s than %s on each sysbench workload? Queries per second of %s divided by '
             'those of %s over %s, by client threads, each the median of %s. Bars right of the 1.00 line mean %s is '
             'faster, on a log scale where twice as fast and twice as slow are as long.'
             % (lb.relfor, base, names(lb.rel), base, desc, count(lb.runs, 'run'), who), left=1.25, size=6)


def sysbench_throughput(lb, agg, out, desc, made):
    """Queries per second by client threads, one panel for each workload."""
    wls, thr, S = lb.workloads, lb.threads, lb.systems
    n = len(wls)
    rows = 2 if n > 4 else 1
    cols = int(math.ceil(n / rows))
    height = 0.6 + 0.75 + rows * 1.5 + (rows - 1) * 0.5
    fig, axs = fs.figure(height, rows, cols, sharex=True, top=0.6, left=0.8, hspace=0.5, wspace=0.35)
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
                        capsize=2, capthick=0.7, **fs.line_kw(s, 1.1, marker=True))
            top = max(top, max(z))
        fs.counts_axis(ax, 'y', top * 1.15)
        fs.short_cue(ax, wls[i]['name'], 'higher')
        if i % cols == 0:
            ax.set_ylabel('Throughput [queries/s]')
        if i // cols == rows - 1 or i + cols >= n:
            ax.set_xlabel('Client threads')
            ax.tick_params(axis='x', labelbottom=True)
    axs[0][0].set_xticks(range(len(thr)))
    axs[0][0].set_xticklabels([str(t) for t in thr])
    axs[0][0].set_xlim(-0.35, len(thr) - 0.65)
    for a in axs.flat:
        a.xaxis.set_minor_locator(fs.ticker.NullLocator())
    fig.align_ylabels(axs[:, 0])
    fig.text(0.8 / fs.WIDTH, 1 - 0.12 / height, '↑ higher is better in every panel', ha='left', va='top',
             fontsize=fs.SIZE - 1.5, color=fs.MUTED)
    fs.legend_above(fig, [fs.handle(s, 'point') for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    fs.save(fig, out, 'throughput',
            'How does throughput grow with client threads? Queries per second of %s for each sysbench workload over %s '
            'as client threads grow, %s. Higher is better.'
            % (names(S), desc, runs_text(lb.runs, 'error bars') if spread else 'from runs that agreed'), made)


def sysbench_over_time(lb, agg, out, desc, made, wl):
    """Queries per second and p95 latency over the measured run, at one
    thread count, sharing the time axis."""
    S = lb.systems
    wname = {w['key']: w['name'] for w in lb.workloads}.get(wl, wl)
    height = 0.3 + 0.75 + 2 * 1.5 + 0.4
    fig, axs = fs.figure(height, 2, 1, sharex=True, left=0.8, hspace=0.3)
    a1, a2 = axs[0][0], axs[1][0]
    end, tq, tp = 0, 0, 0
    for s in S:
        t = fs.table(os.path.join(agg, 'tl-%s-%s.tsv' % (wl, s['key'])))
        e, q = stepped(a1, lb, t, 1, s, lb.step)
        _, p = stepped(a2, lb, t, 4, s, lb.step)
        end, tq, tp = max(end, e), max(tq, q), max(tp, p)
    fs.cue(a1, 'higher')
    a1.set_ylabel('Throughput\n[queries/s]')
    fs.counts_axis(a1, 'y', tq * fs.ROOM)
    fs.cue(a2, 'lower')
    a2.set_ylabel('p95 latency\n[ms]')
    fs.counts_axis(a2, 'y', tp * 1.15)
    a2.set_xlim(0, end)
    a2.set_xlabel('Time into the measured run [s]')
    fig.align_ylabels([a1, a2])
    systems_legend(a1, S)
    fs.footer(fig, lb)
    fs.save(fig, out, 'over-time-' + wl,
            'Is sysbench %s steady over the run? Queries per second (higher is better) and p95 latency (lower is better) '
            'of %s over the measured run over %s at %d client threads, averaged over each %d s step, %s. The p95 of a '
            'step is the median of its per-second p95s.%s'
            % (wname, names(S), desc, lb.tl_threads, lb.step, runs_text(lb.runs), lines_note(lb)), made)


# --- TPC-C -------------------------------------------------------------------

def tpcc(lb, agg, out, made):
    if lb.rel:
        rows = fs.table(os.path.join(agg, 'rel.tsv'))
        who, base = rel_names(lb)
        groups = [(s, s['colour'], s['legend'], fs.HATCHES[i % len(fs.HATCHES)], [fs.fnum(r[2 + i]) for r in rows])
                  for i, s in enumerate(lb.rel)]
        relative(lb, out, made, [r[1] for r in rows], groups, '%s new orders/min / %s new orders/min' % (who, base),
                 'How much faster or slower is %s than %s on TPC-C? New orders per minute of %s divided by those of %s '
                 'for each case of the HammerDB TPROC-C driver, each the median of %s. Bars right of the 1.00 line mean '
                 '%s is faster.' % (lb.relfor, base, names(lb.rel), base, count(lb.runs, 'run'), who), left=1.75)
    for c in lb.cases:
        ck, cn = c['key'], c['name']
        cw = cn.replace(', ', ' and ').replace('VUs', 'virtual users')
        tpcc_over_time(lb, agg, out, made, c, cw)
        res = {s['key']: fs.table(os.path.join(agg, 'res-%s-%s.tsv' % (ck, s['key']))) for s in lb.systems}
        resources(lb, out, made, res, 'resources-' + ck, 10, 'write', (0, c['window_s']), 'Time into the timed window [s]',
                  'What does the server do during TPC-C with %s?' % cw,
                  'during the timed window of TPC-C with %s, over each 10 s step and the median of the runs' % cw)
        tpcc_latency(lb, agg, out, made, c, cw)


def tpcc_over_time(lb, agg, out, made, c, cw):
    """New orders per minute over the timed window."""
    S = lb.systems
    fig, axs = fs.figure(0.3 + 0.75 + 2.1, left=0.8)
    ax = axs[0][0]
    top = max(stepped(ax, lb, fs.table(os.path.join(agg, 'nopm-%s-%s.tsv' % (c['key'], s['key']))), 1, s, 10)[1]
              for s in S)
    fs.counts_axis(ax, 'y', top * fs.ROOM)
    ax.set_xlim(0, c['window_s'])
    fs.cue(ax, 'higher')
    ax.set_ylabel('New orders [per min]')
    ax.set_xlabel('Time into the timed window [s]')
    systems_legend(ax, S)
    fs.footer(fig, lb)
    fs.save(fig, out, 'over-time-' + c['key'],
            'Is TPC-C throughput steady over the run? New orders per minute of %s over the timed window of TPC-C with %s, '
            'over each 10 s step, %s. Higher is better.%s' % (names(S), cw, runs_text(lb.runs), lines_note(lb)), made)


def tpcc_latency(lb, agg, out, made, c, cw):
    """The p95 and p99 response time of each transaction, the systems side
    by side, the p99 in the system's light tint, each bar hatched apart."""
    S = lb.systems
    t = fs.table(os.path.join(agg, 'lat-%s.tsv' % c['key']))
    fig, axs = fs.figure(0.3 + 0.6 + 2.3, left=0.8, bottom=0.6)
    ax = axs[0][0]
    w = 0.8 / (2 * len(S))
    handles, hl, top = [], [], 0
    for j, s in enumerate(S):
        for p, (pc, colour) in enumerate((('p95', s['colour']), ('p99', s['light']))):
            k = 2 * j + p
            pattern = fs.HATCHES[k % len(fs.HATCHES)]
            xs = [i + (k - (2 * len(S) - 1) / 2.0) * w for i in range(len(t))]
            m, a, z = minmax(t, 2 + 6 * j + 3 * p)
            fs.hatch(ax, ax.bar(xs, m, width=w * 0.92, **fs.bar_kw(s, colour)), pattern, colour)
            if lb.runs > 1:
                ax.errorbar(xs, m, yerr=yerr(m, a, z), fmt='none', ecolor=fs.WHISKER, elinewidth=0.6, capsize=1.5,
                            capthick=0.6)
            top = max(top, max(z))
            handles.append(fs.handle(s, 'bar', colour, pattern))
            hl.append('%s %s' % (s['legend'], pc) if len(S) > 1 else pc)
    ax.set_xticks(range(len(t)))
    ax.set_xticklabels([r[1] for r in t])
    fs.categories(ax, 'x')
    fs.counts_axis(ax, 'y', top * (1.45 if len(handles) <= 4 else 1.7))
    fs.cue(ax, 'lower')
    ax.set_ylabel('Response time [ms]')
    fs.legend(ax, handles, hl, ncol=min(len(handles), 4 if len(S) == 1 else 2))
    fs.footer(fig, lb)
    fs.save(fig, out, 'latency-' + c['key'],
            'How long does each TPC-C transaction take? The 95th and 99th percentile response time of each transaction '
            'of %s with %s over the whole run, %s. Lower is better. HammerDB\'s time profile keeps no time of day, so '
            'there is none over time.' % (names(S), cw, runs_text(lb.runs, 'error bars')), made)


# --- the server beneath a run --------------------------------------------------

MEASURES = [('cpu', 1, 'Server CPU busy', '%'), ('disk', 2, 'Disk %s', 'MB/s'), ('cache', 3, 'Page cache', '% of RAM')]


def idle(key, vals):
    """Whether a measure is left out, at zero throughout, or for a disk
    under 1 MB/s, the few kilobytes of the monitors' own writes."""
    fin = [v for v in vals if not math.isnan(v)]
    return not fin or max(fin) == 0 or (key == 'disk' and max(fin) < 1)


def resources(lb, out, made, res, name, width, disk, xlim, xlabel, question, during):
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
    top = 0.6 if len(S) > 1 else 0.3
    height = top + 0.75 + len(keep) * 1.05 + (len(keep) - 1) * 0.35
    fig, axs = fs.figure(height, len(keep), 1, sharex=True, top=top, left=0.8, hspace=0.35)
    for ax, (key, col, label, unit) in zip([a[0] for a in axs], keep):
        hi = 0
        for s in S:
            rs = [r for r in res[s['key']] if not math.isnan(fs.fnum(r[col]))]
            if not rs:
                continue
            x, y = intervals([fs.fnum(r[0]) for r in rs], [fs.fnum(r[col]) for r in rs], width)
            # One system's measures take their own colours, several systems
            # their systems' colours and dashes, the measure told by its panel.
            if len(S) == 1:
                fs.step(ax, x, y, s, colour=fs.MEASURE[key])
                ax.fill_between(x, 0, y, step='pre', color=fs.MEASURE[key], alpha=0.12, linewidth=0)
            else:
                fs.step(ax, x, y, s)
            hi = max(hi, max(y))
        fs.cue(ax, label='%s [%s]' % (label, unit))
        if unit.startswith('%'):
            ax.set_ylim(0, 100)
            ax.set_yticks([0, 50, 100])
            ax.yaxis.set_minor_locator(fs.ticker.MultipleLocator(10))
        else:
            fs.counts_axis(ax, 'y', hi * 1.15)
    axs[-1][0].set_xlim(*xlim)
    axs[-1][0].set_xlabel(xlabel)
    if len(S) > 1:
        fs.legend_above(fig, [fs.handle(s) for s in S], [s['legend'] for s in S])
    fs.footer(fig, lb)
    def phrase(m):
        return m[2][0].lower() + m[2][1:]
    shown = [phrase(m) for m in keep]
    shown = ', '.join(shown[:-1]) + ' and ' + shown[-1] if len(shown) > 1 else shown[0]
    shown = shown[0].upper() + shown[1:]
    note = ''
    if left_out:
        note = ' The %s stayed %s throughout and %s not drawn.' % (
            ' and '.join(phrase(m) for m in left_out),
            'under 1 MB/s' if [m[0] for m in left_out] == ['disk'] else 'at or near zero',
            'is' if len(left_out) == 1 else 'are')
    fs.save(fig, out, name, '%s %s of %s %s.%s%s' % (question, shown, names(S), during, note, lines_note(lb)), made)


# --- analytic ------------------------------------------------------------------

def olap(lb, agg, out, bench, made):
    # The benchmark's name for captions, and what follows it, a driver or
    # a part of the data.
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
              'Time from the first timed query [s]', 'What does the server do during the %s queries?' % name,
              'during the timed %s queries, each second, from the run of median total time' % name)


def olap_relative(lb, agg, out, made, name, of):
    """Each query's speed relative to the base, sorted from the fastest to
    the slowest, and the geometric mean set apart."""
    rows = fs.table(os.path.join(agg, 'rel.tsv'))
    body, gm = rows[:-1], rows[-1]
    body.sort(key=lambda r: -fs.fnum(r[2]))
    nr = len(lb.rel)
    groups = [(s, s['colour'], s['legend'], fs.HATCHES[i % len(fs.HATCHES)], [fs.fnum(r[2 + i]) for r in body])
              for i, s in enumerate(lb.rel)]
    gms = [(s if nr > 1 else {}, s['colour'] if nr > 1 else fs.EDGE, fs.fnum(gm[2 + i])) for i, s in enumerate(lb.rel)]
    who, base = rel_names(lb)
    relative(lb, out, made, [r[1] for r in body], groups, '%s time / %s time' % (base, who),
             'Which %s queries is %s faster or slower on than %s, and by how much? The speed of %s on each %s relative '
             'to %s, the time of %s divided by that of %s, each the median of %s, sorted from the fastest to the slowest. '
             'Bars right of the 1.00 line mean %s is faster, and the last bar is the geometric mean over all queries.'
             % (name, lb.relfor, base, names(lb.rel), of, base, base, who, count(lb.runs, 'run'), who),
             left=1.1, gm=gms, size=6)


def olap_seconds(lb, agg, out, made, name, of):
    """Seconds per query on a log axis over the data's own span, the
    systems side by side, the legend in room above the tallest bar."""
    S = lb.systems
    t = fs.table(os.path.join(agg, 'queries.tsv'))
    nq, ns = len(t), len(S)
    rot = nq > 30
    bottom = 0.95 if rot else 0.7
    fig, axs = fs.figure(0.3 + bottom + 2.4, bottom=bottom, left=0.8)
    ax = axs[0][0]
    fs.seconds_axis(ax, min(fs.fnum(r[3 + 3 * j]) for r in t for j in range(ns)),
                    max(fs.fnum(r[4 + 3 * j]) for r in t for j in range(ns)), room=1.35)
    floor = ax.get_ylim()[0]
    w = 0.8 / ns
    spread = False
    for j, s in enumerate(S):
        xs = [i + (j - (ns - 1) / 2.0) * w for i in range(nq)]
        m, a, z = minmax(t, 2 + 3 * j)
        pattern = fs.HATCHES[j % len(fs.HATCHES)]
        fs.hatch(ax, ax.bar(xs, [v - floor for v in m], bottom=floor, width=w * 0.88, **fs.bar_kw(s)), pattern,
                 s['colour'])
        if any(zz > aa for aa, zz in zip(a, z)):
            spread = True
            ax.errorbar(xs, m, yerr=yerr(m, a, z), fmt='none', ecolor=fs.WHISKER, elinewidth=0.6, capsize=0)
    ax.set_xticks(range(nq))
    ax.set_xticklabels([r[1] for r in t], rotation=90 if rot else 0, fontsize=fs.SIZE - (2 if rot else 1))
    fs.categories(ax, 'x')
    ax.set_xlim(-0.6, nq - 0.4)
    fs.cue(ax, 'lower')
    ax.set_ylabel('Query time [s]')
    fs.legend(ax, [fs.handle(s, 'bar', None, fs.HATCHES[j % len(fs.HATCHES)]) for j, s in enumerate(S)],
              [s['legend'] for s in S], ncol=min(ns, 3))
    fs.footer(fig, lb)
    fs.save(fig, out, 'seconds',
            'How long does each %s take? Seconds per %s of %s on a log scale, %s. Lower is better.'
            % (name + ' query', of, names(S),
               runs_text(lb.runs, 'error bars') if spread else 'the median of the runs, which agreed'), made)


def olap_over_time(lb, agg, out, made, name, of):
    """The timed queries in run order, each a step as wide and as high as
    its time, one panel for each system on shared axes."""
    S = lb.systems
    height = 0.3 + 0.75 + len(S) * 1.5 + (len(S) - 1) * 0.35
    fig, axs = fs.figure(height, len(S), 1, sharex=True, sharey=True, left=0.8, hspace=0.35)
    xmax = max(lb.tend)
    for ax, s in zip([a[0] for a in axs], S):
        tl = fs.table(os.path.join(agg, 'tl-%s.tsv' % s['key']))
        segs = tl[:-1]
        x = [fs.fnum(r[0]) for r in segs] + [fs.fnum(tl[-1][0])]
        y = [fs.fnum(r[1]) for r in segs]
        y.append(y[-1])
        fs.step(ax, x, y, s, where='post')
        # The longest queries, named over their steps where they are wide
        # enough to hold a name.
        for r in sorted(segs, key=lambda r: -fs.fnum(r[1]))[:4]:
            if fs.fnum(r[1]) >= 0.05 * xmax:
                ax.text(fs.fnum(r[0]) + fs.fnum(r[1]) / 2, fs.fnum(r[1]) * 1.15, r[2], ha='center', va='bottom',
                        fontsize=fs.SIZE - 2, color=fs.INK)
        fs.cue(ax, 'lower', s['legend'])
        ax.set_ylabel('Query time [s]')
    fs.seconds_axis(axs[0][0], lb.qmin, lb.qmax * 1.8)
    axs[-1][0].set_xlim(0, xmax)
    axs[-1][0].set_xlabel('Time from the first timed query [s]')
    fs.footer(fig, lb)
    fs.save(fig, out, 'over-time',
            'Which %s queries take the run\'s time? Each timed %s of %s in the order the run sent them, drawn as a step '
            'as wide as its time and as high as its time on a log scale, from the run of median total time, with the '
            'longest named. Lower is better.' % (name, of, names(S)), made)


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
