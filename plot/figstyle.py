"""The one look of every figure of the suite (RULES.md D6). figures.py
draws with these helpers and nothing else sets a font, a colour or a
margin.

The figures are sized as in a paper, 7 inches wide like a figure across
two columns, with an 8 point sans serif font that ships with matplotlib,
so every machine draws them alike. Each figure has a title in plain words
that says what it answers and which way is better, a legend above the
plot area and never over a line, light gridlines, and a small footer with
the machine and the versions run.

Each system keeps its colour from its meta.toml in every figure. A light
colour that reads poorly on white gets the dark outline its meta.toml
gives around each line, bar and point, and its lines are drawn wider so
the colour shows inside the outline. The measures of the
server (CPU, disk, page cache) take three colours of the Okabe and Ito
set, which readers with any common colour blindness tell apart, when a
figure shows one system. With several systems each line takes its
system's colour and the measure is told by its panel.
"""
import json, logging, math, os, warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import patheffects, ticker  # noqa: E402

WIDTH = 7.0
EDGE = '#333333'
GRID = '#e3e3e3'
INK = '#222222'
MUTED = '#666666'
BASELINE = '#555555'
# The min to max whiskers, a grey that reads on a dark bar, a light one and white.
WHISKER = '#7a7a7a'
MEASURE = {'cpu': '#0072B2', 'disk': '#D55E00', 'cache': '#009E73'}
# The point types plot/ramp.py hands out, filled then open, as markers.
MARKERS = {7: ('o', True), 5: ('s', True), 9: ('^', True), 11: ('v', True), 13: ('D', True), 15: ('p', True),
           6: ('o', False), 4: ('s', False), 8: ('^', False), 10: ('v', False), 12: ('D', False), 14: ('p', False)}
# The dash patterns of plot/ramp.py, in units of the line width.
DASHES = {'1': '-', '4': (0, (6, 2, 1.5, 2)), '5': (0, (6, 2, 1.5, 2, 1.5, 2))}

plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 8, 'axes.titlesize': 8, 'axes.labelsize': 8,
    'xtick.labelsize': 7, 'ytick.labelsize': 7, 'legend.fontsize': 7, 'figure.titlesize': 9.5,
    'axes.edgecolor': '#444444', 'axes.linewidth': 0.6, 'axes.labelcolor': INK, 'text.color': INK,
    'xtick.color': '#444444', 'ytick.color': '#444444', 'xtick.major.width': 0.6, 'ytick.major.width': 0.6,
    'xtick.major.size': 3, 'ytick.major.size': 3, 'xtick.minor.size': 1.5, 'ytick.minor.size': 1.5,
    'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'axes.grid.axis': 'y', 'axes.axisbelow': True,
    'grid.color': GRID, 'grid.linewidth': 0.5, 'legend.frameon': False, 'legend.handlelength': 2.0,
    'lines.linewidth': 1.4, 'lines.markersize': 4, 'svg.fonttype': 'path', 'svg.hashsalt': 'turborel-bench',
    'savefig.facecolor': 'white', 'figure.facecolor': 'white', 'axes.titlelocation': 'left',
    'axes.titlepad': 4, 'path.simplify': False,
})


class Labels:
    """AGG/labels.json, from aggregate.py."""

    def __init__(self, agg):
        with open(os.path.join(agg, 'labels.json')) as f:
            self.d = json.load(f)
        self.systems = self.d['systems']
        self.by_key = {s['key']: s for s in self.systems}
        self.rel = [self.by_key[k] for k in self.d['rel']]
        self.base = self.d['base']

    def __getattr__(self, k):
        try:
            return self.d[k]
        except KeyError:
            raise AttributeError(k)


def table(path):
    """A table of aggregate.py, its rows as lists of strings."""
    with open(path) as f:
        return [l.rstrip('\n').split('\t') for l in f if l.strip() and not l.startswith('#')]


def fnum(x):
    try:
        return float(x)
    except ValueError:
        return float('nan')


