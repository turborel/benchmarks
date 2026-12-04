dbset db pg
diset connection pg_host 127.0.0.1
diset connection pg_port 15432
dbset bm TPC-C
diset tpcc pg_count_ware 2000
diset tpcc pg_num_vu 16
diset tpcc pg_storedprocs true
diset tpcc pg_partition false
buildschema
quit
