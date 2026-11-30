# Analytic plots (TPC-H by either driver, ClickBench), from aggregate.py olap. Run
# from this directory.
#   gnuplot -e "agg='AGG'; out='PLOTS'; term='png'; bench='TPC-H SF10'" olap.gp
load "style.gp"
load agg."/labels.gp"
# Macros in a block are expanded as it is read, so the ones a block uses
# are set before it.
SETQ = 'Q = agg."/queries.tsv"; R = agg."/rel.tsv"; LROT = NQ * (BOTH ? NR : 1) > 12 ? 90 : 0; LALIGN = LROT ? "left" : "center"'
@SETQ

# 1. Relative time per query, the base's time over each other system's,
# and the geometric mean as a last bar set apart. With one system beside
# the base, its bars have its colour and the geometric mean is dark grey;
# with more, each system's bars and geometric mean have its colour. A
# system alone, or one without the base, has none.
if (BOTH) { load "olap-rel.gp" } else { print "olap.gp: no system beside the base has results, so no relative plot" }

# 2. Absolute seconds per query, the systems side by side, log axis. The
# table has median, min and max of system j in columns 3j to 3j + 2.
NAME = "seconds"; @OPEN
C0(j) = 3 * j
YL = 1e9; YH = 0; SPR = 0
do for [j = 1:NS] {
  stats Q using (column(C0(j) + 1)) nooutput; YL = STATS_min < YL ? STATS_min : YL
  stats Q using (column(C0(j) + 2)) nooutput; YH = STATS_max > YH ? STATS_max : YH
  stats Q using (column(C0(j) + 2) - column(C0(j) + 1)) nooutput; SPR = STATS_max > SPR ? STATS_max : SPR
}
# The title names the error bars only when some run differs from another,
# as with one run a case has none to draw.
set title bench.": seconds per query, median of runs".(SPR > 0 ? ", min to max as error bars" : ", one run, so no spread")
YLO = 10**floor(log10(YL)); YHI = 10**ceil(log10(YH) + 0.15)
set logscale y 10; set yrange [YLO:YHI]; set ytics format "%g"; set mytics 10
set ylabel "seconds, log scale"
set xrange [-0.7:NQ - 0.3]
set xtics scale 0 font ",9"
if (NQ > 12) { set xtics rotate by 90 right }
set tmargin 4.5; set title offset 0, 1.5; set key at graph 0.5, 1.02 center bottom horizontal
BW = 0.76 / NS
XB(j) = $1 + (j - (NS + 1) / 2.0) * BW
plot for [j = 1:NS] Q using (XB(j)):(column(C0(j))):(XB(j) - BW / 2):(XB(j) + BW / 2):(YLO):(column(C0(j))) with boxxyerror \
       fc rgb STC(j) fs solid 1.0 border lc rgb BRD(j) title STL(j), \
     for [j = 1:NS] Q using (XB(j)):(column(C0(j) + 1)):(0):(column(C0(j) + 2) - column(C0(j) + 1)) with vectors nohead \
       lc rgb SEB[j] lw 1 notitle, \
     Q using 1:(YLO):xtic(2) with points ps 0 notitle
@CLOSE
load agg."/labels.gp"
@SETQ

# 3. The timed queries over time, one column for each system: each query's
# seconds as a step, and server CPU busy and disk reads beneath.
NAME = "over-time"; @OPEN
set multiplot layout 2, NS columnsfirst margins 0.07, 0.93, 0.14, 0.84 spacing 0.1, 0.07 \
    title bench.": the timed queries over time, each query's seconds as a step, server CPU and disk reads beneath" font ",12"
do for [j = 1:NS] { load "olap-time.gp" }
unset multiplot
@CLOSE
