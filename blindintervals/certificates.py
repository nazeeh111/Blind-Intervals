"""Sharp bounds and explicit witnesses, in exact rational arithmetic.

Supply finite numbers, decimal strings or Fractions. None is an open upper
constraint (+infinity). A window constrains *mass*, never an instantaneous rate.
"""
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction as F


class Infeasible(ValueError):
    """The observations and assumptions contradict one another."""


def number(x):
    if isinstance(x, bool):
        raise ValueError("a Boolean is not a rate")
    return F(str(x))


def nonnegative(x):
    x = number(x)
    if x < 0:
        raise ValueError("negative input")
    return x


def horizon(x):
    x = nonnegative(x)
    if x == 0:
        raise ValueError("empty horizon")
    return x


def smaller(a, b):
    return b if a is None else a if b is None else min(a, b)


def bands(points, T, cap):
    """Intersect repeated observations, the cap and nonnegativity."""
    merged = {}
    for t, low, high in points:
        t = nonnegative(t)
        if t > T:
            raise ValueError("observation after horizon")
        a, b = merged.get(t, (F(0), cap))
        a = max(a, number(low))
        b = smaller(b, None if high is None else number(high))
        if b is not None and a > b:
            raise Infeasible(f"empty observation band at {t}")
        merged[t] = a, b
    return [(t, *merged[t]) for t in sorted(merged)]


@dataclass(frozen=True)
class Linear:
    """Polygonal rate defined by (hour, kg per hour) knots."""

    knots: tuple

    def at(self, t):
        t = number(t)
        if not self.knots[0][0] <= t <= self.knots[-1][0]:
            raise ValueError("outside trace")
        i = bisect_right([x for x, _ in self.knots], t)
        x, y = self.knots[i - 1]
        if x == t:
            return y
        u, v = self.knots[i]
        return y + (v - y) * (t - x) / (u - x)

    @property
    def total(self):
        return sum((b - a) * (v + w) / 2
                   for (a, v), (b, w) in zip(self.knots, self.knots[1:]))


@dataclass(frozen=True)
class Steps:
    """Right-continuous cells with explicit, measure-zero point overrides."""

    edges: tuple
    rates: tuple
    overrides: tuple = ()

    def at(self, t):
        t = number(t)
        if t < self.edges[0] or t > self.edges[-1]:
            raise ValueError("outside trace")
        i = min(len(self.rates) - 1, bisect_right(self.edges, t) - 1)
        return dict(self.overrides).get(t, self.rates[i])

    def mass(self, a, b):
        a, b = number(a), number(b)
        if not self.edges[0] <= a <= b <= self.edges[-1]:
            raise ValueError("invalid integration interval")
        return sum(r * max(0, min(b, v) - max(a, u))
                   for r, u, v in zip(self.rates, self.edges, self.edges[1:]))

    @property
    def total(self):
        return self.mass(self.edges[0], self.edges[-1])


@dataclass(frozen=True)
class Bounds:
    lower: Linear | Steps
    upper: Linear | Steps | None
    free_cell: int | None = None

    @property
    def totals(self):
        return self.lower.total, None if self.upper is None else self.upper.total

    def witness(self, total):
        """Produce any compatible total, even on an unbounded ray."""
        m = number(total)
        a, b = self.totals
        if m < a or (b is not None and m > b):
            raise Infeasible("total outside identified set")
        if m == a:
            return self.lower
        if b is None:
            if isinstance(self.lower, Linear):
                # With no finite point upper bound, a constant lift is feasible.
                lift = (m - a) / self.lower.knots[-1][0]
                return Linear(tuple((t, y + lift) for t, y in self.lower.knots))
            j = self.free_cell
            if j is None:
                raise ValueError("unbounded step solution needs a free cell")
            rates = list(self.lower.rates)
            rates[j] += (m-a)/(self.lower.edges[j+1]-self.lower.edges[j])
            return Steps(self.lower.edges,tuple(rates),self.lower.overrides)
        alpha = (m - a) / (b - a)
        low, high = self.lower, self.upper
        if isinstance(low, Linear):
            ts = sorted({t for h in (low, high) for t, _ in h.knots})
            return Linear(tuple((t, (1-alpha)*low.at(t) + alpha*high.at(t)) for t in ts))
        return Steps(low.edges, tuple((1-alpha)*p + alpha*q
                                     for p, q in zip(low.rates, high.rates)), low.overrides)


