# sysbench plots, from aggregate.py sysbench. Run from this directory.
#   gnuplot -e "agg='AGG'; out='PLOTS'; term='png'; desc='10M rows x 8 tables'" sysbench.gp
load "style.gp"
load agg."/labels.gp"
NW = |WLK|; NT = |THR|
TS(t) = (t == 1) ? "1 thread" : sprintf("%d threads", t)

# 1. Relative QPS for each workload, grouped by thread count. The bars of
# the thread counts are tints of each system's colour (RSH), darkest for
# the most threads. A system alone, or one without the base, has none.
# Macros in a block are expanded as it is read, so the ones it uses are
# set before it.
NB = BOTH ? NR * NT : 1
LROT = (NW * NB > 16) ? 90 : 0
LALIGN = LROT ? "left" : "center"
if (BOTH) {
  NAME = "relative"; @OPEN
  # With several systems beside the base the title takes two lines, so it
  # stays inside the plot's width.
  set title "sysbench, ".desc.": relative throughput by client threads, ".BASEN." = 1.00,".(NR > 1 ? "\n" : " ")."higher is better for ".RELFOR
  @RELAXIS
  @BARLO
  set ylabel (NR == 1 ? SN[RI[1]]." QPS / ".BASEN." QPS" : "QPS / ".BASEN." QPS")
  set xrange [-0.6:NW - 0.4]
  set xtics () scale 0; do for [i = 1:NW] { set xtics add (WLN[i] i - 1) }
  set tmargin 4.5 + (NR - 1) * 2.4; set title offset 0, 1.5 + (NR - 1) * 1.2; set key at graph 0.5, 1.02 center bottom horizontal
  BW = 0.8 / NB
  X(b) = column(1) + (b - 1 - (NB - 1) / 2.0) * BW
  BT(b) = NR == 1 ? TS(THR[(b - 1) % NT + 1]) : SL[RI[(b - 1) / NT + 1]].", ".TS(THR[(b - 1) % NT + 1])
  plot for [b = 1:NB] agg."/rel.tsv" using (X(b)):(column(b + 2)):(X(b) - BW / 2):(X(b) + BW / 2):(BLO(column(b + 2))):(BHI(column(b + 2))) \
         with boxxyerror fc rgb RSH[b] fs solid 1.0 noborder title BT(b), \
       for [b = 1:NB] agg."/rel.tsv" using (X(b)):(LABY(column(b + 2))):(sprintf("%.2f", column(b + 2))):(LANG(column(b + 2))) \
         with labels font ",8" rotate variable @LALIGN notitle, \
       1 with lines ls 9 title BASEL." = 1.00"
  @CLOSE
  load agg."/labels.gp"
} else {
  print "sysbench.gp: no system beside the base has results, so no relative plot"
}

# 2. Absolute QPS by threads, one small panel for each workload. The
# table has median, min and max of system j in columns 3j to 3j + 2.
NAME = "throughput"; @OPEN
ROWS = NW > 4 ? 2 : 1; COLS = (NW + ROWS - 1) / ROWS
# The title names the error bars only when some run differs from another.
SPR = 0
do for [i = 1:NW] { do for [j = 1:NS] {
  stats agg."/abs-".WLK[i].".tsv" using (column(3 * j + 2) - column(3 * j + 1)) nooutput; SPR = STATS_max > SPR ? STATS_max : SPR
} }
set multiplot layout ROWS, COLS margins 0.07, 0.99, 0.15, 0.84 spacing 0.06, 0.15 \
    title "sysbench, ".desc.": queries per second by client threads, median of runs".(SPR > 0 ? ", min to max as error bars" : ", one run, so no spread") font ",12"
set key at screen 0.99, 0.925 right top horizontal
set xrange [-0.3:NT - 0.7]
set xtics () scale 0.6; do for [k = 1:NT] { set xtics add (sprintf("%d", THR[k]) k - 1) }
set xlabel "client threads" offset 0, 0.4
C0(j) = 3 * j
do for [i = 1:NW] {
  F = agg."/abs-".WLK[i].".tsv"
  YMAX = 0
  do for [j = 1:NS] { stats F using (column(C0(j) + 2)) nooutput; YMAX = STATS_max > YMAX ? STATS_max : YMAX }
  @KTICS
  set title WLN[i] font ",10" offset 0, -0.7
  set ylabel ((i - 1) % COLS == 0 ? "queries per second" : "")
  if (i > 1) { unset key }
  plot for [o = 1:NO] F using 1:(column(C0(OI[o]))):(column(C0(OI[o]) + 1)):(column(C0(OI[o]) + 2)) with yerrorlines \
         lc rgb OLC(OI[o]) lw OLW(OI[o]) pt SPT[OI[o]] ps SPS[OI[o]] + 0.25 notitle, \
       for [j = 1:NS] F using 1:(column(C0(j))):(column(C0(j) + 1)):(column(C0(j) + 2)) with yerrorlines ls SLS(j) title STL(j)
  @HOSTOFF
}
unset multiplot
@CLOSE
load agg."/labels.gp"

# 3. Over time at one thread count, QPS and p95 latency each step.
do for [w = 1:|TLW|] { load "sysbench-tl.gp" }
