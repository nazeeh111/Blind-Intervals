"""Exact sparse-error model for a finite list of *available* rate bands."""
from dataclasses import dataclass
from itertools import combinations
from typing import Literal

from .certificates import Infeasible, lipschitz, windows, horizon, nonnegative, number


@dataclass(frozen=True)
class Report:
    time: object
    low: object
    high: object
    kind: Literal["detection","negative","unavailable"]


def compatible(T, reports, false_alarms=0, misses=0, *, slope=None, cap=None):
    """Union over allowed violations. Do not take the hull.

    Each present detection or negative supplies a proposed hard band when
    correct. An allowed faulty report drops the entire band. A negative
    with high=None is uninformative unless it has a nonzero lower bound.
    Unavailable attempts never supply a constraint or spend a fault.
    The caller must independently justify the proposed bands and budgets.
    """
    T=horizon(T)
    groups={"detection":[], "negative":[]}
    for report in reports:
        if nonnegative(report.time)>T:
            raise ValueError("time after horizon")
        if report.kind=="unavailable":
            continue
        if report.kind not in groups:
            raise ValueError("unknown report kind")
        # Malformed records must not become candidate physical histories.
        a=number(report.low)
        b=None if report.high is None else number(report.high)
        if b is not None and a>b:
            raise ValueError("reversed report band")
        groups[report.kind].append((report.time,a,b))

    def retained(points,budget):
        if type(budget) is not int or budget<0:
            raise ValueError("fault budgets must be nonnegative integers")
        # When at most b are false, a history must satisfy at least n-b.
        return combinations(points,max(0,len(points)-budget))

    intervals=[]
    alarms=retained(groups["detection"],false_alarms)
    for p in alarms:
        for n in retained(groups["negative"],misses):
            try:
                pair=(windows(T,points=p+n,cap=cap) if slope is None
                      else lipschitz(T,p+n,slope,cap)).totals
                intervals.append(pair)
            except Infeasible:
                continue
    result=[]
    for a,b in sorted(intervals,key=lambda x:x[0]):
        if not result or (result[-1][1] is not None and result[-1][1]<a):
            result.append((a,b))
        else:
            lower,upper=result[-1]
            result[-1]=(lower,None if b is None or upper is None else max(b,upper))
    if not result:
        raise Infeasible("no history even with the stated fault budgets")
    return tuple(result)
