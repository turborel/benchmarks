# Guide for coding agents

How to work on the benchmark suite as a coding agent, with any tool. If
this file disagrees with [RULES.md](RULES.md) or
[CONTRIBUTING.md](CONTRIBUTING.md), follow those.

The suite runs the benchmarks of Turborel, a relational database system,
and of the systems it is measured against, under one runner, with one
adapter per system. See [README.md](README.md).

## Before you change anything

Read RULES.md §3 (code), §4 (tests) and the decisions for your area.
Read CONTRIBUTING.md for how a change is made.

## Build and check

The suite has no build. Every change must pass CI's checks, which the
pre-commit hook runs in part.

```
git config core.hooksPath .githooks                   # the hooks, once per clone
python3 -m unittest discover -s tests -p 'test_*.py'  # the tests
./bench run --dry-run runs/sysbench.toml              # a plan's units, in order
./bench smoke sysbench                                # a tiny run, with the systems installed
```

## Where things are

| Path | What |
|---|---|
| `bench` | the entry point |
| `systems/<name>/` | one adapter per system (D1) |
| `benchmarks/<name>/` | one directory per benchmark |
| `runs/` | the run plans |
| `lib/` | the shared helpers |
| `plot/` | extraction, aggregates and plots |
| `hosts/` | the host collector |
| `deps.toml` | the pinned tools and datasets |
| `results/` | each run's results, committed but for its logs |

## Rules that are broken most often

- Shared code names no system. A behaviour of one system goes in its
  adapter (D1).
- No version is written into a script or a document. The plan gives it
  (D2).
- Every failure fails its unit with its cause named. Nothing is skipped
  or guessed (D3).
- Nothing a run records names the machine. No host name, address, id,
  serial or secret, and the kernel command line without root, boot image
  or UUID (R-SAFE). The host is told by its provider, model or instance
  type, region and hardware alone (R-SAFE-4).
- Prose is plain. No colon or em dash in running prose, no bold lead-in.
  Write Turborel, capitalized, in prose. Text speaks of the suite and its
  runs, and gives no measured number (R-DOC).
- A unit leaves nothing running behind it (R-ERR-3).

## Commits

- Commit only when the maintainer asks, and never push without approval.
- Commit with a plain `git commit -m`, in CONTRIBUTING.md's form, with
  one logical change per commit.
- Add no AI or agent attribution to a commit, a pull request or a file.
  That means no `Co-Authored-By` for an agent, no "Generated with" and no
  `Signed-off-by`. The commit-msg and pre-push hooks refuse them. Never
  bypass a hook.
- Stage with an explicit path list, `git add -- <path> ...`. Never use
  `git add -A` or `git add .` on the whole tree.
- Never use `git stash`, a rebase or a force-push.
- A run's results are committed, all of `results/<run-id>/` but its
  logs, which git ignores. Stage them by their run's path once
  `python3 lib/publish.py check results/<run-id>` finds nothing
  (R-SAFE-4). Never stage `work/`, a smoke run or scratch files.
