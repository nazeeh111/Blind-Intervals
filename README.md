# Blind Intervals

**What cumulative methane mass is still possible between observations?**
This study gives sharp bounds, constructs the histories that attain them,
and chooses the next visit when retrievals can fail. It uses archived
controlled releases and simulations only.

[Read the paper](output/pdf/methane-bounds.pdf) · [LaTeX bundle](output/source.tar.gz) · [Monitoring policy](docs/policy.md) · [Data and access audit](docs/data.md) · [Results guide](docs/results.md)

![Identical snapshots, different compatible cumulative masses](docs/envelopes.png)

## What the measurements establish

Three exact readings of 2, 5 and 1 kg/h at hours 1, 4 and 9 of a 12-hour
horizon illustrate the effect of each assumption.

| Rate class | Smallest mass (kg) | Largest mass (kg) |
|---|---:|---:|
| Nonnegative integrable | 0 | Unbounded |
| Peak of 6 kg/h | 0 | 72 |
| Change limited to 2 kg/h² | 14.875 | 54.375 |
| Both limits | 14.875 | 52 |

The first two rows allow point overrides. Under continuity alone, zero is
an unattained infimum here and there is still no finite upper bound. A
time-averaged rate instead determines mass over its known exposure.
[Theorem 1](paper/theory.tex) handles overlapping exposures exactly.
The assumed limits in this example are illustrative.

## Check and reconstruct the extremal histories

From this directory with Python 3.11 or later, no package installation is
needed for the exact solver.

```sh
python3 -m blindintervals.reconstruct --check examples.json results/histories.json
python3 -m blindintervals.reconstruct examples.json work/replay.json
cmp results/histories.json work/replay.json
python3 -m unittest discover -s tests -p 'test_certificates.py'
```

The first command reads the observations and the proposed histories. It
[checks each claim](docs/results.md#how-to-check-a-history) without calling
the solver. For `slope_only` it should certify `119/8` kg at the lower
endpoint, `435/8` kg at the upper endpoint and the requested `36` kg.
The second command solves the examples, checks the exported values and
writes a new file. Repeating the same export is safe. Choose a fresh path
if you change the input.

[Input cases](examples.json) use `[time, low, high]` point bands in hours
and kg/h. Exposure bands `[start, end, low_mass, high_mass]` use kg.
Numbers can be decimals or rational strings. Set an upper entry to
`null` for no finite upper value. [Output witnesses](results/histories.json)
are piecewise linear knots or cell rates with explicit point overrides.
An explicit `"upper": null` means unbounded mass. Inconsistency raises
`Infeasible`. Point bands plus a slope and window masses without a slope
are separate solver families. Joint exposure and continuous-slope inversion
is outside this implementation.

## What changes the monitoring choice

For twelve attempts on the 60-cell synthetic day, the expected worst-case
width at 70% independent retrieval success is 852 kg for uniform visits
and 744 kg for the adaptive policy. With clustered outages, the simple
retry rule can perform worse than uniform. A rule that updates the
probability of a poor weather block reduces the mean width in that
simulation from 510 to 444 kg. These are different objectives and
models. The [policy guide](docs/policy.md) gives assumptions and runnable
examples for both.

The archive test holds out 186 complete Arizona quarter-hours from
November 2022. With half the cells observed, central blackouts leave
81.37 kg of mean feasible width versus 12.03 kg when spread out.
False exclusions were 6 and 7, respectively, including contradictions
with a historical change limit. No claim of operating-site coverage or
satellite scheduling performance follows from these masks.

## Reproduce the study

Use Python 3.12, Node.js 24 and Make for the full replay. Run inside an
isolated environment. The free-standing paper needs only a LaTeX engine.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make test check
make synthetic
make fetch
make replay
make figures paper
```

- `make test` compares serialized histories to the frozen examples, checks
  numerical solvers against exhaustive small problems and tests policy
  causality. The archive integration tests run when the local inputs exist.
- `make synthetic` writes only to `work/synthetic`. No network or archive
  is needed. `make check` checks the shipped witnesses and aggregates offline.
- `make fetch` retrieves pinned public measurements into ignored
  `work/raw`. GitHub blob IDs and Stanford SHA-256 hashes must match.
  `make fetch-github FETCH_FLAGS=--github-cli` is an alternative for the
  GitHub portion. See [archive instructions](docs/data.md) if Stanford
  changes versions or a download is unavailable. `make study` runs the
  GitHub-only study without waiting for Stanford.
- `make replay` checks original inputs, reconstructs the series from the
  raw files and compares all regenerated result files in `work/replay`
  with [the committed outputs](results). Default inputs are project-local.
- `make paper` rebuilds the source archive and compiles its contents in
  a fresh directory with pdfLaTeX or Tectonic. To use cached Tectonic
  resources, pass `TEX_FLAGS="--engine tectonic --offline"`.
  To compile the distributed archive by hand, extract it to an empty
  directory and compile `main.tex` until references settle.

For a byte comparison with this release, use the pinned Python packages
and Tectonic 0.17.0 with the same TeX resources. The two steps use
different timestamp settings. ReportLab's invariant mode sets the
figure timestamps unless `SOURCE_DATE_EPOCH` overrides them. Set the
release date only for the document build.

```sh
env -u SOURCE_DATE_EPOCH make figures
SOURCE_DATE_EPOCH=1797033600 make paper TEX_FLAGS="--engine tectonic"
git diff --exit-code -- paper/ output/
```

## Scope

[Stanford version 17](https://purl.stanford.edu/qh001qt3946/version/17)
includes the ground records and scoring notebooks. The deposit omits
the team submission files. We check four published example releases,
reconcile the paper's reported counts, and analyze two earlier trials
with response rows. A true miss, a verified blank and an unavailable
retrieval carry different information. Missing rows never become
negative calls. The public repository contains analysis, small
illustrative inputs, aggregate outputs and the paper. It excludes the
measurement archives, private working material and review records.
