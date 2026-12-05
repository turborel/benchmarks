"""The one look of every figure of the suite (RULES.md D6). figures.py
draws with these helpers and nothing else sets a font, a colour or a
margin.

The look is that of a technical report. Each panel is a full box with
ticks pointing in on all four sides, minor ticks and a fine dotted grid,
in Liberation Sans at 9 points on a figure 6.5 inches wide. Axis titles
give their units in brackets. The image has no title, as its caption
carries the question it answers, and each panel says above its top left
corner which way is better. A legend sits in a frame inside the panel's
top right corner, in room kept free of data for it, or above the panels
when there are many. A small grey footer names the machine and the
versions run.

Each system keeps its colour from its meta.toml in every figure, and the
figures still read in grey. The base system's line is dashed and the
others solid, older versions of a system take the dash patterns of
plot/ramp.py, and groups of bars take hatching as well as their tint. A
light colour that reads poorly on white is drawn as a dark core line in
a wide band of its colour, its bars and points edged in dark. The
measures of the server (CPU, disk, page cache) take three colours of the
Okabe and Ito set, which readers with any common colour blindness tell
apart, when a figure shows one system.

The font must be installed (the fonts-liberation package on Ubuntu).
Without it the figures fail at once rather than fall back to another.
"""
import json, logging, math, os, warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager, patheffects, ticker  # noqa: E402

FONT = 'Liberation Sans'
WIDTH = 6.5
SIZE = 9
EDGE = '#333333'
INK = '#222222'
MUTED = '#555555'
FAINT = '#888888'
BASELINE = '#444444'
# The min to max whiskers, a grey that reads on a dark bar, a light one and white.
WHISKER = '#7a7a7a'
MEASURE = {'cpu': '#0072B2', 'disk': '#D55E00', 'cache': '#009E73'}
# The point types plot/ramp.py hands out, filled then open, as markers.
MARKERS = {7: ('o', True), 5: ('s', True), 9: ('^', True), 11: ('v', True), 13: ('D', True), 15: ('p', True),
           6: ('o', False), 4: ('s', False), 8: ('^', False), 10: ('v', False), 12: ('D', False), 14: ('p', False)}
# The dash patterns of plot/ramp.py, and the base system's dash, unlike
# all of them.
DASHES = {'1': '-', '4': (0, (6, 2, 1.5, 2)), '5': (0, (6, 2, 1.5, 2, 1.5, 2))}
BASE_DASH = (0, (5, 2.2))
# The hatching of groups of bars, so that they read apart in grey.
HATCHES = [None, '////', 'xxxx', '....', '\\\\\\\\', '++++', '----', 'oo']
# How far a linear axis reaches past its data, the rest of the panel kept
# for a legend inside it.
ROOM = 1.4

plt.rcParams.update({
    'font.family': 'sans-serif', 'font.sans-serif': [FONT], 'font.size': SIZE, 'axes.labelsize': SIZE,
    'xtick.labelsize': SIZE - 1, 'ytick.labelsize': SIZE - 1, 'legend.fontsize': SIZE - 1,
    'mathtext.default': 'regular', 'axes.edgecolor': EDGE, 'axes.linewidth': 0.8, 'axes.labelcolor': INK,
    'text.color': INK, 'xtick.color': EDGE, 'ytick.color': EDGE, 'xtick.direction': 'in', 'ytick.direction': 'in',
    'xtick.top': True, 'ytick.right': True, 'xtick.major.size': 3.5, 'ytick.major.size': 3.5, 'xtick.major.pad': 4.5,
    'ytick.major.pad': 4.5,
    'xtick.minor.size': 1.8, 'ytick.minor.size': 1.8, 'xtick.major.width': 0.8, 'ytick.major.width': 0.8,
    'xtick.minor.width': 0.55, 'ytick.minor.width': 0.55, 'xtick.minor.visible': True, 'ytick.minor.visible': True,
    'axes.grid': True, 'axes.grid.axis': 'both', 'axes.grid.which': 'major', 'axes.axisbelow': True,
    'grid.color': FAINT, 'grid.linestyle': ':', 'grid.linewidth': 0.5, 'legend.frameon': True,
    'legend.fancybox': False, 'legend.edgecolor': EDGE, 'legend.framealpha': 1.0, 'legend.borderaxespad': 0.4,
    'legend.handlelength': 2.4, 'patch.linewidth': 0.6, 'lines.linewidth': 1.1, 'lines.markersize': 4,
    'hatch.linewidth': 0.6, 'svg.fonttype': 'path', 'pdf.fonttype': 42, 'svg.hashsalt': 'turborel-bench',
    'savefig.facecolor': 'white', 'figure.facecolor': 'white', 'axes.titlesize': SIZE - 1,
    'axes.titlelocation': 'left', 'axes.titlepad': 3, 'path.simplify': False,
})


