#!/usr/bin/env python3
"""Four candidate figure styles, A to D, drawn for six key figures, so
that one can be chosen for plot/figstyle.py. This is a review aid and no
part of a run.

    python3 -I variants/draw.py OUT

OUT gets A/ to D/, each with the six figures as PNG at 300 dpi, SVG and
PDF and a caption file each. The three over-time figures are drawn from
the committed tables of three baselines. No baseline has a second
system, so the three relative figures use made-up ratios of a system
named "Turborel (synthetic)" against the baseline's own system, to show
the layout alone. Their numbers mean nothing, and the captions say so.

    A  minimal, after Tufte, with direct labels and the one series that
       matters in colour
    B  a two-column systems paper, 3.33 in wide, a Times face, no title
    C  a technical report, boxed axes with inward ticks, a dotted grid,
       units in brackets and line styles that read in greyscale
    D  clean and modern after the Nature guidelines, panel letters,
       restrained colour, 180 mm wide
"""
import json, logging, math, os, random, sys, tomllib, warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import patheffects, ticker  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, 'results')
CB = os.path.join(RES, 'clickbench-clickhouse-20261201T063223Z', 'plots', 'full', 'agg')
SB = os.path.join(RES, 'sysbench-postgresql-20261201T014227Z', 'plots', 'sysbench', 'agg')
TPCC = os.path.join(RES, 'tpcc-postgresql-20261130T170928Z', 'plots', 'tpcc', 'agg')
TPCH = os.path.join(RES, 'tpch-hammerdb-postgresql-20261201T001841Z', 'plots', 'sf10', 'agg')
SERIF = ['Liberation Serif', 'Nimbus Roman', 'Times New Roman', 'DejaVu Serif']
SANS = ['Liberation Sans', 'Nimbus Sans', 'Helvetica', 'Arial', 'DejaVu Sans']
MODERN = ['Lato', 'Liberation Sans', 'Helvetica', 'Arial', 'DejaVu Sans']

STYLES = {
    'A': dict(note='Minimal, after Tufte. Direct labels, no box, no grid, muted colour but for the series that matters.',
              width=6.0, family='serif', fonts=SERIF, size=8.5, spines='range', ticks='out', minor=False, grid=None,
              legend='direct', title=True, footer=True, letters=False, styles=False, relmark='lollipop', mute=True,
              brackets=False, markers=False, lw=1.2, axw=0.6),
    'B': dict(note='Two-column systems paper. 3.33 in wide, Times at 7 to 8 pt, 0.5 pt axes, frameless legend in an empty corner, '
                   'no title, the caption carries it.',
              width=3.33, family='serif', fonts=SERIF, size=7.5, spines='lb', ticks='out', minor=False, grid='light',
              legend='corner', title=False, footer=False, letters=False, styles=False, relmark='bar', mute=False,
              brackets=False, markers=True, lw=1.0, axw=0.5),
    'C': dict(note='Technical report. Boxed axes with inward ticks on all sides, minor ticks, a fine dotted grid, '
                   'units in brackets, line styles that survive greyscale print.',
              width=6.5, family='sans-serif', fonts=SANS, size=9, spines='box', ticks='in', minor=True, grid='dotted',
              legend='box', title=False, footer=True, letters=False, styles=True, relmark='hatch', mute=False,
              brackets=True, markers=False, lw=1.1, axw=0.8),
    'D': dict(note='Clean and modern, after the Nature figure guidelines. 180 mm wide, panel letters, restrained colour, '
                   'no grid, legend above the panel.',
              width=7.08, family='sans-serif', fonts=MODERN, size=7.5, spines='lb', ticks='out', minor=False, grid=None,
              legend='top', title=False, footer=True, letters=True, styles=False, relmark='bar', mute=False,
              brackets=False, markers=False, lw=1.1, axw=0.6),
}
MUTED = '#9a9a9a'
INK = '#222222'
EDGE = '#333333'
LINESTYLES = ['-', (0, (5, 2)), (0, (6, 2, 1.5, 2))]


def table(path):
    with open(path) as f:
        return [l.rstrip('\n').split('\t') for l in f if l.strip() and not l.startswith('#')]


def labels(agg):
    with open(os.path.join(agg, 'labels.json')) as f:
        return json.load(f)


