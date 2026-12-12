# Blind Intervals

**How much methane could have escaped between observations?** This repository
constructs the smallest and largest cumulative emissions compatible with a
specified measurement model. All examples are archived observations or
simulations. No new releases or sensing are required.

## Reconstruct the same observations

With Python 3.11 or later, run from this directory

```sh
python3 -m blindintervals.reconstruct examples.json work/replay.json
diff -u results/histories.json work/replay.json
python3 -m unittest discover -s tests -v
```

The certificate engine uses only the standard library. Times are hours, rates
kg CH4/h, masses kg CH4, slopes kg CH4/h². Rational strings in the JSON retain
exact values. A null upper witness means arbitrarily large compatible mass.

Three exact readings at hours 1, 4 and 9 are 2, 5 and 1 kg/h. Over 12 hours,
the unrestricted class allows any nonnegative total. A peak of 6 kg/h alone
leaves [0, 72] kg. A slope bound of 2 kg/h² alone gives [14.875, 54.375] kg.
These limits illustrate assumptions and do not certify a physical site.

- [Examples](examples.json) use point triples `[time, low, high]` and
  window quadruples `[start, end, low_mass, high_mass]`.
- [Certificates](results/histories.json) include extremal polygons or
  cell rates and point overrides, plus selected interior or unbounded targets.
- [Solver](blindintervals/certificates.py) accepts overlapping windows in the
  integrable class and interval reports in the Lipschitz class. Conflicts
  raise `Infeasible` and never become zero-width answers.