def font():
    """Fail at once, naming the package, when the font is missing."""
    try:
        font_manager.findfont(FONT, fallback_to_default=False)
    except ValueError:
        raise SystemExit('figures.py: the font %s is missing (the fonts-liberation package)' % FONT)


class Labels:
    """AGG/labels.json, from aggregate.py."""

    def __init__(self, agg):
        with open(os.path.join(agg, 'labels.json')) as f:
            self.d = json.load(f)
        self.systems = self.d['systems']
        self.by_key = {s['key']: s for s in self.systems}
        self.rel = [self.by_key[k] for k in self.d['rel']]
        self.base = self.d['base']
        # The base's line is dashed in every figure of the case, when
        # there is another system to tell it from.
        for s in self.systems:
            s['base'] = s['key'] == self.base.get('key') and len(self.systems) > 1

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

def figure(height, rows=1, cols=1, sharex=False, sharey=False, top=0.3, bottom=0.75, left=0.8, right=0.15,
           hspace=0.35, wspace=0.3, width=WIDTH):
    """A figure of the given height in inches with its panels, its margins
    in inches. top keeps room for the line above the first panels, bottom
    for the axis label and the footer."""
    fig, axs = plt.subplots(rows, cols, figsize=(width, height), sharex=sharex, sharey=sharey, squeeze=False)
    fig.subplots_adjust(left=left / width, right=1 - right / width, top=1 - top / height, bottom=bottom / height,
                        hspace=hspace, wspace=wspace)
    return fig, axs


def arrow(better):
    return '↑' if better == 'higher' else '↓'


def cue(ax, better=None, label=None):
    """Above the panel's top left corner its name, when it has one, and at
    its top right which way is better, or that alone at the left."""
    words = '%s %s is better' % (arrow(better), better) if better else ''
    if label:
        ax.set_title(label, loc='left', fontsize=SIZE - 1, color=INK)
        if words:
            ax.set_title(words, loc='right', fontsize=SIZE - 1.5, color=MUTED)
    elif words:
        ax.set_title(words, loc='left', fontsize=SIZE - 1.5, color=MUTED)


def short_cue(ax, label, better):
    """A narrow panel's name, and an arrow alone at its top right, which a
    line above the panels explains."""
    ax.set_title(label, loc='left', fontsize=SIZE - 1, color=INK)
    ax.set_title(arrow(better), loc='right', fontsize=SIZE - 1, color=MUTED)


def footer(fig, lb, extra=''):
    """The machine and, under it, the versions, small and grey at the lower
    left, on two lines so a long list never runs into the machine."""
    h, w = fig.get_figheight(), fig.get_figwidth()
    line = 6 * 1.3 / 72.0
    kw = dict(ha='left', va='bottom', fontsize=6, color=FAINT)
    if lb.host:
        fig.text(0.08 / w, (0.05 + line) / h, lb.host, **kw)
    if lb.versions or extra:
        fig.text(0.08 / w, 0.05 / h, lb.versions + extra, **kw)


def legend(ax, handles, labels, loc='upper right', ncol=1):
    """The legend in a frame inside the panel, in the room its axis keeps
    free of data."""
    return ax.legend(handles, labels, loc=loc, ncol=ncol, columnspacing=1.2, handletextpad=0.5, handler_map=HANDLERS)


def legend_above(fig, handles, labels, ncol=None):
    """The legend in a frame above the panels, at the right, for figures
    of many panels."""
    w, h = fig.get_figwidth(), fig.get_figheight()
    return fig.legend(handles, labels, loc='upper right', bbox_to_anchor=(1 - 0.15 / w, 1 - 0.06 / h),
                      ncol=ncol or len(handles), columnspacing=1.2, handletextpad=0.5, borderaxespad=0,
                      handler_map=HANDLERS)


# --- marks -----------------------------------------------------------------

def light(s):
    return bool(s.get('outline'))


def dash(s):
    if s.get('base'):
        return BASE_DASH
    d = DASHES.get(s.get('dash', '1'), s.get('dash', '1'))
    if isinstance(d, str) and d.startswith('('):
        d = (0, tuple(float(x) / 2 for x in d.strip('()').split(',')))
    return d


def line_kw(s, width=1.1, marker=False):
    """The style of a line of system s, with its point when marker is set.
    A light colour is a dark core line in a band of its colour."""
    kw = dict(color=s['colour'], lw=width, linestyle=dash(s))
    if light(s):
        kw.update(color=s['outline'],
                  path_effects=[patheffects.Stroke(linewidth=width + 2.6, foreground=s['colour']), patheffects.Normal()])
    if marker:
        m, filled = MARKERS.get(s['point'], ('o', True))
        kw.update(marker=m, markersize=3 + 3 * s['point_size'], markerfacecolor=s['colour'] if filled else 'white',
                  markeredgecolor=s.get('outline') or s['colour'], markeredgewidth=0.7)
    return kw