# --- the figure ------------------------------------------------------------

TITLE_X = 0.155      # inches from the left edge to the title and the legend


def figure(height, rows=1, cols=1, sharex=False, sharey=False, top=0.62, bottom=0.55, left=0.62, right=0.15,
           hspace=0.32, wspace=0.28, width=WIDTH):
    """A figure of the given height in inches with its panels, its margins
    in inches. top keeps room for the title and the legend above the plot
    area, bottom for the axis label and the footer."""
    fig, axs = plt.subplots(rows, cols, figsize=(width, height), sharex=sharex, sharey=sharey, squeeze=False)
    fig.bench_margins = dict(height=height, top=top, bottom=bottom, left=left, right=right, width=width,
                             hspace=hspace, wspace=wspace, legend=0.3)
    _adjust(fig)
    return fig, axs


def _adjust(fig):
    m = fig.bench_margins
    h, w = m['height'], m['width']
    fig.set_size_inches(w, h)
    fig.subplots_adjust(left=m['left'] / w, right=1 - m['right'] / w, top=1 - m['top'] / h, bottom=m['bottom'] / h,
                        hspace=m['hspace'], wspace=m['wspace'])


def title(fig, text, height=None):
    """The figure's title, at its top left, in plain words. A title wider
    than the figure is wrapped, and the figure grows by the lines it adds,
    so the plot area keeps its size and nothing is cut."""
    m = fig.bench_margins
    t = fig.text(TITLE_X / m['width'], 1 - 0.1 / m['height'], text, ha='left', va='top', fontsize=9.5, weight='bold')
    r = fig.canvas.get_renderer()
    room = (m['width'] - 2 * TITLE_X) * fig.dpi
    if t.get_window_extent(r).width <= room:
        return
    lines, cur = [], ''
    for word in text.split():
        t.set_text((cur + ' ' + word).strip())
        if cur and t.get_window_extent(r).width > room:
            lines.append(cur)
            cur = word
        else:
            cur = (cur + ' ' + word).strip()
    lines.append(cur)
    t.set_text('\n'.join(lines))
    extra = 0.17 * (len(lines) - 1)
    m['height'] += extra
    m['top'] += extra
    m['legend'] += extra
    _adjust(fig)
    t.set_y(1 - 0.1 / m['height'])


def footer(fig, lb):
    """The machine at the lower left and the versions at the lower right,
    small and grey, under everything else."""
    if lb.host:
        fig.text(0.008, 0.008, lb.host, ha='left', va='bottom', fontsize=5.5, color=MUTED)
    if lb.versions:
        fig.text(0.992, 0.008, lb.versions, ha='right', va='bottom', fontsize=5.5, color=MUTED)


def legend(fig, handles, labels, height=None, ncol=None):
    """The legend, in one row above the plot area, right under the title."""
    m = fig.bench_margins
    fig.legend(handles, labels, loc='upper left', bbox_to_anchor=(TITLE_X / m['width'], 1 - m['legend'] / m['height']),
               ncol=ncol or len(handles),
               columnspacing=1.4, handletextpad=0.5, borderaxespad=0)


# --- marks -----------------------------------------------------------------

def outline(s, width):
    """The path effects of a line of system s, its outline drawn under it."""
    if not s.get('outline'):
        return None
    return [patheffects.Stroke(linewidth=width + 1.0, foreground=s['outline']), patheffects.Normal()]


def line_kw(s, width=1.4, marker=False):
    """The style of a line of system s, with its point when marker is set."""
    # A light colour's line is drawn wider, so its colour shows inside
    # its outline.
    width = max(width, 1.7) if s.get('outline') else width
    kw = dict(color=s['colour'], lw=width, linestyle=DASHES.get(s['dash'], s['dash']), path_effects=outline(s, width))
    if isinstance(kw['linestyle'], str) and kw['linestyle'].startswith('('):
        kw['linestyle'] = (0, tuple(float(x) / 2 for x in kw['linestyle'].strip('()').split(',')))
    if marker:
        m, filled = MARKERS.get(s['point'], ('o', True))
        kw.update(marker=m, markersize=3 + 3 * s['point_size'], markerfacecolor=s['colour'] if filled else 'white',
                  markeredgecolor=s.get('outline') or s['colour'], markeredgewidth=0.7)
    return kw


