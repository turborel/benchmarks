# Contributing to the benchmark suite

The suite's numbers are read as the measure of each system. A number
measured wrongly, or measured unfairly between systems, misleads everyone
who reads it. So a change is judged first on whether every system is
still measured alike and every failure is told, and then on what it adds.
The process follows the Linux kernel's, adapted to pull requests.

[Before you start](#before-you-start) · [Setting up](#setting-up) ·
[Making a change](#making-a-change) · [Committing a run](#committing-a-run) ·
[Adding a system](#adding-a-system) ·
[Commit messages](#commit-messages) · [Pull requests](#pull-requests) ·
[Reporting issues](#reporting-issues) · [Security](#security) ·
[License](#license)

---

## Before you start

Read [RULES.md](RULES.md) §3 (code), §4 (tests) and the decisions for
your area. Open an issue first for anything larger than a fix, such as a
new benchmark, a change to a decision in RULES.md, or a change to how a
system is set up or measured.

## Setting up

```
git config core.hooksPath .githooks                   # the hooks, once per clone
python3 -m unittest discover -s tests -p 'test_*.py'  # the tests
./bench check runs/smoke/sysbench.toml                # the tools and versions a plan needs
./bench smoke sysbench                                # a tiny run of one benchmark
```

CI runs shellcheck and `bash -n` on every script, compiles every Python
file, runs the tests, the host collector's redaction test among them,
checks that no committed result names a machine, and dry-runs every
plan. No server runs in CI, so a change to a unit, an
adapter or a benchmark is also run through its smoke plan on a machine
of your own (R-TEST-3). A change to an install step is proved from a bare
Ubuntu by `tests/install/prove.sh DIR`, which needs neither root nor a
container runtime.

## Making a change

Keep one logical change per commit. Move code in one commit and change it
in another. Don't mix a reformat with a change of behaviour.

A change to how a system is configured gives, beside each setting, its
default, the reason and its source (D9). A change to a measured step says
in its commit message what each system sees change, and why the systems
are still measured alike.

Measured numbers go into the repository only as a run's own files under
`results/`, never into a document, a script or a commit message, and
nothing names the machine a run ran on (R-DOC-3, R-SAFE).

## Committing a run

A run's results are committed so that anyone can read and reproduce
them, all of `results/<run-id>/` but its logs, which git ignores
(RULES.md D7, R-SAFE-4). The runner gzips each file over 10 MB and
checks the run for anything that names the machine when it ends. Run
the check again where the commit is made, with the names of the
machines that ran it in `BENCH_HOST_NAMES`, and stage the run by its
path.

```
BENCH_HOST_NAMES="NAME ..." python3 lib/publish.py check results/RUN_ID
git add -- results/RUN_ID
```

The host is told by its provider, model or instance type, region and
hardware alone. A file GitHub refuses even gzipped, over 100 MiB, is
tracked with Git LFS, by `git lfs track PATH` in a commit of its own
before the run's.

## Adding a system

A new system is one new directory, `systems/<name>/`, and nothing else
(D1). README.md says what the adapter holds. The pull request says which
benchmarks it serves, and shows each one's smoke plan run.

## Commit messages

The form is Linux's.

```
area: summary in the imperative, at most 75 characters

The problem, what goes wrong or is missing, and who it affects. A
wrong number or an unfair measurement is said first.

Why this change, and how it solves the problem. Mention the choices
made and the alternatives rejected, and the rules applied (RULES.md D3,
R-ERR-1).

Fixes: 54a4f0239f2e ("lib: stop the monitors when the client is killed")
Closes: <link to the issue>
```

The subject is `area: summary`, at most 75 characters, in the imperative,
with no full stop. The body is wrapped at 75 columns and written for
someone reading `git log` years later.

| Area | Covers |
|---|---|
| `runner` | the bench entry point, plans, units and the run manifest |
| `systems` | an adapter in `systems/` |
| `benchmarks` | a benchmark in `benchmarks/` |
| `lib` | the shared helpers in `lib/` |
| `plot` | extraction, aggregates and plots |
| `hosts` | the host collector |
| `runs` | the run plans |
| `deps` | `deps.toml` |
| `results` | a run's results under `results/` |
| `doc` | README.md, RULES.md, VERSIONING.md, SECURITY.md, AGENTS.md, CLAUDE.md, this file |
| `ci` | `.github/` and `.githooks/` |
| `treewide` | a mechanical change across many areas |

No commit or pull request carries AI or agent attribution, no
`Co-authored-by:` of an agent, no "Generated with" line and no
`Signed-off-by:`. Whoever submits a change answers for it. Commit with a
plain `git commit -m`, and stage by an explicit list of paths,
`git add -- <path> ...`, never `git add -A` or `git add .`.

## Pull requests

A pull request is a patch series, and its description is the cover
letter, which the template lays out. Base it on `main`. Revise it with
new commits, and say in a comment what changed since the last version.
The first pull request from a contributor asks them to sign the
[Contributor License Agreement](CLA.md) by a comment, which the CLA check
explains.

## Reporting issues

Use the issue forms, **Bug**, **Measurement** or **Feature**. Give the
suite's commit, the plan and the systems' versions. Name no machine and
give no address, serial or secret.

## Security

Don't open a public issue for a vulnerability. Report it privately, as
[SECURITY.md](SECURITY.md) says.

## License

The suite is under the BSD-2-Clause Plus Patent License in
[LICENSE](LICENSE), and a contribution is made under that license.
The sysbench and HammerDB forks it runs are separate projects under
their own licenses, fetched at their pinned commits and never copied
into this repository.
