"""Check serialized witnesses against observations without optimizing again."""
import json

from .certificates import Linear, Steps, horizon, nonnegative, number


def decode(text):
    """Preserve decimal tokens and reject duplicate case, role or value keys."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate JSON key")
        return result

    def nonfinite(token):
        raise ValueError(f"{token} is not a finite number")

    return json.loads(text, parse_float=str, object_pairs_hook=unique, parse_constant=nonfinite)


def _array(values, width=None):
    if not isinstance(values, (list, tuple)):
        raise ValueError("expected an array")
    if width and any(not isinstance(row, (list, tuple)) or len(row) != width for row in values):
        raise ValueError(f"expected rows of length {width}")
    return values


def validate_case(case):
    fields = {"points", "hours", "slope", "windows", "cap", "target"}
    if (not isinstance(case, dict) or not {"points", "hours"} <= case.keys()
            or case.keys() - fields):
        raise ValueError("expected hours, points and supported restrictions")
    end = horizon(case["hours"])
    _array(case["points"], 3)
    for start, stop, _, _ in _array(case.get("windows", []), 4):
        if not 0 <= number(start) < number(stop) <= end:
            raise ValueError("invalid exposure interval")
    if "slope" in case:
        nonnegative(case["slope"])
        if case.get("windows"):
            raise ValueError("window mass and slope require a different solver")
    if case.get("cap") is not None:
        nonnegative(case["cap"])


def _trace(case, item):
    linear = "slope" in case
    fields = {"knots", "kg"} if linear else {"edges", "rates", "overrides", "kg"}
    if not isinstance(item, dict) or item.keys() != fields:
        raise ValueError("missing or unexpected witness fields")
    if linear:
        knots = tuple((number(t), number(y)) for t, y in _array(item["knots"], 2))
        if len(knots) < 2:
            raise ValueError("missing endpoints")
        trace = Linear(knots)
        edges, rates = zip(*knots)
        if any(abs(y-z) > number(case["slope"])*(b-a)
               for (a, y), (b, z) in zip(knots, knots[1:])):
            raise ValueError("rate of change")
    else:
        edges = tuple(map(number, _array(item["edges"])))
        rates = tuple(map(number, _array(item["rates"])))
        if not rates or len(rates) != len(edges)-1:
            raise ValueError("bad cell count")
        fixes = tuple((number(t), number(y)) for t, y in _array(item["overrides"], 2))
        times = {number(p[0]) for p in case["points"]}
        if len(fixes) != len(times) or {t for t, _ in fixes} != times:
            raise ValueError("need one override per observed time")
        trace = Steps(edges, rates, fixes)
        rates += tuple(y for _, y in fixes)
    if (edges[0] != 0 or edges[-1] != number(case["hours"]) or
            any(b <= a for a, b in zip(edges, edges[1:]))):
        raise ValueError("time grid")
    if min(rates) < 0 or (case.get("cap") is not None and max(rates) > number(case["cap"])):
        raise ValueError("rate outside limits")
    for t, a, b in case["points"]:
        r = trace.at(t)
        if r < number(a) or (b is not None and r > number(b)):
            raise ValueError(f"observation at {t}")
    for s, t, a, b in case.get("windows", []):
        m = trace.mass(s, t)
        if m < number(a) or (b is not None and m > number(b)):
            raise ValueError("window mass")
    if trace.total != number(item["kg"]):
        raise ValueError("mass")
    return trace


def verify(case, item):
    """Check feasibility and return mass. Use audit for claims about extrema."""
    validate_case(case)
    return _trace(case, item).total


def _sharp_linear(case, trace, upper):
    """On each piece a single supporting cone or wall must bind throughout."""
    slope = number(case["slope"]) * (1 if upper else -1)
    wall = case.get("cap") if upper else 0
    wall = None if wall is None else number(wall)
    cones = [(number(t), number(y)) for t, low, high in case["points"]
             if (y := high if upper else low) is not None]
    # Split at cone tips so equality of affine functions at both ends suffices.
    times = sorted({t for t, _ in trace.knots} | {t for t, _ in cones})
    for a, b in zip(times, times[1:]):
        x, y = trace.at(a), trace.at(b)
        if x == y == wall:
            continue
        if not any(x == z + slope*abs(t-a) and y == z + slope*abs(t-b) for t, z in cones):
            raise ValueError(f"not extremal between {a} and {b} hours")


def _path(case, trace, upper):
    """Can binding inequalities be summed to prove the claimed bound?

    With no trace, use *all* finite inequalities to test boundedness.
    """
    end = number(case["hours"])
    cap = case.get("cap")
    rows = [(number(a), number(b), number(lo), None if hi is None else number(hi))
            for a, b, lo, hi in case.get("windows", [])]
    edges = sorted({0, end} | {t for a, b, _, _ in rows for t in (a, b)})
    for a, b in zip(edges, edges[1:]):
        rows.append((a, b, 0, None if cap is None else number(cap)*(b-a)))
    arcs = {t: [] for t in edges}
    for a, b, lo, hi in rows:
        mass = trace.mass(a, b) if trace is not None else None
        if mass is None or mass == lo:
            arcs[b].append(a)
        if hi is not None and (mass is None or mass == hi):
            arcs[a].append(b)
    pending = [0 if upper else end]
    seen = set()
    while pending:
        t = pending.pop()
        if t not in seen:
            seen.add(t)
            pending.extend(arcs[t])
    return (end if upper else 0) in seen


def _total(case, role, item):
    upper = role == "upper"
    if upper and item is None:
        if "slope" in case:
            bounded = case.get("cap") is not None or any(b is not None for _, _, b in case["points"])
        else:
            bounded = _path(case, None, upper=True)
        if bounded:
            raise ValueError("a finite upper bound exists")
        return None
    trace = _trace(case, item)
    if role == "target":
        if trace.total != number(case["target"]):
            raise ValueError("wrong requested mass")
    elif isinstance(trace, Linear):
        _sharp_linear(case, trace, upper)
    elif not _path(case, trace, upper):
        raise ValueError("no path of binding mass constraints proves this endpoint")
    return str(trace.total)


def audit(cases, answers):
    """Certify the complete set of claims, then return exact totals by role."""
    if (not isinstance(cases, dict) or not cases or not isinstance(answers, dict)
            or cases.keys() != answers.keys()):
        raise ValueError("expected one result per input case")
    report = {}
    for name, case in cases.items():
        role = "input"
        try:
            validate_case(case)
            items = answers[name]
            roles = {"lower", "upper"} | ({"target"} if "target" in case else set())
            if not isinstance(items, dict) or items.keys() != roles:
                raise ValueError(f"expected roles {sorted(roles)}")
            report[name] = {}
            for role, item in items.items():
                report[name][role] = _total(case, role, item)
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError(f"{name} / {role}: {exc}") from exc
    return report