def bar_kw(s, colour=None):
    """The style of a bar of system s, edged in its outline when it has one."""
    c = colour or s['colour']
    return dict(facecolor=c, edgecolor=s.get('outline') or c, linewidth=0.6 if s.get('outline') else 0)


def handle(s, kind='line', colour=None):
    """A legend handle for system s."""
    if kind == 'bar':
        return matplotlib.patches.Patch(**bar_kw(s, colour))
    return matplotlib.lines.Line2D([], [], **line_kw(s, marker=kind == 'point'))


def step(ax, x, y, s=None, where='pre', colour=None, width=1.3, **kw):
    """A step line, each value holding over its interval."""
    if s is not None:
        st = line_kw(s, width)
        st.update(kw)
        if colour:
            st['color'] = colour
            st['path_effects'] = None
        return ax.step(x, y, where=where, **st)
    return ax.step(x, y, where=where, color=colour, lw=width, **kw)


def band(ax, x, lo, hi, colour, where='pre', alpha=0.22):
    """The min to max band of the runs, as steps."""
    ax.fill_between(x, lo, hi, step=where, color=colour, alpha=alpha, linewidth=0)


# --- axes ------------------------------------------------------------------

def human(v, _=None):
    """120k, 1.2M, 0.5 for tick labels."""
    a = abs(v)
    if a >= 1e6:
        return ('%.1fM' % (v / 1e6)).replace('.0M', 'M')
    if a >= 1e3:
        return ('%.1fk' % (v / 1e3)).replace('.0k', 'k')
    if a == 0:
        return '0'
    return '%g' % v


def seconds_label(v, _=None):
    """A time in seconds as 5 ms, 0.1 s or 10 s."""
    if v <= 0:
        return '0'
    if v < 0.1:
        return '%g ms' % round(v * 1000, 6)
    return '%g s' % round(v, 6)


def counts_axis(ax, which='y', top=None):
    """A linear axis of counts from 0, with round human ticks."""
    a = ax.yaxis if which == 'y' else ax.xaxis
    a.set_major_locator(ticker.MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10], min_n_ticks=3))
    a.set_major_formatter(ticker.FuncFormatter(human))
    (ax.set_ylim if which == 'y' else ax.set_xlim)(0, top)


def log_span(lo, hi, pad=1.25):
    """The limits of a log axis over the data's own span, padded a little."""
    return lo / pad, hi * pad


def seconds_axis(ax, lo, hi, which='y'):
    """A log axis of seconds over the data's own decades."""
    a, lim = (ax.yaxis, ax.set_ylim) if which == 'y' else (ax.xaxis, ax.set_xlim)
    (ax.set_yscale if which == 'y' else ax.set_xscale)('log')
    l, h = log_span(lo, hi)
    lim(l, h)
    decades = math.log10(h) - math.log10(l)
    subs = (1.0,) if decades >= 2.5 else (1.0, 2.0, 5.0) if decades >= 1 else (1.0, 1.5, 2.0, 3.0, 5.0, 7.0)
    a.set_major_locator(ticker.LogLocator(base=10, subs=subs))
    a.set_major_formatter(ticker.FuncFormatter(seconds_label))
    a.set_minor_locator(ticker.LogLocator(base=10, subs=[x for x in range(1, 10) if float(x) not in subs]))
    a.set_minor_formatter(ticker.NullFormatter())


def ratio_label(v, _=None):
    return ('%.2f' % v).rstrip('0').rstrip('.') + '×'


