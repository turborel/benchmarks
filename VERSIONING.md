# Versioning

How the suite's commits are named for a Turborel release, and how its
formats change.

[Releases](#releases) · [Formats](#formats) · [Pins](#pins)

---

## Releases

The suite has no version scheme of its own. A commit that measured a
Turborel release is tagged with that release's own tag, the same name
with the same `v` prefix, as `v0.1.0`, so the plans, adapters and configs
that measured it can be found again. A run records the suite's commit in
its manifest, so a result names the exact code that made it.

The systems' versions are not the suite's. Each plan names the version
of each system it runs, and the adapter maps it to what it installs
(RULES.md D2).

## Formats

Three formats are read by more than the code that writes them. They are
the run plan in `runs/`, the run manifest in `results/<run-id>/`, and the
adapter interface, the hooks a system's directory gives. Each is at
version 1. Until Turborel 1.0.0 each changes in place and stays 1, and a
change says in its commit message what an earlier plan, result or
adapter must change to match.

A result kept from an earlier run is reused only by a run whose system
version and config hash match it, and whose suite's measured files are
the same (RULES.md D7, D11). A format change that alters what a run
measures changes those files, and so ends the reuse.

## Pins

The benchmark tools and datasets are pinned in `deps.toml` by full
commit, row count and checksum (RULES.md D5). Raising a pin is a commit
of its own, and the next run's manifest records the new commit.
