"""Expected worst-case widths and an executable next-attempt recommendation."""
import argparse
from functools import lru_cache
import json
import math

import numpy as np

from .design import plan
from .simulation import CAP, DELTA, HOURS, N
from .weather import weather_plan


def recommend(n, budget, probability, change, peak, radius=0., outcomes=""):
    """Replay policy decisions using S for success and X for a failed attempt."""
    if len(outcomes)>budget or set(outcomes)-{"S","X"}:
        raise ValueError("supply one S or X for each previous attempt")
    pi=plan(n,budget,probability,change,peak,radius)
    last=0
    attempts=[]
    for slot in range(n):
        if pi.actions[slot,budget-len(attempts),last]:
            if len(attempts)==len(outcomes):
                return attempts,slot
            if outcomes[len(attempts)]=="S":
                last=slot+1
            attempts.append(slot)
    if len(attempts)!=budget:
        raise AssertionError("policy underspent")
    return attempts,None


def recommend_weather(n, budget, change, peak, outcomes="", *, block=6,
                      prior=.35, bad=.25, fair=.95):
    """Replay availability-only decisions under independent weather blocks."""
    if len(outcomes)>budget or set(outcomes)-{"S","X"}:
        raise ValueError("supply one S or X for each previous attempt")
    pi=weather_plan(n,budget,change,peak,block,prior,bad,fair)
    attempts=[]
    last=0
    for slot in range(n):
        if slot%block==0:
            m,s=0,0
        if pi.actions[slot,m,s][budget-len(attempts),last]:
            if len(attempts)==len(outcomes):
                return attempts,slot
            m+=1
            if outcomes[len(attempts)]=="S":
                last=slot+1
                s+=1
            attempts.append(slot)
    if len(attempts)!=budget:
        raise AssertionError("policy underspent")
    return attempts,None


def expected_static(n,budget,probability,change,peak,radius=0.,random=False):
    """Exact expectation up to floating arithmetic, via nearest-success tails.

    At distance d we use the probability of no success within d-1 bins.
    For simple random sampling, the number of attempts inside is hypergeometric.
    """
    centers=((np.arange(budget)+.5)*n/budget).astype(int)
    used=np.zeros(n+1,int)
    used[centers+1]=1
    used=np.cumsum(used)
    @lru_cache(None)
    def no_success(r):
        if not random:
            return (1-probability)**r
        return sum(math.comb(r,j)*math.comb(n-r,budget-j)*(1-probability)**j
                   for j in range(max(0,budget-n+r),min(r,budget)+1))/math.comb(n,budget)
    cost=n*min(peak,2*radius)
    for d in range(1,n+1):
        w=peak if d==n else min(peak,2*(radius+change*d))
        increment=w-min(peak,2*(radius+change*(d-1)))
        if increment==0:
            continue
        for t in range(n):
            a,b=max(t-d+1,0),min(t+d,n)
            cost+=increment*no_success(b-a if random else int(used[b]-used[a]))
    return cost


def frontier():
    rows=[]
    for p in (.4,.7,1.):
        for radius in (0.,10.):
            dp=plan(N,24,p,DELTA,CAP,radius)
            last={}
            for k in range(1,25):
                d={"uniform":expected_static(N,k,p,DELTA,CAP,radius),
                   "random":expected_static(N,k,p,DELTA,CAP,radius,True),
                   "adaptive":dp.expected[k]}
                if d["adaptive"]>min(d.values())+1e-7:
                    raise AssertionError("static policy beats minimum")
                for rule,val in d.items():
                    width=val*HOURS/N
                    rows.append(dict(probability=p,error_radius=radius,attempts=k,
                        strategy=rule,expected_worst_width=width,
                        gain_vs_one_less=last.get(rule,CAP*HOURS)-width))
                    last[rule]=width
    return rows


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--slots",type=int,default=N)
    ap.add_argument("--hours",type=float,default=HOURS)
    ap.add_argument("--attempts",type=int,default=12)
    ap.add_argument("--probability",type=float,default=.7)
    ap.add_argument("--change",type=float,default=DELTA)
    ap.add_argument("--peak",type=float,default=CAP)
    ap.add_argument("--radius",type=float,default=0.)
    ap.add_argument("--outcomes",default="",help="S for a usable reading, X for missing")
    ap.add_argument("--weather",action="store_true",help="use block updating instead of --probability")
    ap.add_argument("--block",type=int,default=6,help="cells per independent weather block")
    ap.add_argument("--prior",type=float,default=.35,help="probability of a poor block")
    ap.add_argument("--bad",type=float,default=.25,help="retrieval probability in poor weather")
    ap.add_argument("--fair",type=float,default=.95,help="retrieval probability in fair weather")
    args=ap.parse_args()
    if not 0<args.hours<math.inf:
        ap.error("hours must be finite and positive")
    pars=args.slots,args.attempts,args.probability,args.change,args.peak,args.radius
    if args.weather:
        if args.radius!=0:
            ap.error("weather policy currently optimizes exact readings only")
        inputs=(args.slots,args.attempts,args.change,args.peak)
        weather=dict(block=args.block,prior=args.prior,bad=args.bad,fair=args.fair)
        past,i=recommend_weather(*inputs,args.outcomes,**weather)
        policy=weather_plan(*inputs,**weather)
    else:
        past,i=recommend(*pars,args.outcomes)
        policy=plan(*pars)
    width=policy.expected[args.attempts]*args.hours/args.slots
    print(json.dumps(dict(attempted_zero_based=past,next_slot=i,
         next_window_hours=None if i is None else [j*args.hours/args.slots for j in (i,i+1)],
         initial_expected_worst_width_kg=width),indent=2))
