# Choosing visits and interpreting a failed retrieval

The objective here is uncertainty about total mass. It does not reward
a policy for finding the most plumes or prioritizing the largest source.

## Start from an observation contract

1. Specify the horizon, mass units and support of each observation.
   A point measurement, an average over a known window, and a plume
   estimate with unknown wind-dependent support are different inputs.
2. Record a scheduled attempt even when no usable retrieval returns.
   Keep tasking, image availability, quality, detection and rate separate.
   Never infer a blank from silence. A verified blank is a reference state.
3. Record the provenance, units, time scale and expiry of any peak,
   adjacent-change or detector-error restriction. An empirical maximum
   or percentile is a stress scenario. Widen or withdraw unsupported
   restrictions. Log contradictions before reverting to a weaker class.
4. Choose the objective before allocating visits. Equal monetary cost is
   untested. One attempt has unit cost throughout the study.

## With perfect observations

- Point measurements alone cannot give a finite upper mass. A physical
  peak alone sets the trivial horizon-wide maximum. For known window
  masses use the exposure solver, including known overlaps.
- Under a hard instantaneous rate-change limit L and n exact snapshots
  on a freely designed horizon T, visit at the n equal-cell midpoints.
  The worst width is L T² / (2n). To attain a target width w, round
  L T² / (2w) up to an integer, using at least one anchor. These are
  redesigned schedules, so this calculation does not require that
  earlier planned visits be retained.
- For N disjoint equal-duration exposures and k exact measurements the
  peak alone leaves C T (1 − k/N) of ambiguity. A bound D on changes
  between adjacent means permits sharper intervals. It does not restrict
  instantaneous variation inside the cells.

## Sequential policy

The command reads a string of prior outcomes in the order of the policy's
own attempts. Each `S` means a usable rate band was returned. Each `X`
means no informative reading, including a failed retrieval. A negative
call counts as `S` only if it really supplies the stipulated band. A
usable observation need not be a positive detection.

```sh
python3 -m blindintervals.policy --slots 60 --hours 24 --attempts 12 \
  --peak 100 --change 8 --probability 0.7 --outcomes SXXS
python3 -m blindintervals.policy --slots 60 --hours 24 --attempts 12 \
  --peak 100 --change 8 --weather --block 6 --prior 0.35 \
  --bad 0.25 --fair 0.95 --outcomes SXXS
```

All numbers in these commands are synthetic. The first command schedules
zero-based cells 3, 10, 11, 12 and recommends 19 next, or hours [7.6, 8).
The second schedules 3, 10, 12, 18 and recommends 23 next, or hours
[9.2, 9.6). The two rules can have different past schedules for the same
outcome sequence. Do not feed an arbitrary historical schedule into
this interface. The width printed is the initial expected worst width,
not a posterior interval at the current time.

The independent policy takes the next action minimizing expected remaining
uncertainty. State comprises the current cell, last usable cell and
remaining budget. A success closes the last gap. A failure spends the
attempt and preserves the last anchor. The block model also counts
successes and attempts in the current block to update the chance of a
good observation. Parameters must be supported separately from the
masked histories. The block CLI optimizes exact reports. The independent
CLI can also take a hard additive error radius via `--radius`.

## Detector uncertainty and model failure

If a detector can miss high releases, a negative does not justify a hard
upper threshold. If false alarms are possible, a positive call does not
guarantee nonzero mass. With justified limits on numbers of faulty bands,
`blindintervals.faults.compatible` returns the union of compatible mass
intervals, which may have gaps. With independent calibration histories,
the split-conformal procedure in [the paper](../output/pdf/methane-bounds.pdf)
protects a future exchangeable group marginally. It is not a deterministic
certificate. Never transfer such coverage to a new campaign without
checking the assumptions.

When data quality is poor, compare the gap, failed-retrieval and report
terms in [widths.csv](../results/widths.csv). A large gap contribution
supports better spacing. Loss concentrated during cloudy periods supports
a different observation time or modality. A dominant report contribution
makes calibration or independent confirmation a candidate for further
testing. These are decision rules for the modeled loss, with no field
cost-effectiveness claim.
