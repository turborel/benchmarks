dbset db pg
diset connection pg_host 127.0.0.1
diset connection pg_port 15432
dbset bm TPC-C
diset tpcc pg_count_ware 500
diset tpcc pg_storedprocs true
diset tpcc pg_driver timed
diset tpcc pg_rampup 3
diset tpcc pg_duration 20
diset tpcc pg_allwarehouse false
diset tpcc pg_timeprofile true
diset tpcc pg_total_iterations 2147483647
loadscript
vuset vu 128
vuset logtotemp 1
vuset unique 0
tcset refreshrate 10
tcset logtotemp 1
tcset unique 0
tcset timestamps 1
tcstart
vurun
tcstop
quit
