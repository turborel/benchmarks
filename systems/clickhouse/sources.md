ClickHouse {version} (defaults read from the source at tag v{version}-stable)
- ch-settings: https://github.com/ClickHouse/ClickHouse/blob/v{version}-stable/src/Core/Settings.cpp
- ch-server-settings: https://github.com/ClickHouse/ClickHouse/blob/v{version}-stable/src/Core/ServerSettings.cpp
- ch-mergetree-settings: https://github.com/ClickHouse/ClickHouse/blob/v{version}-stable/src/Storages/MergeTree/MergeTreeSettings.cpp
- ch-src-cores: https://github.com/ClickHouse/ClickHouse/blob/v{version}-stable/src/Common/getNumberOfCPUCoresToUse.cpp (counts /sys/devices/system/cpu/online; a taskset mask is not seen)
- ch-qcc: https://clickhouse.com/docs/concepts/features/performance/caches/query-condition-cache
- ch-query-cache: https://clickhouse.com/docs/operations/query-cache
- ch-caches: https://clickhouse.com/docs/operations/caches (table data is read through the OS page cache; the uncompressed cache is off by default)
- ch-server-config: https://clickhouse.com/docs/operations/server-configuration-parameters/settings (listen_host, tcp_port 9000, http_port 8123, interserver_http_port)
- ch-tips: https://clickhouse.com/docs/operations/tips
- ch-tpch-kit: https://github.com/ClickHouse/ClickHouse/tree/v{version}-stable/tests/benchmarks/tpc-h and https://clickhouse.com/docs/getting-started/example-datasets/tpch
- ch-joins-blog: https://clickhouse.com/blog/clickhouse-fast-joins
- cb-readme: https://github.com/ClickHouse/ClickBench/blob/main/README.md (its rules forbid a result cache and allow caches of the source data)
- cb-install: https://github.com/ClickHouse/ClickBench/blob/main/clickhouse/install (async_load_databases, primary_key_lazy_load, columns_and_secondary_indices_sizes_lazy_calculation; the query condition cache is left at its default, on)
- cb-create: https://github.com/ClickHouse/ClickBench/blob/main/clickhouse/create.sql (fsync_after_insert = 1, issue 678)