def other_system():
    """The synthetic system's look, from its own meta.toml, with its own
    name and no version, as it was never measured."""
    with open(os.path.join(ROOT, 'systems', 'turborel', 'meta.toml'), 'rb') as f:
        m = tomllib.load(f)
    return dict(key='synthetic', legend=m['display'] + ' (synthetic)', name=m['display'], colour=m['colour'],
                outline='', tints=m.get('tints', []), point=7)


# --- the style ---------------------------------------------------------------

def setup(st):
    plt.rcdefaults()
    plt.rcParams.update({
        'font.family': st['family'], 'font.serif': SERIF, 'font.sans-serif': st['fonts'], 'font.size': st['size'],
        'axes.labelsize': st['size'], 'xtick.labelsize': st['size'] - 1, 'ytick.labelsize': st['size'] - 1,
        'legend.fontsize': st['size'] - 1, 'axes.linewidth': st['axw'], 'xtick.major.width': st['axw'],
        'ytick.major.width': st['axw'], 'xtick.minor.width': st['axw'] * 0.7, 'ytick.minor.width': st['axw'] * 0.7,
        'xtick.direction': st['ticks'], 'ytick.direction': st['ticks'], 'xtick.major.size': 3, 'ytick.major.size': 3,
        'xtick.minor.size': 1.6, 'ytick.minor.size': 1.6, 'axes.edgecolor': '#333333', 'text.color': INK,
        'axes.labelcolor': INK, 'xtick.color': '#333333', 'ytick.color': '#333333', 'legend.frameon': False,
        'svg.fonttype': 'path', 'pdf.fonttype': 42, 'svg.hashsalt': 'turborel-bench', 'axes.axisbelow': True,
        'mathtext.default': 'regular', 'lines.linewidth': st['lw'],
    })


def axes_style(ax, st, xlog=False):
    if st['spines'] in ('lb', 'range'):
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
    if st['spines'] == 'range':
        for s in ('left', 'bottom'):
            ax.spines[s].set_position(('outward', 4))
            ax.spines[s].set_color('#777777')
    if st['spines'] == 'box':
        ax.tick_params(which='both', top=True, right=True)
    if st['minor']:
        if not xlog and ax.get_xscale() == 'linear':
            ax.xaxis.set_minor_locator(ticker.AutoMinorLocator())
        if ax.get_yscale() == 'linear':
            ax.yaxis.set_minor_locator(ticker.AutoMinorLocator())
    if st['grid'] == 'dotted':
        ax.grid(True, which='major', linestyle=':', linewidth=0.5, color='#888888')
    elif st['grid'] == 'light':
        ax.grid(True, axis='y', linewidth=0.3, color='#dddddd')
    else:
        ax.grid(False)


def unit_label(st, name, unit, better=None):
    """An axis title with its unit, and the way that is better."""
    if not unit:
        t = name
    else:
        t = '%s [%s]' % (name, unit) if st['brackets'] else '%s (%s)' % (name, unit)
    if better:
        t += ', %s is better' % better if not st['letters'] else '  (%s is better)' % better
    return t


def cue(ax, st, better):
    """The way that is better, as a small arrow above the panel's left
    end, where no data and no legend is."""
    ax.text(0, 1.03, '%s %s is better' % ('\u2191' if better == 'higher' else '\u2193', better), transform=ax.transAxes,
            ha='left', va='bottom', fontsize=st['size'] - 1.5, color='#555555')


def human(v, _=None):
    a = abs(v)
    if a >= 1e6:
        return ('%.1fM' % (v / 1e6)).replace('.0M', 'M')
    if a >= 1e3:
        return ('%.1fk' % (v / 1e3)).replace('.0k', 'k')
    return '0' if v == 0 else '%g' % v


def seconds_label(v, _=None):
    return '%g ms' % round(v * 1000, 6) if v < 0.1 else '%g s' % round(v, 6)


def ratio_label(v, _=None):
    return ('%.2f' % v).rstrip('0').rstrip('.') + '×'


def colour_of(s, st, key=True):
    return s['colour'] if (key or not st['mute']) else MUTED


