"""Regenerate both extremal curves from one frozen set of observations."""
import argparse
import json
from fractions import Fraction as F
from pathlib import Path
from .certificates import Linear, Steps, lipschitz, windows


def packed(trace):
    if trace is None:
        return None
    if isinstance(trace, Linear):
        return {"knots": trace.knots, "kg": trace.total}
    return {"edges": trace.edges, "rates": trace.rates, "overrides": trace.overrides,
            "kg": trace.total}


def solve(case):
    if "slope" in case:
        if case.get("windows"):
            raise ValueError("window mass and slope require a different solver")
        bounds = lipschitz(case["hours"], case["points"], case["slope"], case.get("cap"))
    else:
        bounds = windows(case["hours"], case.get("windows", []),
                         points=case["points"], cap=case.get("cap"))
    answer = {"lower": packed(bounds.lower), "upper": packed(bounds.upper)}
    if "target" in case:
        if "slope" not in case:
            trace = windows(case["hours"], case.get("windows", []), points=case["points"],
                            cap=case.get("cap"), target=case["target"]).lower
        else:
            trace = bounds.witness(case["target"])
        answer["target"] = packed(trace)
    return answer


def verify(case, item):
    """Read a serialized rate as an independent piecewise trace and audit it."""
    if "knots" in item:
        knots = [(F(t), F(y)) for t, y in item["knots"]]
        trace = Linear(tuple(knots))
        edges, rates = zip(*knots)
        if any(abs(y-z) > F(case["slope"])*(b-a)
               for (a, y), (b, z) in zip(knots, knots[1:])):
            raise ValueError("rate of change")
    else:
        if "slope" in case:
            raise ValueError("wrong witness family")
        edges = tuple(map(F, item["edges"]))
        rates = tuple(map(F, item["rates"]))
        if len(rates) != len(edges)-1:
            raise ValueError("bad cell count")
        trace = Steps(edges, rates, tuple((F(t), F(y)) for t, y in item["overrides"]))
        if {t for t, _ in trace.overrides} != {F(p[0]) for p in case["points"]}:
            raise ValueError("wrong point overrides")
        rates = rates + tuple(y for _, y in trace.overrides)
    if (edges[0] != 0 or edges[-1] != F(case["hours"]) or
            any(b <= a for a, b in zip(edges, edges[1:]))):
        raise ValueError("time grid")
    if min(rates) < 0 or ("cap" in case and max(rates) > F(case["cap"])):
        raise ValueError("rate outside limits")
    for t, a, b in case["points"]:
        r = trace.at(t)
        if r < F(a) or (b is not None and r > F(b)):
            raise ValueError(f"observation at {t}")
    for s, t, a, b in case.get("windows", []):
        m = trace.mass(s, t)
        if m < F(a) or (b is not None and m > F(b)):
            raise ValueError("window mass")
    if trace.total != F(item["kg"]):
        raise ValueError("mass")
    return trace.total


def generate(src, dst):
    cases = json.loads(Path(src).read_text())
    answers = {k: solve(v) for k, v in cases.items()}
    out = Path(dst)
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(json.dumps(answers, indent=2, default=str, sort_keys=True)+"\n")
    for k, traces in json.loads(out.read_text()).items():
        totals = {side: (None if h is None else str(verify(cases[k], h)))
                  for side, h in traces.items()}
        if "target" in cases[k] and F(totals["target"]) != F(cases[k]["target"]):
            raise ValueError("requested mass")
        print(k, totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", nargs="?", default="examples.json")
    parser.add_argument("dst", nargs="?", default="results/histories.json")
    args = parser.parse_args()
    generate(args.src, args.dst)
