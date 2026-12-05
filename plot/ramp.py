"""The shades, point shapes and dash patterns of the versions of one system
in a plot (RULES.md D6). aggregate.py reads them, and the tests check them.

The newest version keeps the system's own colour, shape and solid line.
Each older version steps away from it in lightness, in the OKLab space,
whose distances follow what the eye sees, so the steps look even. A dark
colour steps lighter and a light one darker, the turn being a relative
luminance of 0.179, where a colour has the same contrast against white as
against black. With three versions or more each step also turns the hue a
little, so the middle ones stay apart. A shade that cannot reach 3:1
against white, the WCAG minimum for graphics, gets the dark outline a
light colour already gets.

Two shades of one system stay at least MIN_DE apart, and each stays at
least OTHER_DE from every other system's colour, by the OKLab distance.
On that scale a just noticeable difference is about 0.02 (Ottosson, A
perceptual color space for image processing, 2020), so 0.08 is four of
them, which a thin line or a small bar still shows at a glance, and 0.12
keeps another system's colour from being read as a version of this one.
A ramp that cannot keep these fails loudly.
"""
import math

STEP_L = 0.10          # the lightness step between versions
L_MIN, L_MAX = 0.28, 0.82
HUE_STEP = 6.0        # degrees a step, from three versions on
MIN_DE, OTHER_DE = 0.08, 0.12
TURN_LUM = 0.179
EDGE = '#333333'
# The filled point types, then the open ones, as numbers that
# plot/figstyle.py turns into markers, and the dash patterns after the
# solid line. Dash 2 looks like the base line's dash and dash 3 like
# its dots, so neither is a version's.
POINTS = [7, 5, 9, 11, 13, 15, 6, 4, 8, 10, 12, 14]
DASHES = ['1', '4', '5', '(14,6)', '(6,3,2,3,2,3)', '(2,4)', '(20,4,4,4)']


def rgb(c):
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def hexc(t):
    return '#%02x%02x%02x' % tuple(round(min(max(x, 0.0), 1.0) * 255) for x in t)


def lin(x):
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def gam(x):
    return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055


def lum(c):
    """The relative luminance of #rrggbb (WCAG 2)."""
    r, g, b = (lin(x) for x in rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(c, bg='#ffffff'):
    a, b = sorted((lum(c), lum(bg)))
    return (b + 0.05) / (a + 0.05)


def oklab(c):
    """#rrggbb as OKLab (L, a, b), by Ottosson's matrices."""
    r, g, b = (lin(x) for x in rgb(c))
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def linear_rgb(lab):
    L, a, b = lab
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def from_lch(L, C, h):
    """The sRGB colour of an OKLCH point, its chroma lowered until it is in
    the gamut, so the lightness and hue are kept."""
    def lab(c):
        return (L, c * math.cos(math.radians(h)), c * math.sin(math.radians(h)))

    def inside(c):
        return all(-1e-7 <= v <= 1 + 1e-7 for v in linear_rgb(lab(c)))
    if not inside(C):
        lo, hi = 0.0, C
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if inside(mid) else (lo, mid)
        C = lo
    return hexc(tuple(gam(min(max(v, 0.0), 1.0)) for v in linear_rgb(lab(C))))


def lch(c):
    L, a, b = oklab(c)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def de(c1, c2):
    """The OKLab distance of two colours."""
    return math.dist(oklab(c1), oklab(c2))


def toward_white(c, w):
    """c moved a share w of the way to white in OKLab, for lighter tints."""
    p, q = oklab(c), oklab('#ffffff')
    x = linear_rgb(tuple(a + (b - a) * w for a, b in zip(p, q)))
    return hexc(tuple(gam(min(max(v, 0.0), 1.0)) for v in x))


def shades(brand, n, others=()):
    """n colours of one system's versions, oldest first, the last being
    brand itself. others are the other systems' colours in the plot.
    Raises ValueError when no ramp keeps the distances."""
    if n == 1:
        return [brand]
    L0, C0, h0 = lch(brand)
    up = lum(brand) < TURN_LUM
    room = (L_MAX - L0) if up else (L0 - L_MIN)
    step = min(STEP_L, room / (n - 1))
    why = ''
    # The smallest hue turn that keeps the shades apart, in either sense,
    # and none for two versions, which the lightness alone tells apart.
    for turn in ((HUE_STEP, 1.5 * HUE_STEP, 2.5 * HUE_STEP) if n >= 3 else (0.0,)):
        for sign in (-1, 1):
            out = [from_lch(L0 + (k if up else -k) * step, C0, h0 + sign * turn * k) for k in range(n - 1, 0, -1)] + [brand]
            why = problem(out, others)
            if not why:
                return out
    raise ValueError('no ramp of %d versions of %s keeps them apart: %s' % (n, brand, why))


def problem(out, others):
    for i, a in enumerate(out):
        for b in out[i + 1:]:
            if de(a, b) < MIN_DE:
                return '%s and %s are %.3f apart, under %.2f' % (a, b, de(a, b), MIN_DE)
        for o in others:
            if de(a, o) < OTHER_DE:
                return '%s is %.3f from another system\'s %s, under %.2f' % (a, de(a, o), o, OTHER_DE)
    return ''


def outlined(c, brand_outline=''):
    """The outline of a shade, the system's own when it has one, else the
    dark edge for a shade under 3:1 against white, else none."""
    return brand_outline or (EDGE if contrast(c) < 3 else '')


def tints(c, brand_tints=None):
    """The grouped bars' tints of a shade, lightest first, the last the
    shade itself, as the system's own tints are for its own colour."""
    return list(brand_tints) if brand_tints else [toward_white(c, w) for w in (0.75, 0.5, 0.25)] + [c]


def marks(n, brand_point, taken=()):
    """The point types and dash patterns of n versions, oldest first. The
    newest keeps the system's point and the solid line, and each older one
    takes the next point no other system in the plot has, then the next
    dash pattern."""
    if n > len(DASHES):
        raise ValueError('%d versions of one system, more than the %d dash patterns' % (n, len(DASHES)))
    pts, free = [brand_point], [p for p in POINTS if p != brand_point and p not in taken]
    free += [p for p in POINTS if p in taken and p != brand_point]
    pts += free[:n - 1]
    return list(reversed(pts)), list(reversed(DASHES[:n]))
