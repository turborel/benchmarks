# Settings changed from the defaults

Each system runs fully durable. Every commit is synced before it is acknowledged.
The values are sized for a machine with 128 GB of memory and 8 server cores. To
run on another machine, scale the memory settings with its memory and the thread
settings with SERVER_CPUS, by the rule each row gives, and change every system alike.
A row whose value is the default says kept. Sources are the bracketed names, listed
at the end.

The run's host is Hetzner dedicated, ASUS W680/MB DC board, Intel Core i9-13900 24c, 126 GB, 2x NVMe.

The versions run are PostgreSQL 19.0, HammerDB 6.1.1 (dda274f), dbgen (852ad0a).

The results derive from the TPC-H specification. They are not audited and are not comparable with published TPC-H results.

## PostgreSQL 19.0 (systems/postgresql/conf/tpch-hammerdb.conf)

| Setting | Default | Here | Why |
|---|---|---|---|
| log_checkpoints | on | kept | So a checkpoint during a timed set would show in the log [docs-logging] |
| max_connections | 100 | kept | One virtual user and the suite's admin client [docs-connection] |
| shared_buffers | 128MB | 48GB | SF10 fits whole and so does SF30, by the TPC's sizing of about 1 GB a scale factor and each load's size.txt; lineitem, about 70 percent of the data, is under shared_buffers/4 at SF10, so its scans use the cache, and over it at SF30, so its scans read through a 256 kB ring from the OS cache, which holds the SF30 database beside the huge pages; no shared_buffers the memory allows would bring SF30's lineitem under that limit [pg-buffer-readme, docs-resource] |
| huge_pages | try | on | Shared memory in 2 MB pages; the adapter reserves vm.nr_hugepages from postgres -C shared_memory_size_in_huge_pages before the start and gives them back after the stop, and on makes the start fail rather than run without them [docs-kernel, docs-preset] |
| effective_cache_size | 4GB | 90GB | Planner only, shared_buffers plus the OS cache, 3/4 of RAM, more than either database [wiki, pgtune] |
| work_mem | 4MB | 256MB | Sorts and hashes of both scale factors in memory; 8 processes x 6 nodes x 1 GB (work_mem x hash_mem_multiplier) stays under the memory left beside shared_buffers [hammerdb-tproch, docs-resource] |
| hash_mem_multiplier | 2.0 | 4.0 | The docs give 2 to 8 once work_mem is 40MB or more [docs-resource] |
| max_parallel_workers_per_gather | 2 | 7 | The adapter starts the server with SERVER_N - 1, 7 on 8 server cores, so the leader and its workers fill the cores, and HammerDB's pg_degree_of_parallel takes the same value (systems/postgresql/bench/tpch.sh) [hammerdb-tproch] |
| jit | off, as postgres --describe-config gives it | on | JIT compiles the expressions of long analytic queries, which is what it is for [docs-jit] |
| random_page_cost | 4.0 | 1.1 | Both scale factors stay in memory [pgtune] |
| maintenance_work_mem | 64MB | 4GB | Index builds after the load [docs-populate, pgtune] |
| max_parallel_maintenance_workers | 2 | 4 | Parallel index builds [pgtune] |
| max_wal_size | 1GB | 32GB | Bulk load only [docs-populate] |
| checkpoint_timeout | 5min | 30min | Bulk load only [docs-populate, edb-checkpoints] |

## Huge pages

PostgreSQL runs with huge_pages = on. Before PostgreSQL starts, its adapter asks
it how many 2 MB pages its shared memory takes (`postgres -C
shared_memory_size_in_huge_pages` with the config), reserves that many in
vm.nr_hugepages, and gives them back after the server stops. The number is
shared_buffers plus the rest of PostgreSQL's shared memory,
such as the WAL buffers and the lock tables [docs-kernel]. Reserving huge pages
needs root, so the suite runs as root. PostgreSQL then fails to start rather than
run without them.

## Checkpoints

The queries write nothing, so no checkpoint falls in a timed pass or set and the
checkpoint settings do not matter there. They only keep checkpoints far apart
during the load.

## Caches

Each load writes the size of its data directory to load/SYSTEM-DATASET/size.txt
in the run's results. Set each system's size against its cache, the buffer pool
or the page cache vmstat shows after the warm-up. Where a dataset is larger than
a system's cache, the rest was read from the OS cache or the drive.

## Connections and sessions

Where each server listens, how the clients reach it, and the session settings the
suite sets. None of these is tuning. Each adapter sets the ports and sockets on its
server's command line, from the variables in the README.

