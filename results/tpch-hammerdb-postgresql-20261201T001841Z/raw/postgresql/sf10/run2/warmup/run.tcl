dbset db pg
diset connection pg_host 127.0.0.1
diset connection pg_port 15432
dbset bm TPC-H
diset tpch pg_scale_fact 10
diset tpch pg_total_querysets 1
diset tpch pg_raise_query_error true
diset tpch pg_verbose false
diset tpch pg_degree_of_parallel 7
loadscript
vuset vu 1
vuset logtotemp 1
vuset unique 0
vurun
quit