def line(ax, x, y, s, st, i=0, key=True, where='pre', label=None, marker=None):
    """A step line of system s. A light colour gets a dark outline, and in
    the greyscale style a dark core inside a band of its colour."""
    c = colour_of(s, st, key)
    ls = LINESTYLES[i % 3] if st['styles'] else '-'
    pe = None
    if s.get('outline') and key:
        if st['styles']:
            pe = [patheffects.Stroke(linewidth=st['lw'] + 2.6, foreground=c), patheffects.Normal()]
            c = EDGE
        else:
            pe = [patheffects.Stroke(linewidth=st['lw'] + 1.8, foreground=s['outline']), patheffects.Normal()]
    w = st['lw'] + (0.6 if s.get('outline') and not st['styles'] else 0)
    return ax.step(x, y, where=where, color=c, lw=w, linestyle=ls, path_effects=pe, label=label)


def footer(fig, st, lb, extra=''):
    if not st['footer']:
        return
    # Host and versions on two lines, so a long list never runs into the
    # host however narrow the figure.
    h = fig.get_figheight()
    pt = (st['size'] - 3) * 1.3 / 72.0
    kw = dict(fontsize=st['size'] - 3, color='#888888', ha='left', va='bottom')
    fig.text(0.01, (0.04 + pt) / h, lb['host'], **kw)
    fig.text(0.01, 0.04 / h, lb['versions'] + extra, **kw)


def title(fig, st, text):
    if st['title']:
        fig.text(0.01, 0.99, text, fontsize=st['size'] + 0.5, ha='left', va='top', color='#444444')


def letter(ax, st, ch):
    if st['letters']:
        ax.text(-0.07 if st['width'] > 5 else -0.18, 1.06, ch, transform=ax.transAxes, fontsize=st['size'] + 1.5,
                weight='bold', va='bottom', ha='left')


def legend(ax, st, handles=None, loc='best', fig=None):
    if st['legend'] == 'corner':
        ax.legend(handles=handles, loc=loc, frameon=False, handlelength=1.8, borderaxespad=0.3)
    elif st['legend'] == 'box':
        lg = ax.legend(handles=handles, loc=loc, frameon=True, fancybox=False, edgecolor='#333333', handlelength=2.2)
        lg.get_frame().set_linewidth(0.6)
    elif st['legend'] == 'top':
        ax.legend(handles=handles, loc='lower right', bbox_to_anchor=(1.0, 1.01), ncol=4, frameon=False,
                  handlelength=1.6, borderaxespad=0.1, columnspacing=1.2)


def save(fig, out, name, caption):
    for ext, kw in (('png', dict(dpi=300, metadata={'Software': None})), ('svg', dict(metadata={'Date': None})),
                    ('pdf', dict(metadata={'CreationDate': None}))):
        fig.savefig(os.path.join(out, name + '.' + ext), **kw)
    plt.close(fig)
    with open(os.path.join(out, name + '.caption.txt'), 'w') as f:
        f.write(caption + '\n')


def frame(st, h_in, rows=1, left=None, right=None, top=None, bottom=None, hspace=0.25):
    w = st['width']
    left = left if left is not None else (0.62 if w < 4 else 0.85)
    right = right if right is not None else 0.15
    top = top if top is not None else (0.45 if st['title'] or st['legend'] == 'top' or st['letters'] else 0.22)
    bottom = bottom if bottom is not None else (0.72 if st['footer'] else 0.42)
    fig, axs = plt.subplots(rows, 1, figsize=(w, h_in), sharex=True, squeeze=False)
    fig.subplots_adjust(left=left / w, right=1 - right / w, top=1 - top / h_in, bottom=bottom / h_in, hspace=hspace)
    return fig, [a[0] for a in axs]


# --- the figures -------------------------------------------------------------