| System or client | Setting | Default | Here | Why |
|---|---|---|---|---|
| PostgreSQL | listen_addresses | localhost | 127.0.0.1 | TCP on the loopback address only, as every client runs on the same machine [docs-connection] |
| PostgreSQL | port | 5432 | PG_PORT, 15432 | Set by the adapter with -c port, away from a packaged server [docs-connection] |
| PostgreSQL | unix_socket_directories | /var/run/postgresql in the PGDG packages | work/run/pg | Set by the adapter with -c unix_socket_directories. The suite's own psql connects here [docs-connection] |
| PostgreSQL | logging_collector | off | kept | The server log goes to work/logs/pg.log through pg_ctl -l, where the log_checkpoints lines are read [docs-logging] |
| PostgreSQL | authentication (initdb --auth) | trust | kept | initdb --auth=trust. A client of this machine is not asked for a password [docs-auth-trust] |
| PostgreSQL | encoding and locale (initdb) | from the environment | UTF8 and C | initdb -E UTF8 --locale=C, the same on every machine |
| PostgreSQL | statement_timeout, lock_timeout, idle_in_transaction_session_timeout | 0, 0 and 0 | kept | No limit [docs-client] |
| HammerDB | pg_host and pg_port | localhost and the default port | 127.0.0.1 and PG_PORT | The adapter's hdb_conn. Over TCP on the loopback address |
| HammerDB | pg_degree_of_parallel | 2 | SERVER_CPUS less one | The adapter's hdb_extra, SERVER_N - 1, the same value the adapter starts the server with as max_parallel_workers_per_gather [hammerdb-tproch] |
| HammerDB | total_querysets | 1 | kept | lib/hdb-tcl.sh. Each set is its own HammerDB run under the monitors |
| HammerDB | raise_query_error | false | true | lib/hdb-tcl.sh. A query error ends the run instead of being timed |
| HammerDB | verbose | false | kept | lib/hdb-tcl.sh. Its output prints every result row inside the query's timer. Each set's texts are logged after its clock instead (HAMMERDB_QUERY_LOG) |
| HammerDB | HAMMERDB_SET_SEED | unseeded | seed_base + 100 x run (+ 50 for the warm-up) | benchmarks/tpch/hammerdb/unit.sh. Set N seeds with it plus N, so every system draws the same parameters set by set |
| HammerDB | timeouts | none | none | HammerDB sets no statement or session timeout on any system |

## Sources

PostgreSQL 19
- docs-resource: https://www.postgresql.org/docs/19/runtime-config-resource.html
- docs-wal: https://www.postgresql.org/docs/19/runtime-config-wal.html
- docs-query: https://www.postgresql.org/docs/19/runtime-config-query.html
- docs-connection: https://www.postgresql.org/docs/19/runtime-config-connection.html
- docs-populate: https://www.postgresql.org/docs/19/populate.html
- docs-wal-config: https://www.postgresql.org/docs/19/wal-configuration.html (a checkpoint every checkpoint_timeout, or sooner when max_wal_size is about to be passed)
- docs-kernel: https://www.postgresql.org/docs/19/kernel-resources.html#LINUX-HUGE-PAGES (huge_pages, vm.nr_hugepages, and postgres -C shared_memory_size_in_huge_pages to size them)
- docs-preset: https://www.postgresql.org/docs/19/runtime-config-preset.html (shared_memory_size_in_huge_pages)
- docs-logging: https://www.postgresql.org/docs/19/runtime-config-logging.html (log_checkpoints, logging_collector)
- docs-jit: https://www.postgresql.org/docs/19/jit-decision.html (JIT pays off on long queries that are CPU bound, analytic ones)
- docs-client: https://www.postgresql.org/docs/19/runtime-config-client.html (statement_timeout, lock_timeout, idle_in_transaction_session_timeout)
- docs-auth-trust: https://www.postgresql.org/docs/19/auth-trust.html
- release-notes: https://www.postgresql.org/docs/19/release-19.html
- wiki: https://wiki.postgresql.org/wiki/Tuning_Your_PostgreSQL_Server
- pgtune: https://github.com/le0pard/pgtune (its formulas)
- edb-checkpoints: https://www.enterprisedb.com/blog/basics-tuning-checkpoints
- edb-hammerdb: https://www.enterprisedb.com/blog/postgresql-performance-optimizing-tuning-database-configurations-parameters-benchmark
- haas2012: https://www.postgresql.org/list/pgsql-hackers/since/201203110000 (the thread "wal_buffers, redux" of 2012-03-11 on pgsql-hackers, wal_buffers 64MB vs 16MB)
- percona-tpcc: https://www.percona.com/blog/tuning-postgresql-for-sysbench-tpcc/
- percona-hugepages: https://www.percona.com/blog/why-linux-hugepages-are-super-important-for-database-servers-a-case-with-postgresql/
- callaghan: https://github.com/mdcallag/mytools/tree/master/bench/conf (conf.diff.cx10b_c32r128 and the c8r32 confs), https://smalldatum.blogspot.com/2026/01/postgres-vs-tproc-c-on-small-server.html
- vondra-aio: https://vondra.me/posts/tuning-aio-in-postgresql-18/
- vondra-random-io: https://vondra.me/posts/the-real-cost-of-random-io/
- pg-xlog: https://github.com/postgres/postgres/blob/REL_19_STABLE/src/backend/access/transam/xlog.c (CalculateCheckpointSegments, the WAL trigger at max_wal_size / (1 + checkpoint_completion_target))
- pg-buffer-readme: https://github.com/postgres/postgres/blob/REL_19_STABLE/src/backend/storage/buffer/README (seq scans over shared_buffers/4 use a 256 kB ring)

HammerDB
- hammerdb-tproch: https://www.hammerdb.com/docs/ch12s02.html and https://www.hammerdb.com/docs/ch12s06.html
