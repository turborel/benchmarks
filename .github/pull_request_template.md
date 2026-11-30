<!--
This description is the series' cover letter (CONTRIBUTING.md, Pull
requests). Each commit message still stands alone, in Linux's form.
Base the series on main, keep it rebased, and on revising say what
changed in a comment, not here.
-->

## What and why

<!-- The problem and its impact, then the approach and the choices made.
Link the issue with "Closes #N". -->

## The series

<!-- One line per commit, in order, saying what it does. -->

1.

## Testing

<!-- What was run. The checks of CI, and for a change to a unit, an
adapter or a benchmark, the smoke plans run on a machine of your own
(`./bench smoke BENCHMARK`) and what they showed. Name no machine and
give no address here. -->

- [ ] CI's checks pass (`.github/workflows/verify.yml`)

## Fairness

<!-- What a run of each system sees change, and whether the systems are
still measured alike. "none" if nothing changes. -->

## Checklist (RULES.md §5)

- [ ] One logical change per commit
- [ ] Shared code names no system, and versions stay parameters (D1, D2)
- [ ] Every failure fails its unit loudly, nothing skipped (D3)
- [ ] No host name, address, serial or secret can reach a result (R-SAFE)
- [ ] README.md, RULES.md and VERSIONING.md updated where they change
