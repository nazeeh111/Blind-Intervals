# How to read the outputs

The targets are kg of methane over the stated horizon. Model parameters
describe rate in kg/h and adjacent mean differences in kg/h per cell.
A simulated day, a metered quarter-hour and a day of scheduled releases
have different time scales. Do not compare their numerical widths directly.

| File under [results](../results) | Contents |
|---|---|
| [histories.json](../results/histories.json) | Exact witnesses, in rational strings. A null upper endpoint is unbounded. |
| [assumptions.json](../results/assumptions.json) | Fixed caps, change limits, horizons, training and test counts, and seeds. |
| [policy.csv](../results/policy.csv) | Main results by dataset, channel, design, budget and interval method. |
| [frontier.csv](../results/frontier.csv) | Expected worst width under independent availability. The gain uses one fewer attempt, with a redesigned schedule. |
| [widths.csv](../results/widths.csv) | Nested width attribution only on rows satisfying the physical and simultaneous observation premises. |
| [paired.csv](../results/paired.csv) | Uniform width minus each alternative. Positive favors the alternative. Standard errors describe group means on supported exact-channel simulations. |
| [mask.csv](../results/mask.csv) | Equal-cost blackout of the middle half versus alternating cells. The one-hour checks overlap the shorter Arizona windows. |
| [stress.csv](../results/stress.csv) | Multipliers applied to one limit at a time at 4, 12 and 24 visits. |
| [channels.json](../results/channels.json) | Status counts over all 72,000 potential slots in each noisy synthetic evaluation, before sampling. |
| [events.json](../results/events.json) | Published 2025 arithmetic, independent response-table checks for 2021 and 2022 and calibration transfer. |
| [references.json](../results/references.json) | Reference eligibility and uncertainty, plus schedule reconciliation, event- and bin-level transfer tests and the fully restricted METEC sensitivity. |
| [stanford.json](../results/stanford.json) | Version 17 schema audit, four scene-level comparisons and time-support checks. |

## How to check a history

Keep the input file you trust separate from the proposed results. To review
a set from a colleague, replace the paths in this read-only command.

```sh
python3 -m blindintervals.reconstruct --check examples.json results/histories.json
```

Each input needs `lower`, `upper` and, when requested, `target`. A failure
exits with status 2 and identifies the affected case and claim when known.
Passing means the supplied restrictions imply the stated endpoints. It does
not establish that the restrictions describe a real emitter.

1. **Feasibility.** Check time support, the nonnegative rate, every band,
   any peak and slope limits, and the exact integral of each witness.
   Repeated readings share one point override in a step history. Overrides
   do not add area. An intermediate witness must reach the requested mass.
2. **Sharpness under a slope bound.** Split the linear trace at observation
   times. On every piece, both ends must touch the same bounding cone or
   the same constant limit. Both functions are affine on that piece, so
   the entire segment attains the bound. An upper limit is absent only
   when neither the peak nor any point supplies a finite upper bound.
3. **Sharpness with exposures.** A binding upper mass on an interval gives
   a forward edge between its endpoints. A binding lower mass gives a
   backward edge. Include nonnegativity and any peak on each cell. A
   path from start to finish sums to an attained upper bound because
   intermediate cumulative masses cancel. Reverse the direction for a
   lower bound. If no forward path exists even using *all* finite
   constraints, an uncovered cell can carry arbitrarily much extra mass.

These are the [study's exact arguments](../paper/theory.tex) applied to
the submitted curves. The [verifier](../blindintervals/witnesses.py)
accepts other optimal partitions without rerunning the solver. The
`--against` study comparison additionally requires matching history
records. Use `--cases path/to/inputs.json` with `blindintervals.check`
when auditing an aggregate directory generated with other cases.

## Denominators and confidence

For every row, `excluded = empty + below_truth + above_truth`. A finite
answer below truth underestimates even at its upper endpoint. Above truth
indicates that its lower endpoint exceeds truth. Contradictory observations
produce an empty answer, not a zero-width success. Coverage counts all
three failures. Width excludes empty cases, includes unbounded cases as
`inf`, and can therefore change partly through sample selection.
`finite_width` and `point_n` count usable outputs. MAE uses each method's
stated point estimate. The gain columns use the prior tested budget,
dividing by the difference in attempts. A blank gain denotes an unavailable
or nonfinite comparison.

For a rate band the premise includes physical validity and simultaneous
coverage of the selected reports. For a reference-uncertainty range,
`reference_all` counts intervals containing the entire range and
`reference_any` those intersecting it. These sensitivity ranges are
not confidence intervals for the true cumulative emissions. A false premise
does not force a false exclusion. See both `premise_violations` and
`silent_exclusions` in the stress results.

## Trial labels

- `simulation` uses smooth pulse envelopes with 600 calibration and 1,200
  independent test histories. `abrupt` transfers the same calibration law
  to jumps. `arizona` trains on October and tests November 2022.
  `metec` holds out 2023. `metec_complete` removes ambiguous 2023 days
  but freezes the full 2022 calibration. A separate 12-visit result
  restricts both years in [references.json](../results/references.json).
- `perfect` reads exact cell means. `outages` loses visits independently.
  `clustered` makes availability weather-dependent but keeps values exact.
  `dependent` uses the same availability field with missed releases,
  spurious detections and correlated rate error. `shift` tests a greater
  prevalence of poor weather alongside jumps. These channels are
  simulation settings. Real replay outages are artificial.
- `uniform`, `random`, `stratified`, `trigger`, `adaptive` and `weather`
  use the same attempt budget. See [the policy](policy.md).
- `peak`, `change` and `joint` are conditional identified sets for
  cell means. For noisy channels they use a group-calibrated maximum
  error across the frame. `joint_selected` uses a separately calibrated
  policy-specific maximum. These noisy bands do not give unconditional
  deterministic guarantees.
- `gaussian` and `bootstrap` center on the expansion estimate and rely
  on heuristic sampling assumptions. `conformal` centers on interpolation
  and calibrates absolute mass error by history or day. `serfling` applies
  only to random timing with perfect or independent availability under
  a valid cap. If the training cap fails, the guarantee does too.

The 32 design repetitions on archived records retain the same reference
and are not additional independent measurements. Deterministic rules on
complete records repeat identical schedules. For example, 160 empty
Arizona results among 5,952 uniform perfect replays represent five distinct
blocks out of 186. The full analysis uses fixed seeds, not a sweep over
possible experiment specifications.