def ratio_axis(ax, vals, which='x'):
    """A log 2 axis of ratios around the base's 1.00, so that twice as fast
    and twice as slow are as long, from the data's own span and always with
    room on both sides of 1."""
    lo, hi = min(min(vals), 1 / 1.3), max(max(vals), 1.3)
    # Room beyond the longest bars for their labels.
    lo, hi = lo / 1.45, hi * 1.3
    a, lim = (ax.xaxis, ax.set_xlim) if which == 'x' else (ax.yaxis, ax.set_ylim)
    (ax.set_xscale if which == 'x' else ax.set_yscale)('log', base=2)
    lim(lo, hi)
    span = math.log2(hi) - math.log2(lo)
    if span > 3:
        ticks = [2.0 ** k for k in range(math.floor(math.log2(lo)), math.ceil(math.log2(hi)) + 1)]
    else:
        ticks = [0.25, 0.33, 0.5, 0.67, 0.8, 1, 1.25, 1.5, 2, 3, 4, 6, 8]
    a.set_major_locator(ticker.FixedLocator([t for t in ticks if lo <= t <= hi]))
    a.set_major_formatter(ticker.FuncFormatter(ratio_label))
    a.set_minor_locator(ticker.NullLocator())
    (ax.axvline if which == 'x' else ax.axhline)(1.0, color=BASELINE, lw=1.0, linestyle=(0, (4, 2)), zorder=3)
    return lo, hi


def direction(ax, lo, hi, better, worse):
    """Which side of the 1.00 line is better, written at its two sides
    above the plot area, each where it has room."""
    at = (0 - math.log2(lo)) / (math.log2(hi) - math.log2(lo))
    kw = dict(transform=ax.transAxes, va='bottom', fontsize=7, color=MUTED, style='italic')
    if 1 - at > 0.2:
        ax.text(at + 0.01, 1.01, better + ' →', ha='left', **kw)
    if at > 0.2:
        ax.text(at - 0.01, 1.01, '← ' + worse, ha='right', **kw)


def no_xgrid(ax):
    ax.grid(axis='x', visible=False)


def no_ygrid(ax):
    ax.grid(axis='y', visible=False)


# --- checks and output ------------------------------------------------------

class _Warnings(logging.Handler):
    """matplotlib's warnings through logging, kept to fail the figures."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.seen = []

    def emit(self, record):
        self.seen.append(record.getMessage())


WARNED = _Warnings()
logging.getLogger('matplotlib').addHandler(WARNED)


def strict():
    """Every warning an error from here on, so a figure drawn with one fails."""
    warnings.simplefilter('error')


def drawn(ax):
    """Whether a panel shows any finite data."""
    for ln in ax.lines:
        xs, ys = ln.get_xdata(), ln.get_ydata()
        if any(isinstance(y, (int, float)) and math.isfinite(y) for y in ys) and len(xs):
            return True
    for p in ax.patches:
        if getattr(p, 'get_height', None) and math.isfinite(p.get_height()) and math.isfinite(p.get_width()):
            return True
    return any(len(c.get_paths()) for c in ax.collections)


def save(fig, out, name, caption, made):
    """The figure as OUT/NAME.png and NAME.svg, its caption beside them as
    NAME.caption.txt. A panel with nothing drawn or a matplotlib warning
    fails it."""
    for ax in fig.axes:
        if ax.get_visible() and not drawn(ax):
            raise SystemExit('figures.py: %s has a panel with nothing drawn' % name)
    if WARNED.seen:
        raise SystemExit('figures.py: matplotlib warned drawing %s: %s' % (name, '; '.join(WARNED.seen)))
    fig.savefig(os.path.join(out, name + '.png'), dpi=200, metadata={'Software': None})
    fig.savefig(os.path.join(out, name + '.svg'), metadata={'Date': None, 'Creator': None})
    plt.close(fig)
    with open(os.path.join(out, name + '.caption.txt'), 'w') as f:
        f.write(caption.strip() + '\n')
    made.append(name)
