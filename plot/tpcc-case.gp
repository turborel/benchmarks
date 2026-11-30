# One case of the TPC-C plots, loaded by tpcc.gp with c set to its index.
# 2 and 4. NOPM over the timed window, with server CPU busy and disk
# writes beneath as a second panel.
FN(j) = agg."/nopm-".CASEK[c]."-".SK[j].".tsv"
FR(j) = agg."/res-".CASEK[c]."-".SK[j].".tsv"
NAME = "over-time-".CASEK[c]; @OPEN
set multiplot layout 2, 1 margins 0.1, 0.915, 0.14, 0.87 spacing 0, 0.06 \
    title "TPC-C, ".CASEN[c].": new orders per minute every 10 s, server CPU, disk writes and page cache beneath" font ",12"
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
     NaN with lines lc rgb BASEC lw 1 dt 3 title "page cache, % of RAM, left axis", \
     for [j = 1:NS] FR(j) using 1:2 with linespoints ls SLS(j) notitle, \
     for [j = 1:NS] FR(j) using 1:4 with lines lc rgb STC(j) lw 1 dt 3 notitle, \
     for [j = 1:NS] FR(j) using 1:3 axes x1y2 with linespoints ls SDS(j) notitle
unset multiplot
@CLOSE
load agg."/labels.gp"

# 3. Response time. HammerDB's time profile gives each transaction's
# percentiles over the whole run, from a uniform sample of each virtual
# user's calls, its reservoir (lib/hdb-tcl.sh). It keeps the times of the calls but not
# when they were made, so it has no response time over time, and this plot
# shows what it gives. The table has p95 median, min, max and p99 median,
# min, max of system j in columns 6j - 3 to 6j + 2.
NAME = "latency-".CASEK[c]; @OPEN
L = agg."/lat-".CASEK[c].".tsv"
P95(j) = 3 + 6 * (j - 1)
LIGHT(j) = SL2[j]
set title "TPC-C, ".CASEN[c].": p95 and p99 response time by transaction over the whole run\n(HammerDB's time profile, which keeps no times of day, so none over time)"
set ylabel "response time, ms\n(median of runs, min to max bars)"; set lmargin 12
YMAX = 0
do for [j = 1:NS] { stats L using (column(P95(j) + 5)) nooutput; YMAX = STATS_max > YMAX ? STATS_max : YMAX }
set yrange [0:YMAX * 1.15]
set xrange [-0.6:4.6]
set xtics scale 0
set tmargin 5.5; set title offset 0, 1.5; set key at graph 0.5, 1.02 center bottom horizontal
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
@CLOSE
load agg."/labels.gp"
