# One persistent Turborel session over the native protocol (the Tcl client
# of the pinned HammerDB fork, turborel-1.0.tm in TURBOREL_TM_DIR, its
# modules directory). Runs every query
# of QUERY_DIR PASSES+1 times, pass 0 the warm-up, and prints one line each
#   Q NAME pass P SECONDS START_EPOCH
# SECONDS is the runner's clock around the statement, from sending it to
# holding its last row; the commit that ends its transaction comes after.
# Pass 1's rows go to RESULT_DIR/NAME.p1 as CSV, for plot/compare.py. A
# file of several statements runs them in order in the one transaction,
# timed together, and its rows are those of its last query.
#   tclsh qsession.tcl PORT USER QUERY_DIR PASSES RESULT_DIR TIMEOUT_SECONDS
tcl::tm::path add $::env(TURBOREL_TM_DIR)
package require turborel
lassign $argv port user qd passes res to
file mkdir $res
proc csv {row} {
  set out {}
  foreach v $row {
    if {[regexp {[,"\n\r]} $v]} { set v "\"[string map {\" \"\"} $v]\"" }
    lappend out $v
  }
  return [join $out ,]
}
# The statements of a text, split at each semicolon outside quotes.
proc statements {sql} {
  set out {}; set cur {}; set q {}
  foreach c [split $sql {}] {
    if {$q ne {}} { if {$c eq $q} { set q {} } } elseif {$c eq "'" || $c eq "\""} { set q $c } elseif {$c eq ";"} {
      if {[string trim $cur] ne {}} { lappend out [string trim $cur] }; set cur {}; continue
    }
    append cur $c
  }
  if {[string trim $cur] ne {}} { lappend out [string trim $cur] }
  return $out
}
proc run {h sql} {
  set rows {}
  foreach st [statements $sql] {
    if {[regexp -nocase {^(select|with|values|table)\M} $st]} { set rows [turborel::select $h $st] } else { turborel::exec $h $st }
  }
  return $rows
}
set h [turborel::connect -host 127.0.0.1 -port $port -user $user]
turborel::exec $h "SET STATEMENT.TIMEOUT_MS = [expr {$to * 1000}]"
set qs [lsort [glob -directory $qd q*.sql]]
for {set p 0} {$p <= $passes} {incr p} {
  foreach f $qs {
    set n [file rootname [file tail $f]]
    set fd [open $f]; fconfigure $fd -encoding utf-8
    set sql [string trimright [string trim [read $fd]] ";"]; close $fd
    set start [expr {[clock microseconds] / 1e6}]
    set t0 [clock microseconds]
    if {[catch {set rows [run $h $sql]} msg]} {
      set t [expr {[string match -nocase *timeout* $msg] || [string match *57014* $msg] ? "TIMEOUT" : "ERROR"}]
      puts stderr "$n pass $p: $msg"; set rows {}
      catch {turborel::rollback $h}
    } else {
      set t [format %.4f [expr {([clock microseconds] - $t0) / 1e6}]]
      catch {turborel::commit $h}
    }
    puts "Q $n pass $p $t [format %.6f $start]"; flush stdout
    if {$p == 1} {
      set o [open [file join $res $n.p1] w]; fconfigure $o -encoding utf-8
      foreach r $rows { puts $o [csv $r] }
      close $o
    }
  }
}
turborel::close $h
