# Benchmark suite rules

How the suite is designed, written and verified. Every change follows
these rules. CI checks those a tool can check, and review checks the
rest.

Rules (R-…) say how code and tests are written. **shall** is mandatory,
and a departure needs a decision recorded here (§6). **should** is
expected, and a reviewer may accept a reasoned exception.

Decisions (D1…) record how the suite is built and why. Change one only by
changing this file in a reviewed commit. Cite both by ID in code, tests,
reviews and commit messages, as in `RULES.md D1` or `R-ERR-1`.

[1 Decisions](#1-decisions) · [2 Layout](#2-project-layout) ·
[3 Code](#3-code-rules) · [4 Tests](#4-test-rules) ·
[5 Process](#5-process-and-tools) · [6 The decisions](#6-the-decisions)

---

## 1. Decisions

Each is told in full in [§6](#6-the-decisions).

| # | Decision |
|---|---|
| D1 | One adapter per system, and shared code names no system |
| D2 | Versions are parameters of the plan |
| D3 | Every failure fails its unit loudly |
| D4 | One system and one unit at a time, strictly in sequence |
| D5 | Benchmark tools and datasets pinned in deps.toml |
| D6 | One plot spec, generic over systems |
| D7 | Results are committed, and name no machine |
| D8 | Bash and Python's standard library alone |
| D9 | Every system fully durable, every setting with its reason |
| D10 | A query's time ends when its last row is received |
| D11 | Runs stand together only when they measured alike |

---

## 2. Project layout

| Path | What |
|---|---|
| `bench` | the entry point, a Python program (D8) |
| `systems/<name>/` | one adapter per system (D1) |
| `benchmarks/<name>/` | one directory per benchmark, its workload, queries, check and extract step, and a directory per driver |
| `runs/` | the run plans, one TOML file each |
| `lib/` | the shared helpers the units use, which name no system |
| `plot/` | extraction, aggregates and plots (D6) |
| `hosts/` | the host collector, which writes where a run ran into its manifest (D7) |
| `deps.toml` | the pinned benchmark tools and datasets (D5) |
| `results/` | each run's results, committed but for its logs (D7) |
| `tests/` | the suite's own tests |
| `.github/` | CI, issue forms, the pull request template, labels, Dependabot |
| `.githooks/` | the hooks, installed by `git config core.hooksPath .githooks` |

---

## 3. Code rules

### R-STYLE: formatting and idiom

| ID | Rule | Checked by |
|---|---|---|
| R-STYLE-1 | A bash script **shall** pass `bash -n` and shellcheck, and begin `set -euo pipefail` unless it says why not. | CI |
| R-STYLE-2 | Python **shall** run on 3.11 or later with the standard library alone, and compile cleanly. The figures alone also use matplotlib 3.5 or later (D8). | CI |
| R-STYLE-3 | A script **shall** say how it is called in its opening comment, and print that when called wrongly. | review |

### R-SIZE: short functions and files

| ID | Rule | Checked by |
|---|---|---|
| R-SIZE-1 | A function **should** have at most 50 lines, a file at most 600, and a line at most 140 characters. | review |

### R-DOC: comments and documentation

| ID | Rule | Checked by |
|---|---|---|
| R-DOC-1 | Comments **shall** say why, the behaviour kept, the source of a setting, the failure guarded against. | review |
| R-DOC-2 | Prose in comments, documents and generated tables **shall** be plain, with no colon or em dash in running prose and no bold lead-in. Turborel is written capitalized in prose, and lowercase only for code, programs and paths. | review |
| R-DOC-3 | Text **shall** speak of the suite and its runs. It names no machine, host or address, and gives no measured number. A run's numbers live in its own files under `results/` alone (D7). | review |
| R-DOC-4 | No version of a system is written into a script or a document. The plan gives it, and the adapter maps it (D2). | review |

### R-ERR: failures

| ID | Rule | Checked by |
|---|---|---|
| R-ERR-1 | Every failure, error, timeout, partial run or run-count mismatch **shall** fail its unit, and the aggregate, with a message naming its cause (D3). | tests; review |
| R-ERR-2 | Nothing **shall** be silently skipped, counted, set to NaN or reordered. | review |
| R-ERR-3 | A unit **shall** leave the machine as it found it, every server and side client stopped, however it ends. | the clean check; review |

### R-SAFE: what a result holds

| ID | Rule | Checked by |
|---|---|---|
| R-SAFE-1 | No result, manifest, log kept with a run, plot or table **shall** hold a host name, an IP or MAC address, a machine or instance id, an account or project id, a serial number, a UUID or a secret. | the redaction test; review |
| R-SAFE-2 | The kernel command line **shall** be recorded without its root, boot image or any UUID. | the redaction test |
| R-SAFE-3 | A downloaded dataset **shall** be checked by its pinned row count and checksum before it is loaded. | review |
| R-SAFE-4 | A run's results **shall** be committed under `results/<run-id>/`, all but its logs (`logs/` and `units.log`). The host **shall** be told by its provider, its model or instance type, its region where known and its full hardware, CPU, cores, memory, disks, kernel and OS, and never by an IPv4 or IPv6 address, a host name, a machine id, a user name or a credential. | lib/publish.py, after each run, in CI and in the pre-commit hook; review |

---

## 4. Test rules

| ID | Rule | Checked by |
|---|---|---|
| R-TEST-1 | The suite's own logic, plans, unit sequences, extraction, aggregates and the host collector, **shall** be tested without a server, in `tests/`. | CI |
| R-TEST-2 | Every plan in `runs/` **shall** pass `./bench run --dry-run`. | CI |
| R-TEST-3 | A change to a unit, an adapter or a benchmark **shall** be run through its smoke plan on a machine with the systems installed, and the pull request **shall** say so. | review |
| R-TEST-4 | A fixed defect **shall** get a test that fails without the fix, where it can be tested without a server. | review |

---

## 5. Process and tools

| ID | Rule | Checked by |
|---|---|---|
| R-PROC-1 | CI's checks **shall** pass before a change is merged. The pre-commit hook runs the quick ones. | pre-commit hook; CI |
| R-PROC-2 | Commits **should** be small and single-purpose, in CONTRIBUTING.md's form. | review |
| R-PROC-3 | CI's actions **shall** be pinned by their full commit SHA, with the version in a comment. | review |
| R-PROC-4 | No commit **shall** carry AI or agent attribution or a machine's name or address, and no commit message **shall** hold a measured number. | commit-msg and pre-push hooks; lib/publish.py; review |

The review checklist

- shared code names no system, and versions stay parameters (D1, D2);
- every failure fails its unit loudly (R-ERR);
- no host data or secret can reach a result (R-SAFE);
- comments say why, in plain prose (R-DOC);
- README.md, RULES.md and VERSIONING.md updated where they change.

---

## 6. The decisions

#### D1. One adapter per system, and shared code names no system

Each system is one directory, `systems/<name>/`. It holds the system's
install steps, its config files, start, stop and health, which of its
files a prewarm reads, its durability proof query, and its client hooks
for each benchmark it serves, with its display name, colour and point
shape for the plots. The runner, the helpers, the benchmarks and the
plots reach a system only through its adapter. So adding a system means
adding its directory and nothing else, and a benchmark's query text in a
system's own dialect may live in that directory too.

#### D2. Versions are parameters of the plan

A run plan names each system's version. A plan keys each system by a
label, the system's own name in the short forms, or any label with the
system named in its entry, so one plan may measure two versions or two
builds of one system. The label names the system's data, snapshots,
results, legends and checks, and each label of a system with another
version or commit runs its own install, which the adapter's path
variables give for that label alone. The adapter maps a version to
what it installs, a package pin, a release archive or a source tag, and
`./bench check` refuses a plan whose installed versions differ, and a
unit fails when its running server reports another version. A config
written for one release says so in its own comments, never in a script.

#### D3. Every failure fails its unit loudly

A unit judges itself by its own output, its result line, its query
count, its consistency check, and fails with the cause named. The
aggregate fails on a failed unit or unequal run counts. A run stops at
its first failed unit. Error rates and checkpoint counts are recorded,
never hidden.

#### D4. One system and one unit at a time, strictly in sequence

A unit is one measured step with its own server start. Each runs in its
own session with `setsid`, with the clean check before and after it, so
nothing a unit leaves can skew the next. When `BENCH_UNIT_WRAP` is set,
each unit runs under that command, so a machine's own tooling can wrap a
unit without the suite naming it.

#### D5. Benchmark tools and datasets pinned in deps.toml

The sysbench and HammerDB forks are pinned by full commit, and the
datasets by their row counts and checksums. A run records the commit of
each tool it ran. A pin is raised in a commit of its own.

The forks add Turborel drivers only and never change the other systems'
drivers, so a result measured with the upstream tool stands. The single
exception is the seed and log hook in HammerDB's PostgreSQL TPROC-H
driver (HAMMERDB_SET_SEED and HAMMERDB_QUERY_LOG). It sits outside the
timed region and changes no SQL and no timing, so that every system gets
the same parameters in the same set.

What the sysbench fork changes beside its Turborel driver is this, and
none of it changes the SQL the pgsql driver sends.
- `src/db_driver.c` and `src/db_driver.h` register the Turborel driver
  when it is built, as each driver is registered.
- `src/lua/oltp_common.lua` quotes the pad column and makes the user's
  schema for Turborel alone, drops a table only when it exists there, and
  writes the same `pad` and `DEFAULT '0'` for every other driver.
- `src/lua/oltp_insert.lua` takes the auto_inc insert for Turborel as it
  does for pgsql, with the same column list.
- `src/lua/select_random_points.lua` names the pad column the same way.
The Turborel driver runs a transaction again on the failures the pgsql
driver takes again and on no others. These are a conflict (SQLSTATE
TB911, the counterpart of 40P01 and 40001), a serialization failure
(40001), and of the integrity failures (23000) only a broken PRIMARY KEY
or UNIQUE constraint, which the message names, as pgsql takes 23505
alone.

Every version a run records is read from the running thing, never taken
from the plan. Each adapter's `sys_versions` gives its server's, and a
server that runs another version than the plan names fails its unit.
Each plot and report carries a one-line version label beside the host
label.

#### D6. One plot spec, generic over systems

Every plot follows the plot spec, in one matplotlib style
(plot/figstyle.py), that of a technical report. Each panel is a full box
with ticks in on all four sides, minor ticks and a fine dotted grid, in
Liberation Sans, and its axis titles give units in brackets. Plots and
aggregates take any number of systems. Each figure answers one question,
which a caption file beside it states in a sentence or two with what the
figure shows, and the image has no title. Each panel says which way is
better above its top left corner. A relative figure divides by the base
system the plan names, drawn as the dashed line at 1.00 on a log axis,
and higher is better for the other systems, which the figure says on
each side of the line. Every bar or point is the median of the runs,
with the spread from min to max when there is one. A legend stands in a
frame inside the panel, in room its axis keeps free of data, or above
the panels, and never over the data or over other words, which the
figures check before they are saved. Every figure reads in grey, as the
base system's line is dashed and the others solid, and groups of bars
are hatched apart as well as tinted. An axis spans the data, a log axis
its own decades, and a linear one starts at 0 for a count or a share. A
server measure that stays at zero is left out and its caption says so.
Each system keeps its colour in every figure, a light one as a dark core
line in a band of its colour and its bars edged in dark, and the
server's measures of one system take colours that readers with a common
colour blindness tell apart.

Versions of one system in one plot read apart in colour and in grey
(plot/ramp.py). The newest, by its version number, keeps the system's
own colour, point shape and solid line, the base system's line dashed.
Each older version steps away in OKLab lightness, lighter for a dark
colour and darker for a light one (relative luminance under or over
0.179), with a small hue turn a step from three versions on, and takes a
point shape no other system in the plot has and a dash pattern of its
own. Two shades of one system are at least 0.08 apart in OKLab, four
just noticeable differences, and every shade is at least 0.12 from each
other system's colour. A shade under 3:1 against white takes the dark
outline a light colour gets, and the tints of the grouped bars are made
from each version's shade. A ramp that cannot keep these fails the
plots.

#### D7. Results are committed, and name no machine

A run's results go to `results/<run-id>/`, and are committed there, so
that each published number can be read beside everything that made it
and measured again. The unit logs (`logs/` and `units.log`) hold the
tools' output as it came and stay out of git. A finished run gzips each
of its files over 10 MB as NAME.gz, since its rows and monitor logs
shrink several times so and a clone stays small, while the small files
stay plain to read. gzip is what Python's standard library reads back
(D8), and the suite reads a packed file back wherever it copies or plots
a run (lib/publish.py). GitHub refuses a file over 100 MiB, so a file
still over it gzipped goes to Git LFS. After each run, in CI and in the
pre-commit hook, lib/publish.py fails on any file of the results that
holds an IPv4 or IPv6 address other than loopback, a MAC address, a
UUID, the machine's host name or a path under /root or /home. The plan's
`[host]` gives CPU sets, the data disk and at most a label, never a
machine's name or address. The TPC-C and TPC-H results are said to
derive from the TPC's specifications, not audited and not comparable with
published TPC results, in the README and in every run's SETTINGS.md and
manifest. HammerDB's TPROC-C and TPROC-H names describe its drivers only. Its
manifest records the versions, commits, hardware, effective settings,
checkpoint counts, error counts and durability proof, and a one-line host
label for reports. It never records a host name, an address or an id
(R-SAFE). A run may reuse an earlier run's results for a system at the
same version and configuration, matched by the config hash in its
manifest, and finished runs may be compared side by side, both under the
rule of D11.

#### D8. Bash and Python's standard library alone

Units and helpers are bash, close to the tools they drive. The runner,
extraction, aggregates and the host collector are Python 3.11 or later,
with its standard library and `tomllib` alone. The figures alone are
drawn with matplotlib (plot/figures.py), the one library beyond the
standard one, in the Liberation Sans font (fonts-liberation), and fail
rather than fall back to another face when it is missing. The suite
installs nothing into a system it measures.

#### D9. Every system fully durable, every setting with its reason

Every system syncs each commit, insert or merge before acknowledging it.
Each setting changed from a system's default gives the default, the
reason and its source beside it, in the adapter's config. A run writes
`SETTINGS.md` from the configs it ran, with the connection and session
settings beside them.

#### D10. A query's time ends when its last row is received

Each system's time for a query runs from sending it to the receipt of
the last byte of its reply, before any client turns rows into values.
The suite's runners keep the reply as the server sent it and decode it
after the clock stops (systems/turborel/qsession.tcl,
systems/clickhouse/qsession.py). HammerDB's drivers time by their own
clocks, which the forks leave as upstream has them. Upstream's PostgreSQL
TPROC-H driver turns each row into Tcl values inside its timer, and the
Turborel driver does the same with its rows, so the two are alike there.
In its Q15 the PostgreSQL driver stops the clock inside the callback of
each row, so a Q15 that returns no rows reports the time of the query
before it. The driver stays as upstream has it, but for the fork's patch
that seeds each set and logs its texts. After each timed set its logged
texts run again untimed (benchmarks/tpch/hammerdb/unit.sh), and the rows
check fails a set whose rerun rows differ between the systems. That
catches a Q15 text that returns no rows when run again. It does not
prove the rows of the timed execution itself, which the driver does not
keep.

The suite's own runners keep the timed rows, and the rows check compares
them. A query with a LIMIT and no ORDER BY, such as ClickBench's q17, may
return any rows of that count, so its timed rows are checked only by
their count, their status and their number of columns. Its answer is
checked by the untimed pass that adds ORDER BY every output column
(lib/sqlscan.py), whose rows must match exactly.

#### D11. Runs stand together only when they measured alike

A system reused from an earlier run, and the runs `./bench compare` puts
side by side, stand together only when they measured alike. One check
serves both (lib/comparable.py). The runs ran the same benchmark with the
same parameters, on the same host label and CPU sets, with the same
sysbench, HammerDB and dbgen commits and the same data checksums, and
the run finished. A reused system also has the plan's version, commit and
config hash.

The suite's commit may differ, but its measured files may not. They are
the files that decide what a unit does, and no others (lib/fingerprint.py).
- `lib/`, every helper a unit runs, but for `settings_md.py`, which
  writes SETTINGS.md, `fingerprint.py` and `comparable.py`, which
  make this check, and `publish.py`, which packs and checks the files a
  run commits.
- `benchmarks/<name>/` of the benchmark, its workload, steps, queries,
  texts and checks, but for `settings.toml`, the sources, the rows
  check's `expected.txt`, which each comparison reads again, and the
  directories of its other drivers.
- `systems/<name>/` of each system checked, its adapter, configs,
  install steps, clients and its hooks and texts of the benchmark, but
  for `meta.toml`, `settings.toml` and `sources.md`, which only the plots
  and SETTINGS.md read, and its hooks and texts of other benchmarks and
  drivers. The configs of every benchmark count, as the suite cannot tell
  which a hook reads without running it.
- the tables of `deps.toml` the benchmark uses.

The runner, the plots, the host collector, the documents, the plans and
the tests are not among them, so a change to those leaves earlier runs
reusable and comparable. The runner's share of a unit is its argument
list and caps, which the workload gives, and the checks it makes again
for each reuse and comparison. Each run records a fingerprint of its
measured files in its manifest, one hash for the shared files and one
for each system. Two fingerprints made by the same rule are compared by
their hashes. A manifest from before fingerprints is checked by the
measured files git finds changed between the two commits, and refused
when this checkout lacks either commit. A run whose suite had changes
beside its commit is never reused or compared, and no system is reused
while this checkout has changes, as no commit says what was measured.
