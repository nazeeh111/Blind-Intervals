# Evaluation design

The mathematical target is the integral of a nonnegative rate over a stated
horizon. Peak and slope restrictions are separate hypotheses. Stage 1 uses
perfect point or window observations. Stage 2 alters availability and value
reports. A valid nondetection does not certify zero. Invalid, missing and
untasked observations cost one scheduled attempt and provide no inequality.
No archive is treated as a new physical experiment.

This is a retrospective design. File headers, a few rows, published summaries,
quality counts, rate ranges and record lengths were inspected before analysis.
The design is not a prospective preregistration.

## Samples and splits

- Synthetic trajectories have known generating laws. Keep independent calibration
  and test cohorts, with a separate distribution shift. Analyze exact observations
  and a common dependent detector stress model on the same underlying histories.
- Use the El Abbadi et al. Arizona 2022 series at one-second resolution. Require
  900 consecutive, unique, finite, nonnegative readings with finite nonnegative
  sigma and QC 0 in UTC-aligned quarter-hours. No interpolation. Group into 60
  disjoint 15-second means. A 60-minute check uses 60 one-minute means.
  Compare complete windows against the surrounding eligible seconds for selection.
  Use October for calibration only when a local calibration set is needed, then
  lock November as a later-time test. Same-site blocks are not independent sites.
- Use METEC 2022 as a separate source of typical time profiles and hold out
  all of METEC 2023. Only reconstruct the mass of listed rows over interior
  UTC days, summing simultaneous sources, with 60 equal windows per day.
  Exclude days touching any experiment with a point-count discrepancy as a
  sensitivity analysis. Zero outside listed events defines this schedule estimand.
  No claim of complete site inventory or continuous metering follows from it.
- Keep Stanford 2021 team responses clustered by overpass and time, and use the
  first submission stage. Audit access and eligibility separately for the later
  one-year blind evaluation. Never manufacture rows from published counts.
- Compare equal attempts, including failed retrievals, with fixed spacing, simple
  random sampling without replacement and a forward-only adaptive policy.
  Include a random-within-stratum comparator. No policy queries a past slot.
  Random replicates are repeated designs on the same unit. Score mass against
  the full reference, withholding it from the policy. Include an interval mask
  with the middle half inaccessible.
- Report the full denominator, empty intersections, width, miss direction,
  coverage, point error and changes per paid attempt. Report the premise failure
  even when the interval happens to contain the truth. Validity of deterministic
  enclosures is conditional. Model and resampling intervals have distinct
  uncertainty statements. Keep raw inputs, detailed trajectories and review
  material out of the public commit.
