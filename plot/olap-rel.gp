# The relative plot of olap.gp, loaded only when a system beside the base
# has results. A loaded file expands its macros line by line.
NAME = "relative"; @OPEN
# With several systems beside the base the title takes two lines, so it
# stays inside the plot's width.
set title bench.": relative speed, ".BASEN." = 1.00,".(NR > 1 ? "\n" : " ")."higher is better for ".RELFOR
@RELAXIS
@BARLO
set ylabel (NR == 1 ? BASEN." time / ".SN[RI[1]]." time" : BASEN." time / each system's time")
XG(i) = i < NQ ? i : i + 0.7
set xrange [-0.7:NQ + 1.3]
set xtics scale 0 font ",9"
if (LROT) { set xtics rotate by 90 right }
set tmargin 4.5 + (NR > 1 ? 1.2 : 0); set title offset 0, 1.5; set key at graph 0.5, 1.02 center bottom horizontal
BW = 0.7 / NR
X(r) = XG($1) + (r - 1 - (NR - 1) / 2.0) * BW
GMC(r) = NR == 1 ? EDGE : SC[RI[r]]
plot for [r = 1:NR] R using (X(r)):(column(r + 2)):(X(r) - BW / 2):(X(r) + BW / 2):(BLO(column(r + 2))):(BHI(column(r + 2))) with boxxyerror \
       fc rgb SC[RI[r]] fs solid 1.0 border lc rgb BRD(RI[r]) notitle, \
     for [r = 1:NR] R using (X(r)):($1 < NQ ? 1/0 : column(r + 2)):(X(r) - BW / 2):(X(r) + BW / 2):(BLO(column(r + 2))):(BHI(column(r + 2))) with boxxyerror \
       fc rgb GMC(r) fs solid 1.0 border lc rgb (NR == 1 ? EDGE : BRD(RI[r])) notitle, \
     for [r = 1:NR] R using (X(r)):(LABY(column(r + 2))):(sprintf("%.2f", column(r + 2))):(LANG(column(r + 2))) with labels font ",8" rotate variable @LALIGN notitle, \
     for [r = 1:NR] NaN with boxes fc rgb SC[RI[r]] fs solid 1.0 border lc rgb BRD(RI[r]) title STL(RI[r]), \
     NaN with boxes fc rgb EDGE title (NR == 1 ? "geometric mean" : ""), \
     R using (XG($1)):(BAR0):xtic(2) with points ps 0 notitle, \
     1 with lines ls 9 title BASEL." = 1.00"
@CLOSE
load agg."/labels.gp"
@SETQ