def cb_over_time(st, out):
    """Each ClickBench query's time in run order, as a step on a log axis."""
    lb = labels(CB)
    s = lb['systems'][0]
    tl = table(os.path.join(CB, 'tl-%s.tsv' % s['key']))
    segs = tl[:-1]
    x = [float(r[0]) for r in segs] + [float(tl[-1][0])]
    y = [float(r[1]) for r in segs]
    y.append(y[-1])
    h = 1.9 if st['width'] < 4 else 2.4
    fig, (ax,) = frame(st, h, right=1.15 if st['legend'] == 'direct' else None)
    ax.set_yscale('log')
    if st['relmark'] != 'hatch':
        ax.fill_between(x, 1e-9, y, step='post', color=s['colour'], alpha=0.16 if not s.get('outline') else 0.3, lw=0)
    line(ax, x, y, s, st, where='post', label=s['legend'])
    # A framed legend inside the box needs the top of the panel free.
    ax.set_ylim(min(y) / 1.3, max(y) * (15 if st['legend'] == 'box' else 2.2))
    ax.set_xlim(0, x[-1])
    ax.yaxis.set_major_locator(ticker.LogLocator(base=10))
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(seconds_label))
    ax.yaxis.set_minor_formatter(ticker.NullFormatter())
    for r in sorted(segs, key=lambda r: -float(r[1]))[:4]:
        if float(r[1]) > 0.05 * x[-1]:
            ax.text(float(r[0]) + float(r[1]) / 2, float(r[1]) * 1.15, r[2], ha='center', va='bottom',
                    fontsize=st['size'] - 1.5, color='#444444')
    ax.set_xlabel(unit_label(st, 'Time from the first query', 's'))
    ax.set_ylabel(unit_label(st, 'Query time', 's'))
    cue(ax, st, 'lower')
    axes_style(ax, st)
    if st['legend'] == 'direct':
        ax.text(x[-1] * 1.01, y[-1], s['legend'], va='center', ha='left', fontsize=st['size'] - 1, color=INK)
    else:
        legend(ax, st, loc='upper right' if st['legend'] == 'box' else 'best')
    title(fig, st, 'ClickBench, each query in run order')
    footer(fig, st, lb)
    save(fig, out, 'clickbench-over-time',
         'Each timed ClickBench query of %s in the order the run sent them, a step as wide as its time and as high as '
         'its time on a log scale, from the run of median total time, with the longest named. Lower is better.' % s['legend'])


def steps_of(t, c, width):
    sec = [float(r[0]) for r in t]
    return [sec[0] - width] + sec, [float(t[0][c])] + [float(r[c]) for r in t]


def band_line(ax, st, t, c0, s, width, i=0, key=True):
    x, m = steps_of(t, c0, width)
    _, a = steps_of(t, c0 + 1, width)
    _, z = steps_of(t, c0 + 2, width)
    ax.fill_between(x, a, z, step='pre', color=colour_of(s, st, key), alpha=0.18 if st['relmark'] != 'hatch' else 0.12, lw=0)
    line(ax, x, m, s, st, i, key, label=s['legend'])
    if st['markers'] and len(t) <= 20:
        mid = [float(r[0]) - width / 2 for r in t]
        ax.plot(mid, [float(r[c0]) for r in t], linestyle='none', marker='s', markersize=2.6, color=s['colour'],
                markeredgewidth=0)
    return max(z), x[-1]


def sb_over_time(st, out):
    """Queries per second and p95 latency over the run, shared time axis."""
    lb = labels(SB)
    s = lb['systems'][0]
    t = table(os.path.join(SB, 'tl-oltp_read_write-%s.tsv' % s['key']))
    h = 2.7 if st['width'] < 4 else 3.4
    fig, (a1, a2) = frame(st, h, rows=2, right=1.15 if st['legend'] == 'direct' else None, hspace=0.32)
    q, end = band_line(a1, st, t, 1, s, lb['step'])
    p, _ = band_line(a2, st, t, 4, s, lb['step'])
    # A framed legend inside the box gets headroom of its own.
    a1.set_ylim(0, q * (1.4 if st['legend'] == 'box' else 1.15))
    a2.set_ylim(0, p * 1.18)
    a2.set_xlim(0, end)
    a1.yaxis.set_major_locator(ticker.MaxNLocator(4))
    a1.yaxis.set_major_formatter(ticker.FuncFormatter(human))
    a2.yaxis.set_major_locator(ticker.MaxNLocator(4))
    a1.set_ylabel(unit_label(st, 'Throughput', 'queries/s').replace(' (', '\n(').replace(' [', '\n['))
    a2.set_ylabel(unit_label(st, 'p95 latency', 'ms').replace(' (', '\n(').replace(' [', '\n['))
    cue(a1, st, 'higher')
    cue(a2, st, 'lower')
    a2.set_xlabel(unit_label(st, 'Time into the measured run', 's'))
    for ax in (a1, a2):
        axes_style(ax, st)
    fig.align_ylabels([a1, a2])
    letter(a1, st, 'a')
    letter(a2, st, 'b')
    if st['legend'] == 'direct':
        a1.text(end * 1.01, float(t[-1][1]), s['legend'], va='center', fontsize=st['size'] - 1)
    else:
        legend(a1, st, loc='upper right' if st['legend'] == 'box' else 'best')
    title(fig, st, 'sysbench read-write, %d client threads' % lb['tl_threads'])
    footer(fig, st, lb)
    save(fig, out, 'sysbench-read-write-over-time',
         'Throughput (higher is better) and p95 latency (lower is better) of %s over the measured sysbench read-write run '
         'over 10M rows x 8 tables at %d client threads, each %d s step the median of %d runs, the band spanning the '
         'fastest to the slowest run.' % (s['legend'], lb['tl_threads'], lb['step'], lb['runs']))


