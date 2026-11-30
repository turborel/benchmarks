# One persistent Turborel session over the native protocol (the Tcl client
# of the pinned HammerDB fork, turborel-1.0.tm in TURBOREL_TM_DIR, its
# modules directory). Runs every query
# of QUERY_DIR PASSES+1 times, pass 0 the warm-up, and prints one line each
#   Q NAME pass P SECONDS START_EPOCH
# SECONDS is the runner's clock around the statement, from sending it to
# the receipt of its last reply, before any row is decoded. The replies are
# kept as the server sent them and decoded after the clock stops, the same
# rule as for every system (RULES.md). The commit that ends its
# transaction comes after, and a commit that fails fails the query.
# Pass 1's rows go to RESULT_DIR/NAME.p1 as CSV, for plot/compare.py, or
# pass 0's when PASSES is 0, the untimed rows passes. The client gives NULL
# as a sentinel drawn for the run, and the rows are written in the form
# every runner writes (lib/csvnull.py): NULL as \N, a text of backslashes
# then N with one backslash more, and the empty string as "". A
# file of several statements runs them in order in the one transaction,
# timed together, and its rows are those of its last query.
#   tclsh qsession.tcl PORT USER QUERY_DIR PASSES RESULT_DIR TIMEOUT_SECONDS
tcl::tm::path add $::env(TURBOREL_TM_DIR)
package require turborel
lassign $argv port user qd passes res to
file mkdir $res
set null NULL-[join [lmap _ {1 2 3 4} {format %08x [expr {int(rand() * 4294967296)}]}] ""]
proc csv {row} {
  set out {}
  foreach v $row {
    if {$v eq $::null} {
      set v {\N}
    } else {
      if {[regexp {^\\+N$} $v]} { set v "\\$v" }
      if {$v eq "" || [regexp {[,"\n\r]} $v]} { set v "\"[string map {\" \"\"} $v]\"" }
    }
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
# A query's replies as the server sent them, up to its Complete: the row
# batches undecoded. A failure raises, as the client's own reader does.
proc fetch {h sql} {
  set turborel::conn($h,columns) {}
  turborel::Query $h $sql 0
  set batches {}
  while 1 {
    lassign [turborel::Frame $h] kind body
    switch -- $kind {
      B { lappend batches $body }
      D { set o 0; set turborel::conn($h,columns) [turborel::Columns body o] }
      K { set o 0; turborel::Complete $h body o; return $batches }
      E { set o 0; turborel::Raise $h [turborel::Failure $h body o] }
      N - T { }
      default { turborel::Lost $h "the server sent a reply of kind $kind out of turn" }
    }
  }
}
# The rows of the batches fetch kept, decoded as the client decodes them.
proc decode {h batches} {
  set null $turborel::conn($h,null)
  set rows {}
  foreach body $batches {
    binary scan $body iu n
    set o 4
    for {set r 0} {$r < $n} {incr r} {
      binary scan $body @${o}iu m
      incr o 4
      set row {}
      for {set c 0} {$c < $m} {incr c} { lappend row [turborel::Value body o $null] }
      lappend rows $row
    }
  }
  return $rows
}
# The statements of a file in order. The batches are those of its last query.
proc run {h sql} {
  set batches {}
  foreach st [statements $sql] {
    if {[regexp -nocase {^(select|with|values|table)\M} $st]} { set batches [fetch $h $st] } else { turborel::exec $h $st }
  }
  return $batches
}
set h [turborel::connect -host 127.0.0.1 -port $port -user $user -nullvalue $null]
set rp [expr {min($passes, 1)}]
turborel::exec $h "SET STATEMENT.TIMEOUT_MS = [expr {$to * 1000}]"
set qs [lsort [glob -directory $qd q*.sql]]
for {set p 0} {$p <= $passes} {incr p} {
  foreach f $qs {
    set n [file rootname [file tail $f]]
    set fd [open $f]; fconfigure $fd -encoding utf-8
    set sql [string trimright [string trim [read $fd]] ";"]; close $fd
    set start [expr {[clock microseconds] / 1e6}]
    set t0 [clock microseconds]
    set rows {}
    if {[catch {set batches [run $h $sql]} msg]} {
      set t [expr {[string match -nocase *timeout* $msg] || [string match *57014* $msg] ? "TIMEOUT" : "ERROR"}]
      puts stderr "$n pass $p: $msg"
      catch {turborel::rollback $h}
    } else {
      set t [format %.4f [expr {([clock microseconds] - $t0) / 1e6}]]
      if {[catch {turborel::commit $h} msg]} {
        set t ERROR
        puts stderr "$n pass $p: its commit failed: $msg"
      } elseif {$p == $rp} {
        set rows [decode $h $batches]
      }
    }
    puts "Q $n pass $p $t [format %.6f $start]"; flush stdout
    if {$p == $rp} {
      set o [open [file join $res $n.p1] w]; fconfigure $o -encoding utf-8
      foreach r $rows { puts $o [csv $r] }
      close $o
    }
  }
}
turborel::close $h