def bar_kw(s, colour=None):
    """The style of a bar of system s, edged in dark."""
    return dict(facecolor=colour or s['colour'], edgecolor=EDGE, linewidth=0.5)


def luminance(c):
    r, g, b = matplotlib.colors.to_rgb(c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def hatch_kw(colour):
    """Hatching drawn over a bar, white on a dark fill, dark on a light one."""
    return dict(fill=False, edgecolor='white' if luminance(colour) < 0.45 else EDGE, linewidth=0)


def hatch(ax, bars, pattern, colour):
    """Hatching over bars, so that groups read apart in grey."""
    if not pattern:
        return
    for b in bars:
        ax.add_patch(matplotlib.patches.Rectangle(b.get_xy(), b.get_width(), b.get_height(), hatch=pattern,
                                                  zorder=b.get_zorder() + 0.1, **hatch_kw(colour)))


class _Hatched:
    """A legend handle of a bar with hatching over its fill."""

    def __init__(self, colour, pattern):
        self.colour, self.pattern = colour, pattern


class _HatchedHandler:
    def legend_artist(self, legend, orig, fontsize, box):
        x, y, w, h = box.xdescent, box.ydescent, box.width, box.height
        base = matplotlib.patches.Rectangle((x, y), w, h, facecolor=orig.colour, edgecolor=EDGE, linewidth=0.5,
                                            transform=box.get_transform())
        over = matplotlib.patches.Rectangle((x, y), w, h, hatch=orig.pattern, transform=box.get_transform(),
                                            **hatch_kw(orig.colour))
        box.add_artist(base)
        box.add_artist(over)
        return base


HANDLERS = {_Hatched: _HatchedHandler()}


def handle(s, kind='line', colour=None, pattern=None):
    """A legend handle for system s."""
    if kind == 'bar':
        c = colour or s['colour']
        if pattern:
            return _Hatched(c, pattern)
        return matplotlib.patches.Patch(facecolor=c, edgecolor=EDGE, linewidth=0.5)
    return matplotlib.lines.Line2D([], [], **line_kw(s, marker=kind == 'point'))


def step(ax, x, y, s=None, where='pre', colour=None, width=1.1, **kw):
    """A step line, each value holding over its interval."""
    st = line_kw(s, width) if s is not None else dict(lw=width)
    st.update(kw)
    if colour:
        st['color'] = colour
        st.pop('path_effects', None)
    return ax.step(x, y, where=where, **st)


def band(ax, x, lo, hi, colour, where='pre', alpha=0.16):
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
    """A time in seconds as 0.005, 0.1 or 10, under an axis title that
    gives the unit."""
    if v <= 0:
        return '0'
    if v >= 1:
        return '%d' % round(v) if abs(v - round(v)) < 1e-9 else '%g' % v
    return ('%.*f' % (int(-math.floor(math.log10(v))) + 1, v)).rstrip('0').rstrip('.')


def counts_axis(ax, which='y', top=None):
    """A linear axis of counts from 0, with round human ticks."""
    a = ax.yaxis if which == 'y' else ax.xaxis
    a.set_major_locator(ticker.MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10], min_n_ticks=3))
    a.set_major_formatter(ticker.FuncFormatter(human))
    a.set_minor_locator(ticker.AutoMinorLocator())
    (ax.set_ylim if which == 'y' else ax.set_xlim)(0, top)


def log_span(lo, hi, pad=1.25, room=1.0):
    """The limits of a log axis over the data's own span, padded a little,
    with the top raised so the data fills only 1/room of it."""
    lo, hi = lo / pad, hi * pad
    return lo, lo * (hi / lo) ** room


def seconds_axis(ax, lo, hi, which='y', room=1.0):
    """A log axis of seconds over the data's own decades."""
    a, lim = (ax.yaxis, ax.set_ylim) if which == 'y' else (ax.xaxis, ax.set_xlim)
    (ax.set_yscale if which == 'y' else ax.set_xscale)('log')
    l, h = log_span(lo, hi, room=room)
    lim(l, h)
    decades = math.log10(h) - math.log10(l)
    subs = (1.0,) if decades >= 2.5 else (1.0, 2.0, 5.0) if decades >= 1 else (1.0, 1.5, 2.0, 3.0, 5.0, 7.0)
    a.set_major_locator(ticker.LogLocator(base=10, subs=subs))
    a.set_major_formatter(ticker.FuncFormatter(seconds_label))
    a.set_minor_locator(ticker.LogLocator(base=10, subs=[x for x in range(1, 10) if float(x) not in subs]))
    a.set_minor_formatter(ticker.NullFormatter())


