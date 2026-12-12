"""Sequential design for unobserved independent weather blocks.

The rule conditions on past availability bits only. The finite state is
(slot, budget, last success, attempts this block, successes this block).
"""
from functools import lru_cache
import numpy as np

from .design import Plan


def predictive(m, s, prior, bad, fair):
    """Probability of obtaining the next reading given this block's record."""
    cloudy = prior*bad**s*(1-bad)**(m-s)
    clear = (1-prior)*fair**s*(1-fair)**(m-s)
    return (cloudy*bad+clear*fair)/(cloudy+clear)


@lru_cache(maxsize=4)
def weather_plan(n, budget, change, peak, block=6, prior=.35, bad=.25, fair=.95):
    if (not 0<budget<=n or not 0<block<=n or not 0<bad<1 or not 0<fair<1
            or not 0<=prior<=1 or not 0<=peak<np.inf or not 0<=change<np.inf):
        raise ValueError("invalid weather model")
    w=np.minimum(peak,2*change*np.arange(n+1))
    tail=np.r_[n*peak,np.cumsum(w)[n-1::-1]]
    bridge=np.zeros(n+1)
    for gap in range(1,n+1):
        indices=np.arange(1,gap+1)
        bridge[gap]=w[np.minimum(indices,gap-indices)].sum()
    terminal=np.full((budget+1,n+1),np.inf)
    terminal[0]=tail
    later={(0,0):terminal}
    actions={}
    for i in reversed(range(n)):
        reset=(i+1)%block==0 or i+1==n
        finish=np.r_[w[:i+1].sum(),bridge[i:0:-1]]
        now={}
        b=min(budget,n-i)
        for m in range(i%block+1):
            for s in range(m+1):
                p=predictive(m,s,prior,bad,fair)
                skip=later[(0,0) if reset else (m,s)]
                win=later[(0,0) if reset else (m+1,s+1)]
                fail=later[(0,0) if reset else (m+1,s)]
                cost=p*(win[:b,i+1,None]+finish[None,:])+(1-p)*fail[:b,:i+1]
                wait=skip[1:b+1,:i+1]
                val=terminal.copy()
                val[1:b+1,:i+1]=np.minimum(cost,wait)
                action=np.zeros_like(val,bool)
                action[1:b+1,:i+1]=cost<=wait
                now[m,s]=val
                actions[i,m,s]=action
        later=now
    return Plan(actions,later[0,0][:,0].copy())


def weather_schedule(live,budget,pi,block=6):
    rows,n=live.shape
    last=np.zeros(rows,int)
    left=np.full(rows,budget)
    mask=np.zeros_like(live,bool)
    for i in range(n):
        if i%block==0:
            m,s=np.zeros(rows,int),np.zeros(rows,int)
        take=np.zeros(rows,bool)
        for a in range(i%block+1):
            for v in range(a+1):
                idx=(m==a)&(s==v)
                take[idx]=pi.actions[i,a,v][left[idx],last[idx]]
        success=take&live[:,i]
        mask[:,i]=take
        left-=take
        last[success]=i+1
        m+=take
        s+=success
    if np.any(left):
        raise AssertionError("unspent weather budget")
    return mask
