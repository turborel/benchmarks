# The one look of every plot of the suite. A plot script loads this,
# then for each plot sets NAME, runs @OPEN, plots, and runs @CLOSE.
#   term   png (the default) or svg
#   out    the directory the plots go to
#   hostl  a one-line label of the machine, drawn small in the lower left
#          corner (an empty label draws nothing)
#   verl   a one-line label of the versions run, drawn small in the lower
#          right corner, beside the host label
if (!exists("term")) { term = "png" }
if (!exists("out")) { out = "." }
if (!exists("hostl")) { hostl = "" }
if (!exists("verl")) { verl = "" }
FONT = "DejaVu Sans"
if (term eq "svg") {
  TERM = sprintf('set terminal svg size 1100,500 dynamic noenhanced font "%s,10" background "#ffffff"', FONT)
} else {
  TERM = sprintf('set terminal pngcairo size 1100,500 noenhanced font "%s,10" background "#ffffff"', FONT)
}
OPEN = 'eval TERM; set output out."/".NAME.".".term; set bmargin 5; set label 999 hostl at screen 0.006, 0.018 left font ",8" textcolor rgb "#666666" front; set label 998 verl at screen 0.994, 0.018 right font ",8" textcolor rgb "#666666" front'
# The host and version labels sit in a strip below the x axis label, which
# bmargin 5 keeps clear on a single plot; a multiplot's bottom margin of
# 0.14 does the same.
# A multiplot draws a label with each panel, so HOSTOFF removes the two
# after the first panel.
HOSTOFF = 'unset label 999; unset label 998'
# CLOSE resets every setting and loads this file again, so each plot starts
# from the same defaults.
CLOSE = 'set output; reset; load "style.gp"'
set title font ",12"; set xlabel font ",10"; set ylabel font ",10"; set y2label font ",10"
set tics font ",10"; set key font ",10"
set grid ytics lc rgb "#e0e0e0" lw 1
set border 3 lc rgb "#444444"; set tics nomirror out scale 0.6
set key noopaque nobox samplen 2.5 spacing 1.1
set style fill solid 1.0 noborder
set datafile separator "\t"; set datafile missing "NaN"

# Colours. Each system's colour, light tint, outline and point shape come
# from its meta.toml, through labels.gp. A system with an outline (a light
# colour such as yellow) gets it drawn under its bars and lines, so it reads
# on white. Base lines are dashed grey, never a system's colour.
EDGE = "#333333"; BASEC = "#888888"
# The base line of the relative plots.
set style line 9 lc rgb BASEC lw 1.5 dt 2

# Numbers are grouped as 120k or 1.2M. Y axes that start at 0 get round
# tics from the largest value plotted: set YMAX, then run @KTICS (or set
# Y2MAX and run @KTICS2).
KLAB(v) = (v == 0) ? "0" : (abs(v) >= 1e6) ? sprintf("%gM", v / 1e6) : (abs(v) >= 1e3) ? sprintf("%gk", v / 1e3) : sprintf("%g", v)
NSTEP(r) = (NS_m = 10**floor(log10(r / 5.0)), NS_f = r / 5.0 / NS_m, (NS_f < 1.5 ? 1 : NS_f < 3.5 ? 2 : NS_f < 7.5 ? 5 : 10) * NS_m)
KTICS = 'KM = (YMAX > 0 ? YMAX * 1.12 : 1); KS = NSTEP(KM); KN = int(ceil(KM / KS)); KT = ""; do for [KI = 0:KN] { KT = KT.sprintf("%s\"%s\" %.10g", (KI ? "," : ""), KLAB(KI * KS), KI * KS) }; eval "set ytics (".KT.")"; set yrange [0:KN * KS]'
KTICS2 = 'KM = (Y2MAX > 0 ? Y2MAX * 1.12 : 1); KS = NSTEP(KM); KN = int(ceil(KM / KS)); KT = ""; do for [KI = 0:KN] { KT = KT.sprintf("%s\"%s\" %.10g", (KI ? "," : ""), KLAB(KI * KS), KI * KS) }; eval "set y2tics (".KT.")"; set y2range [0:KN * KS]'
# The largest value of column MC of file MF, kept in YMAX: set YMAX = 0,
# then for each file and column set MF and MC and run @MAXOF.
MAXOF = 'stats MF using MC nooutput; YMAX = (STATS_max > YMAX) ? STATS_max : YMAX'
MAXOF2 = 'stats MF using MC nooutput; Y2MAX = (STATS_max > Y2MAX) ? STATS_max : Y2MAX'

# Relative plots, one rule everywhere. The other system is 1.00, drawn as a
# dashed grey line, and higher is better for Turborel. The axis is log 2
# when the values span more than 4x (RELLOG = 1), linear from 0 otherwise.
# RELMIN and RELMAX are the smallest and largest value plotted. A bar
# grows from 1.00 on a log axis and from 0 on a linear one, and is labelled
# with its value to two decimals.
RELAXIS = 'if (RELLOG) { set logscale y 2; RLO = 2**floor(log(RELMIN < 1 ? RELMIN : 1) / log(2) - 0.35); RHI = 2**ceil(log(RELMAX > 1 ? RELMAX : 1) / log(2) + 0.35); set yrange [RLO:RHI]; set ytics 2 format "%g" } else { unset logscale y; set yrange [0:(RELMAX > 1 ? RELMAX : 1) * 1.15]; set ytics auto format "%.1f" }'
BARLO = 'BAR0 = RELLOG ? 1.0 : 0.0'
BLO(v) = v < BAR0 ? v : BAR0
BHI(v) = v < BAR0 ? BAR0 : v
# Where a bar's label goes, above its end, or below it for a bar that grows
# down from 1.00 on a log axis.
# With LROT set the labels stand upright, reading up from a bar that grows
# up and down from one that grows down; LANG gives their angle.
LABY(v) = RELLOG ? (v >= 1 ? v * 1.07 : v / 1.07) : v + (RELMAX > 1 ? RELMAX : 1) * 0.03
LANG(v) = LROT ? (v >= BAR0 ? 90 : -90) : 0

# The systems with results, from labels.gp. NS of them, in the order of
# the run, j their place. STL(j), STC(j), SLS(j) and SDS(j) give system j's
# legend name, colour, line style and dashed line style. OLC(j) and OLW(j)
# give the colour and width of a line drawn under its own, its outline, or
# the line itself again for a system without one. BRD(j) is the border
# colour of its bars.
STL(j) = SL[j]
STC(j) = SC[j]
SLS(j) = 100 + j
SDS(j) = 120 + j
HASOL(j) = strlen(SOL[j]) > 0
OLC(j) = HASOL(j) ? SOL[j] : SC[j]
OLW(j) = HASOL(j) ? 3.5 : 2
BRD(j) = HASOL(j) ? SOL[j] : SC[j]
