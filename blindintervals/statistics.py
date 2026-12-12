"""Intervals for explicit comparison. Group scores are maxima, not row replicates."""
from functools import lru_cache
import math

import numpy as np

ALPHA=.1


def radius(scores, groups, alpha=ALPHA):
    z = np.asarray(scores,float)
    groups=np.asarray(groups)
    if z.shape!=groups.shape or z.ndim!=1 or not 0<alpha<1 or np.any(np.isnan(z)):
        raise ValueError("calibration inputs")
    ids,idx=np.unique(groups,return_inverse=True)
    v=np.full(len(ids),-np.inf)
    np.maximum.at(v,idx,z)
    rank=math.ceil((len(v)+1)*(1-alpha))
    if rank>len(v):
        return np.inf
    return float(np.sort(v)[rank-1])


def readout(x, mask):
    valid = x.live & mask
    m = valid.sum(axis=1)
    totals = (x.scores*valid).sum(axis=1)
    avg = totals/np.maximum(m,1)
    # Constant-edge interpolation and linear interpolation inside the span
    # integrate to nearest-neighbour weights on a regular grid.
    n = x.y.shape[1]
    j = np.arange(n)[None,:]
    left = np.maximum.accumulate(np.where(valid,j,-2*n),axis=1)
    right = np.minimum.accumulate(np.where(valid,j,3*n)[:,::-1],axis=1)[:,::-1]
    near = np.clip(np.where(j-left<=right-j,left,right),0,n-1)
    nn = np.take_along_axis(x.scores,near,axis=1)
    midpoint = (left+right==2*j) & (left>=0) & (right<n)
    other = np.take_along_axis(x.scores,np.minimum(n-1,right),axis=1)
    nn = np.where(midpoint,(nn+other)/2,nn)
    # Explicit zero prediction when no estimate was available. Interval
    # methods below abstain or return the entire peak range in that case.
    return valid,m,avg*x.hours,np.where(m>0,nn.mean(axis=1)*x.hours,0.)


@lru_cache(maxsize=None)
def _bootstrap_counts(m):
    """A fixed common set of resampling weights per sample size."""
    return np.random.default_rng(703+m).multinomial(m,np.full(m,1/m),size=399)/m


def baselines(x, mask, peak, conformal, allow_design):
    valid,m,avg,interp=readout(x,mask)
    maximum=x.hours*peak
    residual = x.scores*x.hours-avg[:,None]
    se = np.sqrt((np.where(valid,residual**2,0)).sum(1)/np.maximum(m*(m-1),1))
    half=1.6448536269514722*se
    a = np.where(m>=2,np.maximum(0,avg-half),0.)
    b = np.where(m>=2,avg+half,maximum)
    yield "gaussian",a,b,avg
    a,b=np.zeros(len(m)),np.full(len(m),maximum,dtype=float)
    for k in np.unique(m[m>=2]):
        ids=np.flatnonzero(m==k)
        vals=x.scores[ids][valid[ids]].reshape(-1,k)*x.hours
        samples=np.einsum("ij,kj->ik",vals,_bootstrap_counts(int(k)))
        a[ids],b[ids]=np.quantile(samples,[.05,.95],axis=1)
    yield "bootstrap",a,b,avg
    if allow_design:
        # Original Hoeffding-Serfling bound. Exact if the entire frame is read.
        n=x.y.shape[1]
        half=maximum*np.sqrt((1-(m-1)/n)*np.log(2/ALPHA)/(2*np.maximum(m,1)))
        half=np.where(m==n,0.,half)
        yield "serfling",np.maximum(0,avg-half),np.minimum(maximum,avg+half),avg
    # Calibrated by whole, separate histories (grouped by day on real traces).
    yield "conformal",np.maximum(interp-conformal,0),interp+conformal,interp


def metrics(truth, a, b, point, ref=None):
    """Empty sets count as failures. Width is conditional on a nonempty answer."""
    bad=np.isnan(a) | np.isnan(b) | (b<a-1e-8)
    valid=~bad
    low=valid & (b<truth-1e-8)
    high=valid & (a>truth+1e-8)
    miss=bad|low|high
    width=b-a
    estimate=valid & np.isfinite(point)
    residual=np.abs(truth-point)
    out=dict(n=len(truth),empty=int(bad.sum()),below_truth=int(low.sum()),
             above_truth=int(high.sum()),excluded=int(miss.sum()),
             coverage=(~miss).mean(),finite_width=int(np.isfinite(width[valid]).sum()),
             mean_width=width[valid].mean() if valid.any() else np.nan,
             median_width=np.median(width[valid]) if valid.any() else np.nan,
             mean_absolute_error=residual[estimate].mean() if estimate.any() else np.nan,
             point_n=int(estimate.sum()))
    if ref is not None:
        left,right=ref
        out.update(reference_all=(valid & (a<=left+1e-8)&(b>=right-1e-8)).mean(),
                   reference_any=(valid & (a<=right+1e-8)&(b>=left-1e-8)).mean())
    return out
