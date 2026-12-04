# Settings changed from the defaults

Each system runs fully durable. Every commit is synced before it is acknowledged.
The values are sized for a machine with 128 GB of memory and 8 server cores. To
run on another machine, scale the memory settings with its memory and the thread
settings with SERVER_CPUS, by the rule each row gives, and change every system alike.
A row whose value is the default says kept. Sources are the bracketed names, listed
at the end.

The run's host is Hetzner dedicated, ASUS W680/MB DC board, Intel Core i9-13900 24c, 126 GB, 2x NVMe.

The versions run are PostgreSQL 19.0, sysbench 1.1.0-92f9c2d (f69f85f).

## PostgreSQL 19.0 (systems/postgresql/conf/sysbench.conf)

| Setting | Default | Here | Why |
|---|---|---|---|
| log_checkpoints | on | kept | Its lines count the checkpoints in each timed window [docs-logging] |
| max_connections | 100 | 300 | 256 threads plus headroom [pgtune] |
| shared_buffers | 128MB | 32GB | The 8 tables of 10^7 rows stay in the cache, as each load's size.txt shows against it [docs-resource] |
| huge_pages | try | on | Shared memory in 2 MB pages, so 256 backends do not each map 32 GB in 4 kB page tables; the adapter reserves vm.nr_hugepages from postgres -C shared_memory_size_in_huge_pages before the start and gives them back after the stop, and on makes the start fail rather than run without them [docs-kernel, docs-preset, percona-hugepages] |
| work_mem | 4MB | kept | As Turborel keeps MEMORY.WORK_BYTES at its default [docs-resource] |
| hash_mem_multiplier | 2.0 | kept | The same rule [docs-resource] |
| checkpoint_timeout | 5min | 45s | A checkpoint every half timed window by PostgreSQL's own time trigger; Turborel has none, so its checkpoint pacer starts one on the same period [docs-wal, docs-wal-config] |
| checkpoint_completion_target | 0.9 | kept | Each checkpoint's writes spread over 0.9 of the 45 s [docs-wal] |
| max_wal_size | 1GB | 64GB | Large enough that the time trigger alone fires, as the WAL trigger starts a checkpoint once the WAL since the last one passes max_wal_size / (1 + checkpoint_completion_target), about 34 GB, which in 45 s is 750 MB/s of WAL; each checkpoint's log line names its trigger, and each unit counts them, so one started by WAL would show [docs-wal-config, pg-xlog] |
| min_wal_size | 80MB | 16GB | WAL segments are recycled, not made anew after each checkpoint [docs-wal, callaghan] |
| checkpoint_warning | 30s | 45s | The same as checkpoint_timeout, so a checkpoint forced by WAL sooner than the timer is logged as a warning [docs-wal] |
| effective_cache_size | 4GB | 90GB | Planner only, 3/4 of RAM [docs-query, wiki, pgtune] |
| wal_buffers | -1 (16MB at most) | 64MB | Many concurrent committers [docs-wal, haas2012] |
| wal_compression | off | lz4 | Smaller full-page images after each checkpoint [docs-wal, percona-tpcc, pgtune] |
| bgwriter_delay | 200ms | 50ms | Clean buffers ahead of eviction [callaghan] |
| bgwriter_lru_maxpages | 100 | 2000 | Same [callaghan, percona-tpcc] |
| random_page_cost | 4.0 | 1.1 | Data cached, key lookups on NVMe [pgtune, edb-hammerdb] |
| max_parallel_workers_per_gather | 2 | 0 | No useful parallel plans in OLTP [callaghan] |
| maintenance_work_mem | 64MB | 4GB | Index builds during the load [docs-populate, pgtune] |
| max_parallel_maintenance_workers | 2 | 4 | Parallel index builds during the load [pgtune] |
| autovacuum_work_mem | -1 (maintenance_work_mem) | 1GB | Caps each worker [pgtune, callaghan] |
| autovacuum_max_workers | 3 | 4 | 8 cores [callaghan c8r32] |
| autovacuum_naptime | 1min | 10s | Keep up with heavy churn [callaghan] |
| autovacuum_vacuum_cost_delay | 2ms | 1ms | Less throttling [callaghan] |
| autovacuum_vacuum_cost_limit | -1 (200) | 4000 | Less throttling [callaghan, edb-hammerdb] |
| autovacuum_vacuum_scale_factor | 0.2 | 0.05 | Vacuum earlier [callaghan] |
| autovacuum_vacuum_insert_scale_factor | 0.2 | 0.05 | Insert-heavy tables [callaghan] |
| vacuum_buffer_usage_limit | 2MB | 256MB | Faster vacuum [callaghan, docs-resource] |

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

Every system follows one rule. A checkpoint starts every half timed window, by
time. A timed window is 90 s per thread step, so a checkpoint every 45 s. Each unit counts the checkpoints that began in every timed window,
as each system reports them, into the window's manifest, and the run's manifest
gathers the counts. A timed window that writes and is at least one checkpoint period
long must hold a checkpoint, and a count of 0 there fails the unit, so no
system is measured over a window that skipped its checkpoint. No count trigger
was calibrated. Each system's count triggers are set so high that only the
time rule fires.

PostgreSQL does this with its own time trigger, checkpoint_timeout, with
checkpoint_completion_target kept at 0.9. The config holds the full plans' value,
and each unit starts the server with half its own timed window, 30 s at least. max_wal_size is large enough that
the time trigger alone fires, as its line in the config works out.
checkpoint_warning equals checkpoint_timeout, so a checkpoint forced by WAL would
also be logged as a warning. Its log_checkpoints lines give the count, and the
number begun by the WAL size trigger, which the rule expects to be 0.

## Query memory

Every system keeps its default query memory in this benchmark.

PostgreSQL keeps work_mem at 4MB and hash_mem_multiplier at 2.0.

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
| sysbench | --db-driver, host and port | none | pgsql at 127.0.0.1 and PG_PORT | The adapter's sb_conn. Over TCP on the loopback address |
| sysbench | --pgsql-user, --pgsql-password, --pgsql-db | sbtest, none and sbtest | sbtest, sbtest and sbtest | The adapter's sb_conn. Its sb_init makes the role and database before the load |
| sysbench | --report-interval | 0 | 1 | benchmarks/sysbench/sb.sh. One line of throughput and latency each second |
| sysbench | --percentile | 95 | kept | benchmarks/sysbench/sb.sh. sb_pct.lua adds p50, p99 and max each second |
| sysbench | --histogram | off | on | benchmarks/sysbench/sb.sh |
| sysbench | --tables, --table-size, --threads, --time | 1, 10000, 1 and 10 | the plan's tables, rows, each of threads, seconds | Set by benchmarks/sysbench/unit.sh from the plan |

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
