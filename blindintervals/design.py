"""Causal scheduling of disjoint equal-duration exposures and sharp bin bounds."""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np


def envelopes(low, high, change=np.inf, peak=np.inf):
    """Tighten rate bands on equally spaced bins. Last axis is time.

    change bounds the adjacent difference of *bin means*. There is no
    within-bin interpolation. Empty rows are returned separately. A valid
    lower-only observation may have upper +inf.
    """
    low = np.asarray(low, dtype=float)
    high = np.asarray(high, dtype=float)
    if (low.shape != high.shape or low.ndim < 1 or low.shape[-1] == 0
            or np.any(~np.isfinite(low)) or np.any(np.isnan(high))
            or np.any(high == -np.inf) or not peak >= 0 or not change >= 0):
        raise ValueError("bad observation array or physical limit")
    lo = np.maximum(0., low)
    hi = np.minimum(peak, high)
    if np.isfinite(change):
        # This avoids cancellation between a small rate and a large i*change.
        for i in range(1, lo.shape[-1]):
            lo[..., i] = np.maximum(lo[..., i], lo[..., i-1]-change)
            hi[..., i] = np.minimum(hi[..., i], hi[..., i-1]+change)
        for i in range(lo.shape[-1]-2, -1, -1):
            lo[..., i] = np.maximum(lo[..., i], lo[..., i+1]-change)
            hi[..., i] = np.minimum(hi[..., i], hi[..., i+1]+change)
    contradiction = np.any(lo > hi+1e-9, axis=-1)
    return lo, hi, contradiction


def bounds(low, high, hours, change=np.inf, peak=np.inf):
    if not np.isfinite(hours) or hours <= 0:
        raise ValueError("invalid horizon")
    lo, hi, bad = envelopes(low, high, change, peak)
    return (np.where(bad, np.nan, hours * lo.mean(axis=-1)),
            np.where(bad, np.nan, hours * hi.mean(axis=-1)))


def reported(values, valid, radius=0):
    """Nondetection is coded zero only as a score center, never a hard upper."""
    if np.isnan(radius) or radius < 0:
        raise ValueError("invalid radius")
    values,valid = np.broadcast_arrays(np.asarray(values,dtype=float),np.asarray(valid,bool))
    if np.isposinf(radius):
        # Too few exchangeable groups for the desired calibration rank.
        return np.zeros(values.shape), np.full(values.shape,np.inf)
    if not np.isfinite(values[valid]).all():
        raise ValueError("nonfinite value on a usable retrieval")
    return (np.where(valid, np.maximum(0., values-radius), 0.),
            np.where(valid, values+radius, np.inf))


def width_at(successes, change, peak, radius=0.):
    """Worst width in sum-of-rates units, including the two outer gaps."""
    ids = np.flatnonzero(successes)
    if not len(ids):
        return len(successes)*peak
    d = np.min(abs(np.arange(len(successes))[:, None]-ids), axis=1)
    return np.minimum(peak, 2*(radius+change*d)).sum()


@dataclass(frozen=True)
class Plan:
    actions: np.ndarray
    expected: np.ndarray


@lru_cache(maxsize=32)
def plan(n, max_attempts, probability, change, peak, radius=0.):
    """Minimax for independent availability and a known report error radius.

    Costs are in sum-of-rates units. State (slot, attempts left, last+1)
    has paid for all bins through the most recent success, if any.
    """
    if (not 0 < max_attempts <= n or not 0 <= probability <= 1 or
            not 0 <= change < np.inf or not 0 <= peak < np.inf or
            not 0 <= radius < np.inf):
        raise ValueError("invalid design")
    w = np.minimum(peak, 2*(radius+change*np.arange(n+1)))
    prefix = np.cumsum(w)
    bridge = np.empty(n+1)
    for gap in range(1,n+1):
        j = np.arange(1,gap+1)
        bridge[gap] = w[np.minimum(j,gap-j)].sum()
    end = np.r_[n*peak, prefix[n-1::-1]-w[0]]
    # end[s+1] is the price of bins s+1,...,n-1 with no further successes.
    value = np.full((max_attempts+1,n+1), np.inf)
    value[0] = end
    action = np.zeros((n,max_attempts+1,n+1), dtype=bool)
    for i in reversed(range(n)):
        count = min(max_attempts,n-i)
        finish = np.r_[prefix[i],bridge[i:0:-1]]
        following = value.copy()
        fallback = following[0:count,:i+1]
        # All b-1 actions fit after an attempt. Infeasible waiting costs inf.
        attempt = probability*(finish[None,:]+following[0:count,i+1,None])
        attempt += (1-probability)*fallback
        wait = following[1:count+1,:i+1]
        action[i,1:count+1,:i+1] = attempt <= wait
        value[1:count+1,:i+1] = np.minimum(attempt,wait)
    return Plan(action, value[:,0].copy())


def schedule(strategy, available, scores, budget, uniform_draw, policy, trigger):
    """One paid attempt per selected slot. Only past outcomes may affect actions."""
    rows,n = available.shape
    if not 1 <= budget <= n or scores.shape != available.shape or uniform_draw.shape != available.shape:
        raise ValueError("invalid budget or trial arrays")
    mask = np.zeros_like(available, dtype=bool)
    ids = np.arange(rows)
    if strategy == "uniform":
        mask[:, ((np.arange(budget)+.5)*n/budget).astype(int)] = True
    elif strategy == "random":
        positions = np.argsort(uniform_draw,axis=1)[:,:budget]
        mask[ids[:,None],positions] = True
    elif strategy in ("stratified","trigger"):
        early = np.zeros(rows,dtype=bool)
        for j in range(budget):
            a,b = (j*n)//budget, ((j+1)*n)//budget
            if strategy == "stratified":
                slot = a+((b-a)*uniform_draw[:,j]).astype(int)
            else:
                slot = np.where(early,a,a+(b-a)//2)
            mask[ids,slot] = True
            if strategy == "trigger":
                early = ~available[ids,slot] | (scores[ids,slot] >= trigger)
    elif strategy == "adaptive":
        last = np.zeros(rows,dtype=int)
        left = np.full(rows,budget)
        for i in range(n):
            attempt = policy.actions[i,left,last]
            mask[:,i] = attempt
            left -= attempt
            last[attempt & available[:,i]] = i+1
    else:
        raise ValueError(strategy)
    if not np.all(mask.sum(axis=1)==budget):
        raise AssertionError("unequal attempt cost")
    return mask
