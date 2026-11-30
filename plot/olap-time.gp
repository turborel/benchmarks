# One system's column of the analytic over-time plot, loaded by olap.gp
# with j the index of the system in SK.
FT = agg."/tl-".SK[j].".tsv"; FR = agg."/res-".SK[j].".tsv"
TE = TEND[j]
FIRST = (j == 1)
set xrange [0:TE * 1.02]
set title STL(j) font ",10" offset 0, -0.5
set xlabel ""; set format x ""
set logscale y 10; set yrange [10**floor(log10(QMIN)):10**ceil(log10(QMAX) + 0.1)]; set ytics format "%g"
set ylabel (FIRST ? "query seconds, log scale" : "")
plot FT using 1:2 with steps lc rgb OLC(j) lw OLW(j) notitle, FT using 1:2 with steps lc rgb STC(j) lw 2 notitle
@HOSTOFF
unset logscale y; unset title
set format x "%g"; set xlabel "seconds from the first timed query" offset 0, 0.4
set yrange [0:100]; set ytics 0, 25, 100
set ylabel (FIRST ? "server cores busy, %" : "")
# A run shorter than the monitors' one-second step has no samples, and its
# panel says so instead of drawing nothing, in two short centred lines
# that fit the panel's width however many systems share the row.
NRES = int(system(sprintf("grep -c '^[0-9]' '%s' 2>/dev/null || true", FR)))
if (NRES > 0) {
  stats FR using 3 nooutput; Y2MAX = STATS_max
  @KTICS2
  set y2label "disk read, MB/s"
  set key top right horizontal font ",9" samplen 2
  plot FR using 1:2 with lines lc rgb OLC(j) lw OLW(j) notitle, \
       FR using 1:2 with linespoints lc rgb STC(j) lw 2 pt 7 ps 0.5 notitle, \
       FR using 1:3 axes x1y2 with linespoints lc rgb BRD(j) lw 2 dt 2 pt 6 ps 0.5 notitle, \
       FR using 1:4 with lines lc rgb STC(j) lw 1 dt 3 notitle, \
       NaN with lines lc rgb BASEC lw 2 title "CPU", NaN with lines lc rgb BASEC lw 2 dt 2 title "disk read (right)", \
       NaN with lines lc rgb BASEC lw 1 dt 3 title "page cache, % of RAM"
} else {
  set label 997 "no CPU or disk samples\n(the run was under 1 s)" at graph 0.5, 0.5 center font (NS > 4 ? ",7" : ",8") textcolor rgb "#666666"
  plot NaN notitle
  unset label 997
}
unset y2tics; set y2label ""; set ytics auto
