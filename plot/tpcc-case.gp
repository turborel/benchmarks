# One case of the TPC-C plots, loaded by tpcc.gp with c set to its index.
# 2 and 4. NOPM over the timed window, with server CPU busy and disk
# writes beneath as a second panel.
FN(j) = agg."/nopm-".CASEK[c]."-".SK[j].".tsv"
FR(j) = agg."/res-".CASEK[c]."-".SK[j].".tsv"
NAME = "over-time-".CASEK[c]; @OPEN
set multiplot layout 2, 1 margins 0.1, 0.915, 0.14, 0.87 spacing 0, 0.06 \
    title "TPC-C, ".CASEN[c].": new orders per minute every 10 s, server CPU and disk writes beneath" font ",12"
set xrange [0:WLEN[c]]
set xlabel ""; set format x ""
YMAX = 0; Y2MAX = 0
do for [j = 1:NS] {
  stats FN(j) using 4 nooutput; YMAX = STATS_max > YMAX ? STATS_max : YMAX
  stats FR(j) using 3 nooutput; Y2MAX = STATS_max > Y2MAX ? STATS_max : Y2MAX
}
@KTICS
set ylabel "new orders per minute\n(median of runs)" offset -1.5, 0
set key at screen 0.915, 0.925 right top horizontal
set style fill transparent solid 0.18 noborder
plot for [j = 1:NS] FN(j) using 1:3:4 with filledcurves fc rgb STC(j) notitle, \
     for [o = 1:NO] FN(OI[o]) using 1:2 with lines lc rgb OLC(OI[o]) lw OLW(OI[o]) notitle, \
     for [j = 1:NS] FN(j) using 1:2 with linespoints ls SLS(j) title STL(j)
@HOSTOFF
set format x "%g"; set xlabel "seconds into the timed window" offset 0, 0.4
set ylabel "server cores busy, %"
set y2label "disk write, MB/s"
set yrange [0:100]; set ytics 0, 25, 100
@KTICS2
set key at screen 0.1, 0.47 left top horizontal font ",9" samplen 2
plot NaN with lines lc rgb BASEC lw 2 title "CPU busy, left axis", \
     NaN with lines lc rgb BASEC lw 2 dt 2 title "disk write, right axis", \
     for [j = 1:NS] FR(j) using 1:2 with linespoints ls SLS(j) notitle, \
     for [j = 1:NS] FR(j) using 1:3 axes x1y2 with linespoints ls SDS(j) notitle
unset multiplot
@CLOSE
load agg."/labels.gp"

# 3. Response time. With neworder-lat.log in every run, NEW ORDER's p95
# and p99 over the timed window. Otherwise HammerDB's time profile holds
# percentiles only for the whole run, so the plot shows those, for each
# transaction. The table has p95 median, min, max and p99 median, min, max
# of system j in columns 6j - 3 to 6j + 2.
NAME = "latency-".CASEK[c]; @OPEN
LN(j) = agg."/latts-".CASEK[c]."-".SK[j].".tsv"
L = agg."/lat-".CASEK[c].".tsv"
P95(j) = 3 + 6 * (j - 1)
LIGHT(j) = SL2[j]
if (LATTS[c]) {
  set title "TPC-C, ".CASEN[c].": NEW ORDER p95 and p99 response time every 10 s, median of runs"
  set xrange [0:WLEN[c]]
  set xlabel "seconds into the timed window"
  set ylabel "response time, ms (median of runs)"
  YMAX = 0
  do for [j = 1:NS] { stats LN(j) using 5 nooutput; YMAX = STATS_max > YMAX ? STATS_max : YMAX }
  set yrange [0:YMAX * 1.15]
  set tmargin 4.5; set title offset 0, 1.5; set key at graph 0.5, 1.02 center bottom horizontal
  plot for [j = 1:NS] LN(j) using 1:2 with linespoints ls SLS(j) title STL(j)." p95", \
       for [j = 1:NS] LN(j) using 1:5 with linespoints ls SDS(j) title STL(j)." p99"
} else {
  set title "TPC-C, ".CASEN[c].": p95 and p99 response time by transaction over the whole run, HammerDB time profile"
  set ylabel "response time, ms\n(median of runs, min to max bars)"; set lmargin 12
  YMAX = 0
  do for [j = 1:NS] { stats L using (column(P95(j) + 5)) nooutput; YMAX = STATS_max > YMAX ? STATS_max : YMAX }
  set yrange [0:YMAX * 1.15]
  set xrange [-0.6:4.6]
  set xtics scale 0
  set tmargin 4.5; set title offset 0, 1.5; set key at graph 0.5, 1.02 center bottom horizontal
  BW = 0.38 / NS
  XB(k) = $1 + (k - NS - 0.5) * BW
  set style fill solid 1.0 noborder
  plot for [j = 1:NS] L using (XB(2 * j - 1)):(column(P95(j))):(XB(2 * j - 1) - BW / 2):(XB(2 * j - 1) + BW / 2):(0):(column(P95(j))) \
         with boxxyerror fc rgb STC(j) title STL(j)." p95", \
       for [j = 1:NS] L using (XB(2 * j)):(column(P95(j) + 3)):(XB(2 * j) - BW / 2):(XB(2 * j) + BW / 2):(0):(column(P95(j) + 3)) \
         with boxxyerror fc rgb LIGHT(j) title STL(j)." p99", \
       for [j = 1:NS] L using (XB(2 * j - 1)):(column(P95(j) + 1)):(0):(column(P95(j) + 2) - column(P95(j) + 1)) with vectors nohead lc rgb EDGE lw 1 notitle, \
       for [j = 1:NS] L using (XB(2 * j)):(column(P95(j) + 4)):(0):(column(P95(j) + 5) - column(P95(j) + 4)) with vectors nohead lc rgb EDGE lw 1 notitle, \
       L using 1:(0):xtic(2) with points ps 0 notitle
}
@CLOSE
load agg."/labels.gp"
