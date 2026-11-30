# One over-time plot of sysbench.gp, for workload TLW[w]: queries per second
# and p95 latency each step, with the min to max band of the runs.
FN(j) = agg."/tl-".TLW[w]."-".SK[j].".tsv"
NAME = "over-time-".TLW[w]; @OPEN
WN = TLW[w]; do for [i = 1:NW] { if (WLK[i] eq TLW[w]) { WN = WLN[i] } }
set multiplot layout 2, 1 margins 0.08, 0.98, 0.14, 0.87 spacing 0, 0.07 \
    title sprintf("sysbench %s, %s, %d client threads: queries per second and p95 latency every %d s, median of runs", WN, desc, TLT, STEP) font ",12"
XE = 0; YMAX = 0; Y2 = 0
do for [j = 1:NS] {
  stats FN(j) using 1:4 nooutput
  XE = STATS_max_x > XE ? STATS_max_x : XE; YMAX = STATS_max_y > YMAX ? STATS_max_y : YMAX
  stats FN(j) using 7 nooutput; Y2 = STATS_max > Y2 ? STATS_max : Y2
}
set xrange [0:XE]
set xlabel ""; set format x ""
@KTICS
set ylabel "queries per second"
set key at screen 0.98, 0.925 right top horizontal
set style fill transparent solid 0.18 noborder
plot for [j = 1:NS] FN(j) using 1:3:4 with filledcurves fc rgb STC(j) notitle, \
     for [j = 1:NS] FN(j) using 1:2 with lines lc rgb OLC(j) lw OLW(j) notitle, \
     for [j = 1:NS] FN(j) using 1:2 with linespoints ls SLS(j) title STL(j)
@HOSTOFF
set format x "%g"; set xlabel "seconds into the measured run" offset 0, 0.4
set ytics auto; set yrange [0:Y2 * 1.15]
set ylabel "p95 latency, ms\n(median of the per-second p95s)"
unset key
plot for [j = 1:NS] FN(j) using 1:6:7 with filledcurves fc rgb STC(j) notitle, \
     for [j = 1:NS] FN(j) using 1:5 with lines lc rgb OLC(j) lw OLW(j) notitle, \
     for [j = 1:NS] FN(j) using 1:5 with linespoints ls SLS(j) notitle
unset multiplot
@CLOSE
load agg."/labels.gp"
