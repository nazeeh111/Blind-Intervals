# Source inventory and access audit

## Stanford one-year satellite evaluation

The [Stanford group](https://eao.stanford.edu/publications/detection-technology-benchmarking/evaluating-space-based-methane-detection-through-one)
and [Nature article](https://doi.org/10.1038/s41586-026-11115-0)
describe the same study. [DOI 10.25740/qh001qt3946](https://doi.org/10.25740/qh001qt3946)
resolved to the Stanford Digital Repository. The public landing page showed
[version 17, September 15, 2026](https://purl.stanford.edu/qh001qt3946/version/17),
7,297 files, and a CC BY 4.0 notice. Its suggested citation referred to a
withdrawn version. Use the version link and [hashes](../stanford-sha256.json).
The article and data deposit have different author lists.

| Stanford viewer folder | Summary filenames | Trace filenames | Study role |
|---|---:|---:|---|
| Phase 0, Aug–Dec 2024 | 166 | 166 | Cooperative, excluded |
| Phase 1, Jan–Mar 2025 | 130 | 130 | Blind |
| Phase 2, Apr–Jun 2025 | 122 | 122 | Blind |
| Phase 3, Jul–Sep 2025 | 128 | 128 | Blind |
| Phase 4, Oct–Dec 2025 | 101 | 101 | Blind |

This is an inventory of filenames, not a row-by-row verification of all
releases. The 481 blind summaries match the number of positive releases.
They do not provide the 265-control roster or a team-by-opportunity table.
The actual files read for this analysis are the deposit README, variable
dictionary, all four phase notebooks, four selected release summaries and
one timestamped trace. See [the audit code](../blindintervals/stanford.py).
It reads the notebooks as text and never executes them.

The [deposit README](https://stacks.stanford.edu/file/qh001qt3946/Code%20scripts/README.md)
explicitly says separate publication is planned for team reports. The
[Phase 1 notebook](https://stacks.stanford.edu/file/qh001qt3946/Code%20scripts/Phase_1_comparison.ipynb)
expects a schedule workbook, a phase meter table and per-team Excel
reports. There are no saved output cells in the four comparison notebooks.
The field names encode distinctions that cannot be inferred from ground
flow alone.

| Desired state | Evidence needed | Interpretation |
|---|---|---|
| Positive detection | Eligible call, positive truth, detection | TP even when no rate was estimated |
| Genuine miss | Positive truth, feasible attempt, explicit negative | FN, never an absent response |
| Blank control | Explicit scheduled zero release | TN or FP only after an eligible call |
| Unavailable | NT, Cloudy, AT_Filtered_other or ET_Filtered | Do not count as a negative |
| No response | Opportunity ledger with an expected team but no submission | Requires the missing ledger |

The notebook initializes an adjusted detection indicator to false. In
a future release, validate the original attempt status and detection
field before interpreting any defaulted Boolean. Preserve rows with
multiple or absent flags for review. Join by phase, release ID and
intended team/instrument, keep reported values separate from detection
calls, and retain an explicit absence category. Recheck the publication's
flow of counts before fitting anything.

- The published counts reconcile to 626 imaged events and 2,259 team
  responses. After 488 analyst filters and 21 further exclusions, 689 TP,
  443 FN, 547 TN and 71 FP remain. Seven TP responses lack a rate.
  [The arithmetic](../results/events.json) is labelled as published counts.
  One event can have many responses. The missing 88 release images and
  32 blank images are at event resolution and cannot be added to team counts.
- The article separately links [Fig. 1](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11115-0/MediaObjects/41586_2026_11115_MOESM4_ESM.xlsx),
  [Fig. 2](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11115-0/MediaObjects/41586_2026_11115_MOESM5_ESM.xlsx),
  [Fig. 4](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11115-0/MediaObjects/41586_2026_11115_MOESM6_ESM.xlsx)
  and [Fig. 5](https://static-content.springer.com/esm/art%3A10.1038%2Fs41586-026-11115-0/MediaObjects/41586_2026_11115_MOESM7_ESM.xlsx)
  spreadsheets. Their host was inaccessible during verification. Their
  row structure and coverage remain unverified. The deposit limitation
  is specific to version 17.
- For [four scenes](../results/stanford.json) we compared rounded displayed
  estimates and intervals in [Fig. 3 of the preprint](https://doi.org/10.21203/rs.3.rs-9110475/v1)
  with meter summaries, joining by instrument and UTC date. Figure values
  are transcription inputs and should be rechecked against the figure
  before any reuse beyond this illustration. The examples cannot estimate
  population recall, specificity or coverage.
- For EMIT on June 3, 2025, including the 301 time stamps from 17:30:10
  to 17:35:10 UTC reproduces 793.928584 kg/h. That arithmetic mean
  is not a 301-second exposure. The 17:37 label in the preprint extraction
  is outside the trace. The reported mean confidence band and the archive's
  prediction interval are distinct. We compare mean intervals only.

## Additional campaigns

All inputs below are fetched at exact commits by [archives.py](../blindintervals/archives.py).
The same 39 bytestrings must match the Git blob hashes before use.

| Source | Role and checks |
|---|---|
| [Sherwin et al. 2021 campaign](https://github.com/esherwin/SatelliteTesting/tree/4d7c182acee290014d9e0fa8ec95dcc06d79cd27) | Use only first-stage rows of the matched satellite file. Cross-check `tc_Classification` against numeric ground and estimate fields, preserving FR and NT. |
| [Arizona 2022 campaign](https://github.com/sahar-elabbadi/SU-Controlled-Releases-2022/tree/cd8d50e6eed32bef8accae4547b13f6bafa781d3) | Separate first-stage satellite response audit from 35 daily one-second meter files. Only 2022 data are used for both of these checks. No joint calibration between them is claimed. |
| [METEC 2022 and 2023](https://github.com/wsdaniels/CMS-durations/tree/763e8c6ca8bd3d44fc267f546e486e5b3a2c71f9) | Use release records, not the proprietary CMS concentration series. The archived [DLQ documentation](https://github.com/wsdaniels/DLQ/tree/d289f32264d2d32045a1d486670af9a6dd136c80) identifies the `tc_C1MassFlow` units as g/h. The 2022 table has the same blob ID in both repositories. |

The strict first-stage 2022 analysis requires `QC=OK` and a numeric
estimate. It differs from the [published analysis](https://doi.org/10.5194/amt-17-765-2024),
which, for example, treats the November 28 low-rate Sentinel-2 case
as a negative control for classification. Here a positive rate always
means a release. Never translate `QC_lax` or an empty rate into a
valid zero by default. The zero-whole-gas convention adds 21 blank
responses with missing methane. These are record-based assumptions,
not independently metered negatives. We give the explicit methane-only
denominator too. For quantification and calibration transfer we omit
LARS WorldView-3 responses following the publication's timing caveat.

The [meter cleaning notebook](https://github.com/sahar-elabbadi/SU-Controlled-Releases-2022/blob/cd8d50e6eed32bef8accae4547b13f6bafa781d3/01_meter_data_cleaning.ipynb)
and [QC dictionary](https://github.com/sahar-elabbadi/SU-Controlled-Releases-2022/blob/cd8d50e6eed32bef8accae4547b13f6bafa781d3/06_daily_release_plots.ipynb)
describe the `ms` files. We use `methane_kgh` and `methane_kgh_sigma`
as reported. The source code describes a mole-fraction multiplier on
whole-gas mass flow. We do not independently certify this composition
conversion, meter accuracy, or within-second variation. QC 1 is
non-testing time, 2 is filled and 3 below accuracy. Even QC 0 can have
invalid values. The 15-second and 60-second means are exact averages
of the eligible one-second record, with each sample representing one
second of mass. We discard blocks with any missing or duplicate second.

## Reacquisition and changes

```sh
make fetch-github
make fetch-stanford
make replay
```

An alternative GitHub transport uses `make fetch-github FETCH_FLAGS=--github-cli`.
Stanford Stacks links can point at a newer version. The verifier stops
if a digest changes. Use [the pinned version](https://purl.stanford.edu/qh001qt3946/version/17)
to retrieve the files named in the manifest and place each by basename
in `work/raw/stanford17/`. Then run `python3 -m blindintervals.stanford`.
Do not relabel a changed version by editing a hash. Investigate the
change, rerun the eligibility checks and identify any new release in
a revised study. No archive data, account details or original notebooks
are included in this repository.