def tpcc_over_time(st, out):
    lb = labels(TPCC)
    s = lb['systems'][0]
    c = lb['cases'][0]
    t = table(os.path.join(TPCC, 'nopm-%s-%s.tsv' % (c['key'], s['key'])))
    h = 1.9 if st['width'] < 4 else 2.4
    fig, (ax,) = frame(st, h, right=1.15 if st['legend'] == 'direct' else None)
    top, _ = band_line(ax, st, t, 1, s, 10)
    ax.set_ylim(0, top * (1.35 if st['legend'] == 'box' else 1.15))
    ax.set_xlim(0, c['window_s'])
    ax.yaxis.set_major_locator(ticker.MaxNLocator(4))
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(human))
    ax.set_ylabel(unit_label(st, 'New orders', 'per min'))
    cue(ax, st, 'higher')
    ax.set_xlabel(unit_label(st, 'Time into the timed window', 's'))
    axes_style(ax, st)
    if st['legend'] == 'direct':
        ax.text(c['window_s'] * 1.01, float(t[-1][1]), s['legend'], va='center', fontsize=st['size'] - 1)
    else:
        legend(ax, st, loc='upper right' if st['legend'] == 'box' else 'best')
    title(fig, st, 'TPC-C, %s' % c['name'])
    footer(fig, st, lb)
    save(fig, out, 'tpcc-w500-v64-over-time',
         'New orders per minute of %s over the timed window of TPC-C with 500 warehouses and 64 virtual users, each 10 s '
         'step the median of %d runs, the band spanning the fastest to the slowest run. Higher is better.'
         % (s['legend'], lb['runs']))


# --- the relative figures, on made-up ratios -----------------------------------

def made_up(n, seed):
    r = random.Random(seed)
    return [math.exp(r.gauss(0.6, 0.9)) for _ in range(n)]


def rel_axis(ax, st, vals):
    lo, hi = min(min(vals), 1 / 1.3) / 1.45, max(max(vals), 1.3) * 1.35
    ax.set_xscale('log', base=2)
    ax.set_xlim(lo, hi)
    ticks = [2.0 ** k for k in range(math.floor(math.log2(lo)), math.ceil(math.log2(hi)) + 1)]
    ax.xaxis.set_major_locator(ticker.FixedLocator([t for t in ticks if lo <= t <= hi]))
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(ratio_label))
    ax.xaxis.set_minor_locator(ticker.NullLocator())
    ax.axvline(1, color='#444444', lw=0.8, linestyle=(0, (4, 2)) if st['relmark'] != 'lollipop' else '-', zorder=3)
    at = -math.log2(lo) / (math.log2(hi) - math.log2(lo))
    kw = dict(transform=ax.transAxes, va='bottom', fontsize=st['size'] - 1.5, color='#555555', style='italic')
    if 1 - at > 0.25:
        ax.text(at + 0.015, 1.005, 'faster →', ha='left', **kw)
    if at > 0.18:
        ax.text(at - 0.015, 1.005, '← slower', ha='right', **kw)


def rel_marks(ax, st, ys, vals, h, colour, edge, hatch=None, size=None, labels_on=True):
    size = size or st['size'] - 2
    for y, v in zip(ys, vals):
        lo, hi = min(v, 1.0), max(v, 1.0)
        if st['relmark'] == 'lollipop':
            ax.plot([lo, hi], [y, y], color='#bbbbbb', lw=0.8, solid_capstyle='butt', zorder=2)
            ax.plot([v], [y], marker='o', markersize=3.6, color=colour, markeredgewidth=0, zorder=4)
        else:
            ax.barh(y, hi - lo, left=lo, height=h, facecolor=colour, edgecolor=edge, linewidth=0.5 if edge else 0,
                    hatch=hatch, zorder=2)
        if labels_on:
            ax.text(v * 1.05 if v >= 1 else v / 1.05, y, '%.2f' % v, ha='left' if v >= 1 else 'right', va='center',
                    fontsize=size, color='#333333')