def _polygon(times, values, slope, cap, upper):
    # On each gap only the tightened endpoint cones and the wall can bind.
    knots = []
    for a, b, y, z in zip(times, times[1:], values, values[1:]):
        knots.append((a, y))
        if not slope:
            continue
        s = slope if upper else -slope
        x = (a + b + (z - y) / s) / 2
        v = y + (x - a) * s
        wall = cap if upper else F(0)
        if wall is not None and ((upper and v > wall) or (not upper and v < wall)):
            left, right = a + (wall-y)/s, b - (wall-z)/s
            if a < left < b:
                knots.append((left, wall))
            if left < right < b:
                knots.append((right, wall))
        elif a < x < b:
            knots.append((x, v))
    knots.append((times[-1], values[-1]))
    return Linear(tuple(knots))


def lipschitz(T, points, slope, cap=None):
    """Sharp continuous-time bounds with point bands, slope and optional cap.

    Two passes tighten the point intervals, including unobserved endpoints.
    Sorting is O(n log n), after which only O(n) rational operations are needed.
    """
    T, L = horizon(T), nonnegative(slope)
    cap = None if cap is None else nonnegative(cap)
    rows = bands([*points, (0, 0, None), (T, 0, None)], T, cap)
    t, lo, hi = map(list, zip(*rows))
    n = len(t)
    for indices, step in [(range(1, n), 1), (range(n-2, -1, -1), -1)]:
        for i in indices:
            j = i - step
            reach = L * abs(t[i] - t[j])
            lo[i] = max(lo[i], lo[j] - reach)
            if hi[j] is not None:
                hi[i] = smaller(hi[i], hi[j] + reach)
            if hi[i] is not None and lo[i] > hi[i]:
                raise Infeasible(f"slope conflict at {t[i]}")
    return Bounds(_polygon(t, lo, L, cap, False),
                  None if hi[0] is None else _polygon(t, hi, L, cap, True))


def _shortest(n, arcs):
    """Bellman-Ford from vertex zero with exact weights."""
    d = [F(0)] + [None]*(n-1)
    for _ in range(n):
        changed = False
        for i, j, w in arcs:
            if d[i] is not None and (d[j] is None or d[j] > d[i] + w):
                d[j] = d[i] + w
                changed = True
        if not changed:
            return d
    raise Infeasible("negative cycle in cumulative-mass constraints")


def windows(T, observations=(), *, points=(), cap=None, target=None):
    """Integrable rates. Each observation is (start, end, min_mass, max_mass).

    If target is specified, also require this exact cumulative mass. With no
    windows this solves the unrestricted and peak-only snapshot cases.
    """
    T = horizon(T)
    cap = None if cap is None else nonnegative(cap)
    fixes = tuple((t, lo) for t, lo, _ in bands(points, T, cap))
    edges = {F(0), T}
    rows = []
    for a, b, lo, hi in observations:
        a, b = number(a), number(b)
        if not 0 <= a < b <= T:
            raise ValueError("invalid window")
        rows.append((a, b, number(lo), None if hi is None else number(hi)))
        edges.update((a, b))
    if target is not None:
        rows.append((F(0), T, number(target), number(target)))
    t = tuple(sorted(edges))
    ids = {v: i for i, v in enumerate(t)}
    arcs = []
    for a, b in zip(t, t[1:]):
        rows.append((a, b, F(0), None if cap is None else cap*(b-a)))
    for a, b, lo, hi in rows:
        arcs.append((ids[b], ids[a], -lo))
        if hi is not None:
            arcs.append((ids[a], ids[b], hi))

    def steps(d):
        return Steps(t, tuple((q-p)/(b-a) for p, q, a, b in zip(d, d[1:], t, t[1:])), fixes)

    # All vertices reach 0 in the original graph by nonnegativity.
    reverse = _shortest(len(t), [(j, i, w) for i, j, w in arcs])
    forward = _shortest(len(t), arcs)
    # The first unreachable vertex ends a cell not covered by a finite
    # upper edge. Extra mass there cannot break a lower bound.
    free = forward.index(None)-1 if forward[-1] is None else None
    return Bounds(steps([-v for v in reverse]),
                  None if free is not None else steps(forward), free)


def geometry(T, times):
    """Integral of distance to the nearest sample, including both edges."""
    T = horizon(T)
    ts = sorted(set(map(number, times)))
    if not ts or ts[0] < 0 or ts[-1] > T:
        raise ValueError("need at least one sample in the horizon")
    return (ts[0]**2 + (T-ts[-1])**2)/2 + sum(
        (b-a)**2/4 for a, b in zip(ts, ts[1:]))
