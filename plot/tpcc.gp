# TPC-C plots, from aggregate.py tpcc. Run from this directory.
#   gnuplot -e "agg='AGG'; out='PLOTS'; term='png'" tpcc.gp
load "style.gp"
load agg."/labels.gp"
NC = |CASEK|

# 1. Relative NOPM for each case, one bar for each system beside the base.
# A system alone, or one without the base, has none.
if (BOTH) {
  NAME = "relative"; @OPEN
  set title "TPC-C (HammerDB TPROC-C driver): relative new orders per minute, ".BASEN." = 1.00, higher is better for ".RELFOR
  @RELAXIS
  @BARLO
  set ylabel (NR == 1 ? SN[RI[1]]." NOPM / ".BASEN." NOPM" : "NOPM / ".BASEN." NOPM")
  set xrange [-0.6:NC - 0.4]
  set xtics () scale 0; do for [i = 1:NC] { set xtics add (CASEN[i] i - 1) }
  set tmargin 4.5; set title offset 0, 1.5; set key at graph 0.5, 1.02 center bottom horizontal
  BW = (NC > 1 ? 0.5 : 0.3) / NR
  X(r) = $1 + (r - 1 - (NR - 1) / 2.0) * BW
  plot for [r = 1:NR] agg."/rel.tsv" using (X(r)):(column(r + 2)):(X(r) - BW / 2):(X(r) + BW / 2):(BLO(column(r + 2))):(BHI(column(r + 2))) \
         with boxxyerror fc rgb SC[RI[r]] fs solid 1.0 border lc rgb BRD(RI[r]) title STL(RI[r]), \
       for [r = 1:NR] agg."/rel.tsv" using (X(r)):(LABY(column(r + 2))):(sprintf("%.2f", column(r + 2))) with labels font ",9" notitle, \
       1 with lines ls 9 title BASEL." = 1.00"
  @CLOSE
  load agg."/labels.gp"
} else {
  print "tpcc.gp: no system beside the base has results, so no relative plot"
}

# Plots 2 to 4 for each case. A loaded file reads its macros line by line,
# which a loop body does not.
do for [c = 1:NC] { load "tpcc-case.gp" }
