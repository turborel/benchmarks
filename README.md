<p align="center">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="artwork/turborel-logo-white.svg">
      <img src="artwork/turborel-logo.svg" alt="turborel" width="360">
    </picture>
</p>

The benchmark suite of [Turborel](https://github.com/turborel/turborel),
the relational database written in Rust. It runs four benchmarks,
sysbench, TPC-C, TPC-H and ClickBench, against Turborel and the systems
it is measured against, from one run plan, one system and one measured
unit at a time. Every system runs fully durable, and each
setting changed from its defaults is listed with its reason and source.

Each run writes its raw data, a manifest of every version, commit,
setting and check, aggregates and plots under `results/<run-id>/`, and
is committed there, but for its logs, so that its numbers can be read
and measured again. Its large files are gzipped, and nothing in it names
the machine beyond its provider and hardware.

## Requirements

- Linux, with bash, Python 3.11 or later with matplotlib, the Liberation Sans font, and sysstat. On Ubuntu
  `sudo DEBIAN_FRONTEND=noninteractive apt-get install -y git build-essential python3 python3-matplotlib fonts-liberation sysstat bc tcl procps iproute2 util-linux curl`
  installs every tool the runner checks for, and `export TCLSH=/usr/bin/tclsh8.6` names the Tcl shell.
- The systems a plan names, at the versions it names. `./bench install`
  prints the steps for each.
- The sysbench and HammerDB forks with the Turborel drivers, at the
  commits `deps.toml` pins.
- PostgreSQL and ClickHouse run as their own postgres and clickhouse
  users, so every directory above the work directory (BENCH_WORK) must
  let those users pass, for example by chmod o+x, and the work directory
  is made on a disk they can write.

## Quick start

```sh
./bench check runs/smoke/sysbench.toml    # the tools and versions the plan needs
./bench smoke sysbench                    # a tiny run, a few minutes
./bench run runs/sysbench.toml            # every case of a plan
./bench plot RUN_ID                       # the tables and plots of a run
```

`./bench run --dry-run PLAN` prints a plan's units in order and runs
none.

## Plots

`./bench plot RUN_ID` makes the tables and figures of a finished run
again from its committed raw results, under `results/<run-id>/plots/`,
one directory for each case. A run makes them itself when it ends. For
each case it extracts the raw files to `data/`, gathers the tables in
`agg/` and draws each figure as NAME.png and NAME.svg, with its caption
in NAME.caption.txt, ready for an article. The relative figure comes
first when the run measured a system beside its base, then each system's
own figures. `plot/plot.sh` runs the same steps on one case, and its
header gives the options.

```sh
./bench plot tpcc-postgresql-20261130T170928Z
plot/plot.sh olap RAW OUT --systems "turborel clickhouse" --base clickhouse --desc "TPC-H SF10" --case sf10
```

The figures need python3 with matplotlib 3.5 or later and the Liberation
Sans font, the `python3-matplotlib` and `fonts-liberation` packages on
Ubuntu. Without the font the plot step and `./bench check` fail. Their look is
in `plot/figstyle.py` and the figures themselves in `plot/figures.py`.

## Layout

| Path | What |
|---|---|
| `bench` | the runner, with `run`, `smoke`, `check`, `plot`, `compare`, `settings`, `install` and `dep` |
| `systems/<name>/` | one adapter per system, its configs, install steps and the hooks of each benchmark it serves |
| `benchmarks/<name>/` | one directory per benchmark, its shared steps, queries and settings notes, and a directory per driver |
| `runs/` | the run plans, with `smoke/` for short tries and `baselines/` for one system alone |
| `lib/` | the shared steps, monitors, clean check, snapshots and checkpoint pacer, naming no system |
| `plot/` | extraction, aggregates, the rows comparison and the plots, for any number of systems |
| `hosts/` | the host collector, which never records a name, address or id |
| `deps.toml` | the pinned benchmark tools and datasets |
| `results/` | each run's results, committed but for its logs |

A plan names the benchmark and its driver, each system and its version,
the base system of the relative plots, the machine in `[host]`, and the
benchmark's parameters. `[host]` gives the server's CPU set, the
clients' CPU set and the data disk's mount, each found on the machine
when empty, and may give a `label` for the host label. It names no
machine and no address. Each version is checked against what the running
server reports, and a unit whose server runs another fails the run. A system may be
reused from an earlier run of the same version, configuration,
parameters and host instead of being measured again, when the suite's
files that decide what a run measures are unchanged since (RULES.md D11).

`[systems]` keys each system by a label. `turborel = "0.1.0"` and
`turborel = {version = "0.1.0", commit = "..."}` label the system by its
own name, and `"turborel-0.2.0" = {system = "turborel", version = "0.2.0"}`
names the system beside a label of its own, so one plan may measure two
versions of one system. `base` and `[reuse]` name labels, and every result,
legend and check of a system goes by its label. Each label of a system
with another version or commit needs its own programs, which the
system's variables below give for that label when they end in the label
in capitals, its other characters as underscores, as
TURBOREL_BIN_TURBOREL_0_2_0 for the label turborel-0.2.0.
`runs/compare/sysbench-turborel-versions.toml` is such a plan.

The runner reads these variables, each with a default. TURBOREL_BIN and
TURBOREL_SRC give Turborel's programs and checkout, PG_BIN PostgreSQL's
programs, CLICKHOUSE the ClickHouse binary, SYSBENCH and SYSBENCH_SHARE
the sysbench fork, HAMMERDB the HammerDB fork's install and HAMMERDB_SRC
its checkout, and TCLSH the Tcl shell. BENCH_WORK holds data and
snapshots, BENCH_RESULTS the results, and HITS_TSV a ClickBench download
already made, which must match the pin in deps.toml. TR_PORT, PG_PORT, CH_PORT and
CH_HTTP_PORT move the servers' ports. When BENCH_UNIT_WRAP is set, each
unit runs under that command, and BENCH_UNIT_NAME and BENCH_UNIT_CAP tell
it which unit and for how long.

TPC-C runs through HammerDB's TPROC-C driver, `driver = "hammerdb"`, the
only one so far. TPC-H has two drivers. With `driver = "native"` the
suite's own runner takes the standard texts in one persistent session.
With `driver = "hammerdb"` HammerDB's TPROC-H driver runs its own texts
on HammerDB's schema. Both load the same dbgen rows, made once per scale
factor with their checksum. With the hammerdb driver each set's
parameters come from the plan's `seed_base`, so every system runs the
same parameters set by set and a check unit proves it, and neither
system's driver carries TPC-H's row limits, so both return every row.

Each system's schema keeps the columns and constraints of the benchmark
and uses that system's types. In ClickBench the five columns of 64-bit ids
and hashes are NUMERIC(19) on Turborel, whose BIGINT is NUMERIC(18, 0) by
design, and Int64 on ClickHouse. Each run's SETTINGS.md says so.

A query's time runs from sending it to the receipt of its last row,
before the client decodes any row, for every system alike in the suite's own
runners, while HammerDB's drivers keep their own clocks (RULES.md D10).

The TPC-C and TPC-H results derive from the TPC-C and TPC-H
specifications. They are not audited and are not comparable with
published TPC results. Each run's SETTINGS.md and manifest say so.

## Comparing runs

`./bench compare RUN_A RUN_B` puts two or more finished runs side by side
in a results directory of their own, `--id` naming it, with the plots and
tables a run makes and a manifest naming the run and label each system
comes from. A system that one run reused from another shows once. A label
that two runs share takes its version after it, or its run's id when the
versions are the same too. `--base` names the base of the relative plots,
a run for that run's own base or a label as the comparison shows it, and
the first run's base by default. The rows check runs again over the
comparison.

The versions of one system read apart in every plot, in colour and in
grey. The newest version keeps the system's own colour, point and solid
line, and each older one takes a lighter or darker shade of it, its own
point and its own dash, and the legends name each version (RULES.md D6).

Runs are compared only when they measured alike, by the check a reuse
makes (RULES.md D11). Each must have finished, and all must have run the
same benchmark with the same parameters, on the same host label and CPU
sets, with the same tool commits and data checksums, from suites whose
measured files are the same. Runs that differ are refused with the
reason.

```sh
./bench compare sysbench-20261201T000000Z sysbench-20261215T000000Z --base turborel-0.1.0 --id sysbench-0.1-0.2
```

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
