<p align="center">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="artwork/turborel-logo-white.svg">
      <img src="artwork/turborel-logo.svg" alt="turborel" width="360">
    </picture>
</p>

The benchmark suite of [Turborel](https://github.com/turborel/turborel),
the relational database written in Rust. It runs sysbench, HammerDB's
TPROC-C and TPROC-H, TPC-H's queries and ClickBench against Turborel and
the systems it is measured against, from one run plan, one system and
one measured unit at a time. Every system runs fully durable, and each
setting changed from its defaults is listed with its reason and source.

Each run writes its raw data, a manifest of every version, commit,
setting and check, aggregates and plots under `results/<run-id>/`, which
stays on the machine that ran it.

## Requirements

- Linux, with bash, Python 3.11 or later, gnuplot and sysstat.
- The systems a plan names, at the versions it names. `./bench install`
  prints the steps for each.
- The sysbench and HammerDB forks with the Turborel drivers, at the
  commits `deps.toml` pins.

## Quick start

```sh
./bench check runs/smoke/sysbench.toml    # the tools and versions the plan needs
./bench smoke sysbench                    # a tiny run, a few minutes
./bench run runs/sysbench.toml            # every case of a plan
./bench plot RUN_ID                       # the tables and plots of a run
```

`./bench run --dry-run PLAN` prints a plan's units in order and runs
none.

## Layout

| Path | What |
|---|---|
| `bench` | the runner, with `run`, `smoke`, `check`, `plot`, `settings`, `install` and `dep` |
| `systems/<name>/` | one adapter per system, its configs, install steps and the hooks of each benchmark it serves |
| `benchmarks/<name>/` | one directory per benchmark, its units, queries, result check and settings notes |
| `runs/` | the run plans, with `smoke/` for short tries and `baselines/` for one system alone |
| `lib/` | the shared steps, monitors, clean check, snapshots and checkpoint pacer, naming no system |
| `plot/` | extraction, aggregates, the rows comparison and the plots, for any number of systems |
| `hosts/` | the host collector, which never records a name, address or id |
| `deps.toml` | the pinned benchmark tools and datasets |
| `results/` | each run's results, ignored by git |

A plan names the benchmark, each system and its version, the base system
of the relative plots, and the benchmark's parameters. A system may be
reused from an earlier run of the same version, configuration,
parameters and host instead of being measured again.

The runner reads these variables, each with a default. TURBOREL_BIN and
TURBOREL_SRC give Turborel's programs and checkout, PG_BIN PostgreSQL's
programs, CLICKHOUSE the ClickHouse binary, SYSBENCH and SYSBENCH_SHARE
the sysbench fork, HAMMERDB the HammerDB fork's install and HAMMERDB_SRC
its checkout, and TCLSH the Tcl shell. BENCH_WORK holds data and
snapshots, BENCH_RESULTS the results, and HITS_TSV and HITS_SHA256 a
ClickBench download already made. TR_PORT, PG_PORT, CH_PORT and
CH_HTTP_PORT move the servers' ports. When BENCH_UNIT_WRAP is set, each
unit runs under that command, and BENCH_UNIT_NAME and BENCH_UNIT_CAP tell
it which unit and for how long.

In TPROC-H every system loads the same dbgen rows, and each set's
parameters come from the plan's `seed_base`, so every system runs the
same parameters set by set and a check unit proves it. Both drivers
return every row of each query, as neither carries TPC-H's row limits.

## Adding a system

A system is one directory, `systems/<name>/`, and adding one changes
nothing else. It holds `meta.toml` with its display name, colour, point
shape and the benchmarks it serves, and `adapter.sh` with its start,
stop, health, versions, ports, prewarm files, settings and SQL hooks.
Its configs go in `conf/`, its install steps in `install.sh`, its rows
of SETTINGS.md in `settings.toml` and `sources.md`, and in `bench/` one
file for each benchmark it serves with that benchmark's client hooks. A
text in its own dialect goes in `bench/<benchmark>/`, which is read
before the benchmark's own. A hook the system lacks fails its unit by
name.

## License

The suite is under the BSD-2-Clause Plus Patent License in
[LICENSE](LICENSE). Contributions are made under the
[Contributor License Agreement](CLA.md).