def rel_figure(st, out, name, cats, groups, base, unit, ttl, caption, lb, gm=None):
    """groups are (legend, colour, hatch, values) rows of bars or dots."""
    nb = len(groups)
    rows = len(cats) + (2 if gm is not None else 0)
    per = max(nb * (0.1 if st['width'] < 4 else 0.115), 0.13 if len(cats) > 10 else 0.3)
    h = rows * per + (0.95 if st['footer'] else 0.75) + (0.3 if st['legend'] == 'top' or st['title'] else 0.12)
    longest = max(len(max(cats, key=len)), 0 if gm is None else (14 if st['width'] > 4 else 7))
    left = 0.06 * st['size'] * longest / 8.0 * 1.0 + 0.2
    above = st['title'] or st['legend'] == 'top' or (st['legend'] == 'corner' and nb > 1)
    if st['width'] < 4:
        h += 0.15
    two_rows = st['legend'] == 'corner' and nb > 1
    h += 0.2 if two_rows else 0
    fig, (ax,) = frame(st, h, left=left, top=(0.7 if two_rows else 0.5 if above else 0.25),
                       bottom=0.58 if st['width'] < 4 else None)
    vals = [v for g in groups for v in g[3]] + ([gm] if gm is not None else [])
    rel_axis(ax, st, vals)
    bh = 0.8 / nb
    for b, (lg, colour, hatch, v) in enumerate(groups):
        off = (b - (nb - 1) / 2.0) * bh
        rel_marks(ax, st, [i + off for i in range(len(cats))], v, bh * 0.86, colour,
                  EDGE if (hatch or st['relmark'] == 'hatch') else None, hatch, labels_on=nb <= 4)
    ticks, tl = list(range(len(cats))), list(cats)
    if gm is not None:
        rel_marks(ax, st, [rows - 1], [gm], 0.7 if nb == 1 else 0.5, '#333333', None, size=st['size'] - 1)
        ticks.append(rows - 1)
        tl.append('geometric mean' if st['width'] > 4 else 'geomean')
        ax.axhline(len(cats), color='#cccccc', lw=0.6)
    ax.set_yticks(ticks)
    ax.set_yticklabels(tl)
    if gm is not None:
        ax.get_yticklabels()[-1].set_fontweight('bold')
    ax.set_ylim(rows - 0.5, -0.7)
    ax.tick_params(axis='y', length=0, labelsize=st['size'] - (2 if len(cats) > 25 else 1))
    xl = unit_label(st, unit, '', 'higher')
    if st['width'] < 4:
        xl = xl.replace(', log scale, ', ', log scale,\n')
    ax.set_xlabel(xl)
    axes_style(ax, st, xlog=True)
    ax.grid(False, axis='y')
    if st['grid'] == 'dotted':
        ax.grid(True, axis='x', linestyle=':', linewidth=0.5, color='#888888')
    if st['spines'] == 'range':
        ax.spines['left'].set_visible(False)
    hs = [matplotlib.patches.Patch(facecolor=c, edgecolor=EDGE if (h_ or st['relmark'] == 'hatch') else c, hatch=h_,
                                   linewidth=0.5, label=lg) for lg, c, h_, _ in groups]
    if st['legend'] == 'direct':
        # The groups named once, beside the first row's marks.
        if nb > 1:
            for b, (lg, c, _, v) in enumerate(groups):
                off = (b - (nb - 1) / 2.0) * bh
                ax.text(max(v[0], 1) * 1.05 ** 0 * (1.35 if v[0] >= 1 else 1.12), off, lg, va='center', ha='left',
                        fontsize=st['size'] - 2, color=c if c != MUTED else '#666666')
    elif st['legend'] == 'corner' and nb > 1:
        # Four groups fill every corner, so the key goes above the panel.
        ax.legend(handles=hs, loc='lower center', bbox_to_anchor=(0.5, 1.06), ncol=2, frameon=False, handlelength=1.2,
                  columnspacing=0.8, borderaxespad=0.1)
    else:
        legend(ax, st, handles=hs, loc='lower right')
    title(fig, st, ttl)
    footer(fig, st, lb, ', Turborel synthetic')
    save(fig, out, name, caption + ' The ratios are made up, to show the layout alone, and mean nothing.')


