# Settings changed from the defaults

Each system runs fully durable. Every commit is synced before it is acknowledged.
The values are sized for a machine with 128 GB of memory and 8 server cores. To
run on another machine, scale the memory settings with its memory and the thread
settings with SERVER_CPUS, by the rule each row gives, and change every system alike.
A row whose value is the default says kept. Sources are the bracketed names, listed
at the end.

The run's host is Hetzner dedicated, ASUS W680/MB DC board, Intel Core i9-13900 24c, 126 GB, 2x NVMe.

The versions run are ClickHouse 26.10.12.13.

## ClickHouse 26.10.12.13 (systems/clickhouse/conf/analytic.xml, systems/clickhouse/conf/analytic-users.xml)

| Setting | Default | Here | Why |
|---|---|---|---|
| async_load_databases | true | false | Tables are loaded at start-up, not inside the first query, as the official ClickBench install sets it [cb-install]. |
| primary_key_lazy_load | true | 0 | The same reason. Primary keys and column sizes are read at start-up [cb-install, ch-mergetree-settings]. |
| columns_and_secondary_indices_sizes_lazy_calculation | true | 0 | The same reason. Primary keys and column sizes are read at start-up [cb-install, ch-mergetree-settings]. |
| max_threads | 0 (auto) | server cores | Auto counts all online cores, not the SERVER_CPUS the server is pinned to, as getNumberOfCPUCoresToUse.cpp reads /sys/devices/system/cpu/online and only cgroups lower it. So a query would run more threads than it has cores. The adapter fills in the number of server cores [ch-settings, ch-src-cores]. |
| max_final_threads | 0 (auto) | server cores | Auto counts all online cores, not the SERVER_CPUS the server is pinned to, as getNumberOfCPUCoresToUse.cpp reads /sys/devices/system/cpu/online and only cgroups lower it. So a query would run more threads than it has cores. The adapter fills in the number of server cores [ch-settings, ch-src-cores]. |
| max_insert_threads | 0 (auto) | server cores | Auto counts all online cores, not the SERVER_CPUS the server is pinned to, as getNumberOfCPUCoresToUse.cpp reads /sys/devices/system/cpu/online and only cgroups lower it. So a query would run more threads than it has cores. The adapter fills in the number of server cores [ch-settings, ch-src-cores]. |
| max_parsing_threads | 0 (auto) | server cores | Auto counts all online cores, not the SERVER_CPUS the server is pinned to, as getNumberOfCPUCoresToUse.cpp reads /sys/devices/system/cpu/online and only cgroups lower it. So a query would run more threads than it has cores. The adapter fills in the number of server cores [ch-settings, ch-src-cores]. |
| join_use_nulls | 0 | 1 | Standard outer-join results (TPC-H Q13), the one setting ClickHouse's own TPC-H kit applies [ch-tpch-kit]. |
| use_query_condition_cache | 1 | kept | As in ClickHouse's official ClickBench results. The query condition cache keeps, per filter and granule, whether any row matched, so a repeated filter skips granules it knows hold none. It caches what the source data holds, not results, which ClickBench's rules allow [ch-qcc, cb-readme, cb-install]. |
| use_query_cache | 0 | kept | No result cache [ch-query-cache, cb-readme]. |
| use_uncompressed_cache | 0 | kept | ClickHouse reads its table data through the OS page cache, which holds the whole dataset after the warm-up pass. The page-cache size the monitors keep with each run (vmstat's cache column) shows it. Turborel's buffer pool is the counterpart [ch-caches]. |

Table settings are in each benchmark's sql/clickhouse-ddl.sql. fsync_after_insert = 1,
fsync_part_directory = 1 and min_rows_to_fsync_after_merge = 1 (defaults 0, 0 and 0)
sync every insert and merge before it is acknowledged, as a durable commit is
[cb-create, ch-mergetree-settings].

## Checkpoints

The queries write nothing, so no checkpoint falls in a timed pass and the
checkpoint settings do not matter there. They only keep checkpoints far apart
during the load.

## Caches

Each load writes the size of its data directory to load/SYSTEM-DATASET/size.txt
in the run's results. Set each system's size against its cache, the buffer pool
or the page cache vmstat shows after the warm-up. Where a dataset is larger than
a system's cache, the rest was read from the OS cache or the drive.

ClickHouse reads its table data through the OS page cache, which holds the whole
dataset after the warm-up pass. It keeps use_uncompressed_cache at its default,
off. The page-cache size the monitors keep with each run (vmstat's cache column)
shows it.

The query condition cache stays at its default, on, as in ClickHouse's official
ClickBench results. It caches which granules of the source data match a filter,
never a result, which ClickBench's rules allow [ch-qcc, cb-readme]. No setting
turns it off. The query result cache stays off, its default.

## Schema

Each system loads ClickBench's hits table with its own types for the same
columns. Every column is NOT NULL on both. The columns ClickHouse keeps as
Int64 are BIGINT on Turborel too, but for five. WatchID, UserID, FUniqID,
RefererHash and URLHash hold random 64-bit ids and hashes of up to 19
digits, and Turborel's BIGINT is NUMERIC(18, 0) by design, as its manual's
appendix of implementation-defined values says. The standard lets BIGINT's
precision be the implementation's (ISO/IEC 9075-2:2023 6.1 SR30). Those five
are NUMERIC(19) NOT NULL on Turborel, which holds every 64-bit value.

## Connections and sessions

Where each server listens, how the clients reach it, and the session settings the
suite sets. None of these is tuning. Each adapter sets the ports and sockets on its
server's command line, from the variables in the README.

| System or client | Setting | Default | Here | Why |
|---|---|---|---|---|
| ClickHouse | listen_host | ::1 and 127.0.0.1 | 127.0.0.1 | TCP on the loopback address only [ch-server-config] |
| ClickHouse | tcp_port | 9000 | CH_PORT, 19000 | The @TCP@ in the config, filled in by the adapter [ch-server-config] |
| ClickHouse | http_port | 8123 | CH_HTTP_PORT, 18123 | The @HTTP@ in the config, filled in by the adapter. The query runner connects here [ch-server-config] |
| ClickHouse | interserver_http_port | 9009 in the packaged config | not set | Not opened, as this server has no replicas [ch-server-config] |
| ClickHouse | mysql_port, postgresql_port | 9004 and 9005 in the packaged config | removed | Not opened |
| ClickHouse | user default | no password, any address in the packaged users.xml | no password, 127.0.0.1 and ::1 only | systems/clickhouse/conf/analytic-users.xml |
| ClickHouse | max_execution_time | 0 | 600 | Set per session by systems/clickhouse/qsession.py. A query over 600 s fails the unit [ch-settings] |
| ClickHouse | session | none | one connection for the unit | qsession.py keeps one HTTP connection alive for every pass |

## Sources

ClickHouse 26.10.12.13 (defaults read from the source at tag v26.10.12.13-stable)
- ch-settings: https://github.com/ClickHouse/ClickHouse/blob/v26.10.12.13-stable/src/Core/Settings.cpp
- ch-server-settings: https://github.com/ClickHouse/ClickHouse/blob/v26.10.12.13-stable/src/Core/ServerSettings.cpp
- ch-mergetree-settings: https://github.com/ClickHouse/ClickHouse/blob/v26.10.12.13-stable/src/Storages/MergeTree/MergeTreeSettings.cpp
- ch-src-cores: https://github.com/ClickHouse/ClickHouse/blob/v26.10.12.13-stable/src/Common/getNumberOfCPUCoresToUse.cpp (counts /sys/devices/system/cpu/online; a taskset mask is not seen)
- ch-qcc: https://clickhouse.com/docs/concepts/features/performance/caches/query-condition-cache
- ch-query-cache: https://clickhouse.com/docs/operations/query-cache
- ch-caches: https://clickhouse.com/docs/operations/caches (table data is read through the OS page cache; the uncompressed cache is off by default)
- ch-server-config: https://clickhouse.com/docs/operations/server-configuration-parameters/settings (listen_host, tcp_port 9000, http_port 8123, interserver_http_port)
- ch-tips: https://clickhouse.com/docs/operations/tips
- ch-tpch-kit: https://github.com/ClickHouse/ClickHouse/tree/v26.10.12.13-stable/tests/benchmarks/tpc-h and https://clickhouse.com/docs/getting-started/example-datasets/tpch
- ch-joins-blog: https://clickhouse.com/blog/clickhouse-fast-joins
- cb-readme: https://github.com/ClickHouse/ClickBench/blob/main/README.md (its rules forbid a result cache and allow caches of the source data)
- cb-install: https://github.com/ClickHouse/ClickBench/blob/main/clickhouse/install (async_load_databases, primary_key_lazy_load, columns_and_secondary_indices_sizes_lazy_calculation; the query condition cache is left at its default, on)
- cb-create: https://github.com/ClickHouse/ClickBench/blob/main/clickhouse/create.sql (fsync_after_insert = 1, issue 678)
