"""Transparent counterfactual histories and observation processes. No fitted POD."""
from dataclasses import dataclass
import numpy as np

N = 60
HOURS = 24.
CAP = 100.
DELTA = 8.


@dataclass
class Trial:
    y: np.ndarray
    live: np.ndarray
    scores: np.ndarray
    draws: np.ndarray
    groups: np.ndarray
    hours: float

    @property
    def mass(self):
        return self.y.mean(axis=1)*self.hours


def histories(size, seed, abrupt=False):
    """Means of adjacent linear knots or, under shift, rectangular pulses."""
    rng = np.random.default_rng(seed)
    t = np.arange(N+1)
    nodes = np.zeros((size, N+1))
    # 0-4 candidate pulses per site, with occasional completely blank sites.
    count = rng.integers(0,5,(size,1))
    for i in range(4):
        center = rng.uniform(0,N,(size,1))
        height = rng.uniform(5,CAP,(size,1))
        if abrupt:
            halfwidth = rng.uniform(.5,4,(size,1))
            pulse = height*(np.abs(t-center)<=halfwidth)
        else:
            pulse = np.maximum(0, height-DELTA*np.abs(t-center))
        nodes = np.maximum(nodes,pulse*(count>i))
    return nodes[:,:-1] if abrupt else (nodes[:,1:]+nodes[:,:-1])/2


def observe(data, mode, seed, repeats=1):
    """One common realization supplies all policies and budgets."""
    y = np.repeat(data["y"], repeats, axis=0)
    g = np.repeat(data["groups"], repeats)
    rng = np.random.default_rng(seed)
    draws = rng.random(y.shape)
    if mode=="perfect":
        live = np.ones(y.shape,bool)
        score = y
    elif mode=="outages":
        live = rng.random(y.shape)<.7
        score = y
    elif mode in ("dependent","shift","clustered"):
        # A shared weather state every six slots and a shared site bias.
        weather = rng.random((len(y),N//6)).repeat(6,axis=1)
        bad = weather < (.7 if mode=="shift" else .35)
        live = rng.random(y.shape)<np.where(bad,.25,.95)
        p = np.where(y>0, (1-np.exp(-y/18))*np.where(bad,.6,.98),.03)
        hit = rng.random(y.shape)<p
        multiplier = np.exp(rng.normal(0,.16,(len(y),1))+rng.normal(0,.12,y.shape))
        score = np.where(hit,np.where(y>0, y*multiplier, rng.uniform(4,20,y.shape)),0.)
    else:
        raise ValueError(mode)
    if mode=="clustered":
        score=y
    # Placeholder at unavailable positions is never passed as an exact reading.
    return Trial(y,live,np.where(live, score,0),draws,g,data["hours"])


def synthetic(size, seed, abrupt=False):
    return dict(y=histories(size, seed, abrupt),groups=np.arange(size),hours=HOURS)


def audit_channel(x):
    a=x.live
    release,hit=x.y>0,x.scores>0
    return dict(potential=int(a.size),missing=int((~a).sum()),
                tp=int((a&release&hit).sum()),fp=int((a&~release&hit).sum()),
                tn=int((a&~release&~hit).sum()),fn=int((a&release&~hit).sum()),
                live_rate=a.mean(),zero_histories=int((~release.any(axis=1)).sum()),
                adjacent_live_corr=float(np.corrcoef(a[:,1:].ravel(),a[:,:-1].ravel())[0,1]))