def rel_cb(st, out):
    lb = labels(CB)
    o = other_system()
    qs = [r[1] for r in table(os.path.join(CB, 'queries.tsv'))]
    v = made_up(len(qs), 7)
    order = sorted(range(len(qs)), key=lambda i: -v[i])
    gm = math.exp(sum(map(math.log, v)) / len(v))
    base = lb['systems'][0]['legend']
    rel_figure(st, out, 'clickbench-relative', [qs[i] for i in order], [(o['legend'], o['colour'], None, [v[i] for i in order])],
               base, '%s time / %s time, log scale' % (lb['systems'][0]['name'], o['name']),
               'ClickBench, %s against %s' % (o['name'], base),
               'The speed of %s on each ClickBench query relative to %s, the base time over its time, sorted from the '
               'fastest to the slowest, with the geometric mean last. Right of the 1.00 line is faster.' % (o['legend'], base),
               lb, gm)


def rel_tpch(st, out):
    lb = labels(TPCH)
    o = other_system()
    qs = [r[1] for r in table(os.path.join(TPCH, 'queries.tsv'))]
    v = made_up(len(qs), 11)
    order = sorted(range(len(qs)), key=lambda i: -v[i])
    gm = math.exp(sum(map(math.log, v)) / len(v))
    base = lb['systems'][0]['legend']
    rel_figure(st, out, 'tpch-sf10-relative', [qs[i] for i in order], [(o['legend'], o['colour'], None, [v[i] for i in order])],
               base, '%s time / %s time, log scale' % (lb['systems'][0]['name'], o['name']),
               'TPC-H SF10, %s against %s' % (o['name'], base),
               'The speed of %s on each TPC-H SF10 query relative to %s over the HammerDB TPROC-H driver, the base time over '
               'its time, sorted from the fastest to the slowest, with the geometric mean last. Right of the 1.00 line is '
               'faster.' % (o['legend'], base), lb, gm)


def rel_sb(st, out):
    lb = labels(SB)
    o = other_system()
    wl = [w['name'] for w in lb['workloads']]
    thr = lb['threads']
    v = made_up(len(wl) * len(thr), 3)
    hatches = [None, '////', 'xxxx', '....']
    groups = []
    for k, t in enumerate(thr):
        if st['mute']:
            c = o['colour'] if k == len(thr) - 1 else ['#d4d4d4', '#b0b0b0', '#8a8a8a'][k % 3]
        else:
            c = o['tints'][k] if len(o['tints']) == len(thr) else o['colour']
        groups.append(('%d thread%s' % (t, '' if t == 1 else 's'), c, hatches[k] if st['relmark'] == 'hatch' else None,
                       [v[i * len(thr) + k] for i in range(len(wl))]))
    base = lb['systems'][0]['legend']
    rel_figure(st, out, 'sysbench-relative', wl, groups, base,
               '%s queries/s / %s queries/s, log scale' % (o['name'], lb['systems'][0]['name']),
               'sysbench, %s against %s' % (o['name'], base),
               'Queries per second of %s divided by those of %s for each sysbench workload, by client threads. Right of '
               'the 1.00 line is faster.' % (o['legend'], base), lb)


FIGURES = [cb_over_time, rel_cb, sb_over_time, rel_sb, tpcc_over_time, rel_tpch]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.split('\n\n')[1])
    warnings.simplefilter('error')
    # fontTools notes a font's old creation date when it embeds it in a
    # PDF, which says nothing about the figure.
    logging.getLogger('fontTools').setLevel(logging.ERROR)
    for k, st in STYLES.items():
        out = os.path.join(sys.argv[1], k)
        os.makedirs(out, exist_ok=True)
        setup(st)
        for f in FIGURES:
            f(st, out)
        with open(os.path.join(out, 'NOTE.txt'), 'w') as fh:
            fh.write(st['note'] + '\n')
        print('variant %s drawn in %s' % (k, out))


if __name__ == '__main__':
    main()