def categories(ax, which='x'):
    """An axis of named categories, with no minor ticks, no grid and no
    tick marks."""
    a = ax.xaxis if which == 'x' else ax.yaxis
    a.set_minor_locator(ticker.NullLocator())
    ax.grid(axis=which, visible=False)
    ax.tick_params(axis=which, which='major', length=0)


def ratio_label(v, _=None):
    return ('%.2f' % v).rstrip('0').rstrip('.') + '×'


def ratio_axis(ax, vals, which='x'):
    """A log 2 axis of ratios around the base's 1.00, so that twice as fast
    and twice as slow are as long, from the data's own span and always with
    room on both sides of 1."""
    lo, hi = min(min(vals), 1 / 1.3), max(max(vals), 1.3)
    # Room beyond the longest bars for their labels.
    lo, hi = lo / 1.45, hi * 1.35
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
    (ax.axvline if which == 'x' else ax.axhline)(1.0, color=BASELINE, lw=0.9, linestyle=BASE_DASH, zorder=3)
    return lo, hi


def direction(ax, lo, hi, better, worse):
    """Which side of the 1.00 line is better, written at its two sides
    above the plot area, each where it has room."""
    at = (0 - math.log2(lo)) / (math.log2(hi) - math.log2(lo))
    kw = dict(transform=ax.transAxes, va='bottom', fontsize=SIZE - 1.5, color=MUTED, style='italic')
    if 1 - at > 0.2:
        ax.text(at + 0.01, 1.01, better + ' →', ha='left', **kw)
    if at > 0.2:
        ax.text(at - 0.01, 1.01, '← ' + worse, ha='right', **kw)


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
    """Every warning an error from here on, so a figure drawn with one
    fails, and the font there or nothing is drawn."""
    warnings.simplefilter('error')
    font()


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


def _words(fig):
    """Every piece of text and every legend of a figure, with its box, as
    drawn, since axis labels take their place in the drawing."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    out = [(t.get_text(), t.get_window_extent(r)) for t in fig.texts if t.get_text().strip()]
    for ax in fig.axes:
        if not ax.get_visible():
            continue
        ts = [ax.title, ax._left_title, ax._right_title, ax.xaxis.label, ax.yaxis.label] + ax.texts
        out += [(t.get_text(), t.get_window_extent(r)) for t in ts if t.get_visible() and t.get_text().strip()]
        # Only the tick labels within the view are drawn.
        x0, x1 = sorted(ax.get_xlim())
        y0, y1 = sorted(ax.get_ylim())
        out += [(t.get_text(), t.get_window_extent(r)) for t in ax.get_xticklabels()
                if t.get_visible() and t.get_text().strip() and x0 <= t.get_position()[0] <= x1]
        out += [(t.get_text(), t.get_window_extent(r)) for t in ax.get_yticklabels()
                if t.get_visible() and t.get_text().strip() and y0 <= t.get_position()[1] <= y1]
        if ax.get_legend():
            out.append(('the legend', ax.get_legend().get_window_extent(r)))
    out += [('the legend', lg.get_window_extent(r)) for lg in fig.legends]
    return out


def overlaps(fig):
    """The pairs of words of a figure whose boxes overlap, or that run out
    of the figure."""
    ws = _words(fig)
    W, H = fig.bbox.width, fig.bbox.height
    bad = ['%r outside the figure' % t for t, b in ws if b.x0 < -1 or b.y0 < -1 or b.x1 > W + 1 or b.y1 > H + 1]
    for i in range(len(ws)):
        for j in range(i + 1, len(ws)):
            a, b = ws[i][1], ws[j][1]
            if a.x0 < b.x1 - 1 and b.x0 < a.x1 - 1 and a.y0 < b.y1 - 1 and b.y0 < a.y1 - 1:
                bad.append('%r over %r' % (ws[i][0], ws[j][0]))
    return bad


def save(fig, out, name, caption, made):
    """The figure as OUT/NAME.png at 300 dpi and NAME.svg, its caption
    beside them as NAME.caption.txt. A panel with nothing drawn, words
    over words or a matplotlib warning fails it."""
    for ax in fig.axes:
        if ax.get_visible() and not drawn(ax):
            raise SystemExit('figures.py: %s has a panel with nothing drawn' % name)
    bad = overlaps(fig)
    if bad:
        raise SystemExit('figures.py: %s has words over words, %s' % (name, '; '.join(bad)))
    if WARNED.seen:
        raise SystemExit('figures.py: matplotlib warned drawing %s: %s' % (name, '; '.join(WARNED.seen)))
    fig.savefig(os.path.join(out, name + '.png'), dpi=300, metadata={'Software': None})
    fig.savefig(os.path.join(out, name + '.svg'), metadata={'Date': None, 'Creator': None})
    plt.close(fig)
    with open(os.path.join(out, name + '.caption.txt'), 'w') as f:
        f.write(caption.strip() + '\n')
    made.append(name)
