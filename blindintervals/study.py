"""Replay the fixed research design. Results are aggregate, never source rows."""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

from . import events
from .policy import frontier
from .weather import weather_plan, weather_schedule
from .design import bounds, plan, reported, schedule
from .references import load_meters, metec
from .simulation import CAP, DELTA, N, observe, synthetic, audit_channel
from .statistics import baselines, metrics, radius, readout

STRATEGIES=("uniform","random","stratified","trigger","adaptive")
BUDGETS=(4,8,12,16,20,24)


def convert(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)


def save_json(out, name, values):
    (out/name).write_text(json.dumps(values,indent=2,sort_keys=True,allow_nan=False,
                                      default=convert)+"\n")


def save_rows(out,name,rows):
    columns=list(dict.fromkeys(k for row in rows for k in row))
    with (out/name).open("w",newline="") as dst:
        w=csv.DictWriter(dst,fieldnames=columns,lineterminator="\n")
        w.writeheader()
        for record in rows:
            w.writerow({k:("" if np.isnan(v) else format(v,".10g"))
                        if isinstance(v,(float,np.floating)) else v for k,v in record.items()})


def assumptions(y, peak, change):
    return (y.max(axis=1)<=peak+1e-8) & (np.abs(np.diff(y,axis=1)).max(axis=1)<=change+1e-8)


def limits(x, taken, change, peak, reported_radius=None):
    lo,hi=reported(x.y if reported_radius is None else x.scores,taken,
                   0 if reported_radius is None else reported_radius)
    return bounds(lo,hi,x.hours,change,peak)


def interval_row(x, ab, premise, ref=None):
    a,b=ab
    center=np.where(np.isfinite(b),(a+b)/2,np.nan)
    m=metrics(x.mass,a,b,center,ref)
    m["premise_violations"]=int((~premise).sum())
    failed=np.isnan(a)|(x.mass<a-1e-8)|(x.mass>b+1e-8)
    if (failed & premise).any():
        raise AssertionError("false exclusion under satisfied physical premises")
    m["excluded_with_valid_premise"]=int((failed & premise).sum())
    return m


def reference_stress(data, reps):
    y=data["y"]
    if "sigma" in data:
        lo,hi=np.maximum(0,y-1.96*data["sigma"]),y+1.96*data["sigma"]
    elif "low" in data:
        lo,hi=data["low"],data["high"]
    else:
        return None
    return tuple(np.repeat(v.mean(1)*data["hours"],reps) for v in (lo,hi))


def check_mask(name,test,peak,change):
    # Exact paid visits, clustered around both edges or spread over the horizon.
    rows=[]
    x=observe(test,"perfect",811)
    for label,idx in [("middle_gap",np.r_[0:15,45:60]),("every_second",np.arange(1,60,2))]:
        mask=np.zeros_like(x.live)
        mask[:,idx]=True
        _,_,avg,interp=readout(x,mask)
        for method,L,C in (("peak",np.inf,peak),("change",change,np.inf),("joint",change,peak)):
            status=interval_row(x,limits(x,mask,L,C),assumptions(x.y,C,L))
            rows.append(dict(dataset=name,mask=label,attempts=30,method=method,
                     expansion_mae=np.mean(abs(x.mass-avg)),interpolation_mae=np.mean(abs(x.mass-interp)),
                     **status))
    return rows


def stress_limits(name,test,peak,change):
    x=observe(test,"perfect",812)
    rows=[]
    for budget in (4,12,24):
        mask=schedule("uniform",x.live,x.scores,budget,x.draws,None,0)
        for limit in ("peak","change"):
            for factor in (.1,.25,.5,.75,1,1.25,1.5,2,4):
                L,C=(change*factor,np.inf) if limit=="change" else (np.inf,peak*factor)
                ok=assumptions(x.y,C,L)
                a,b=limits(x,mask,L,C)
                m=interval_row(x,(a,b),ok)
                rows.append(dict(dataset=name,attempts=budget,limit=limit,factor=factor,
                    value=peak*factor if limit=="peak" else change*factor,
                    undetected_premise_failures=int((~ok&np.isfinite(a)).sum()),
                    silent_exclusions=m["excluded"]-m["empty"],**m))
    return rows


def summary_gain(data):
    previous={}
    for row in data:
        k=row["dataset"],row["channel"],row["strategy"],row["method"]
        if k in previous:
            prev=previous[k]
            cost=row["attempts"]-prev["attempts"]
            if np.isfinite(prev["mean_width"]) and np.isfinite(row["mean_width"]):
                row["width_gain_per_attempt"]=(prev["mean_width"]-row["mean_width"])/cost
            row["mae_gain_per_attempt"]=(prev["mean_absolute_error"]-row["mean_absolute_error"])/cost
            row["from_attempts"]=prev["attempts"]
        previous[k]=row


def run_trials(name,train,test,mode,peak,change,repeats,seed):
    """First generate sensor records, then give each policy its permitted past."""
    x=observe(test,mode,seed,repeats)
    calmode="dependent" if mode=="shift" else mode
    cal=observe(train,calmode,seed+1)
    test_ref=reference_stress(test,repeats)
    probability=1. if mode=="perfect" else .7
    dp=plan(N,max(BUDGETS),probability,change,peak)
    rows,parts,paired=[],[],[]
    bounded=assumptions(x.y,peak,change)
    base=(name.startswith("sim") or name.startswith("abrupt"))
    # A common error radius protects every adaptively chosen report. The
    # error score is zero on an unavailable slot (it imposes no constraint).
    noisy=mode in ("dependent","shift")
    if not noisy:
        for cohort in (cal,x):
            np.testing.assert_array_equal(cohort.y[cohort.live],cohort.scores[cohort.live])
    if noisy:
        err=np.max(np.where(cal.live,abs(cal.scores-cal.y),0.),axis=1)
        q=radius(err,cal.groups)
    else:
        q=0.
    strategies=STRATEGIES
    if mode in ("clustered","dependent","shift"):
        weather=weather_plan(N,max(BUDGETS),change,peak)
        strategies=STRATEGIES+("weather",)
    for k in BUDGETS:
        widths={}
        for strategy in strategies:
            def choose(t):
                if strategy=="weather":
                    return weather_schedule(t.live,k,weather)
                return schedule(strategy,t.live,t.scores,k,t.draws,dp,.25*peak)
            mask,cm=choose(x),choose(cal)
            live=mask & x.live
            cv=readout(cal,cm)[3]
            conf=radius(abs(cal.mass-cv),cal.groups)
            key=dict(dataset=name,channel=mode,strategy=strategy,attempts=k,
                     histories=len(test["y"]),groups=len(np.unique(test["groups"])),
                     repetitions=repeats,mean_retrieved=live.sum(1).mean(),
                     no_retrieval=int((~live.any(axis=1)).sum()))
            for model,a,b,p in baselines(x,mask,peak,conf,
                                    strategy=="random" and mode in ("perfect","outages")):
                rows.append(dict(**key,method=model,**metrics(x.mass,a,b,p,test_ref),
                                 calibration_radius=conf if model=="conformal" else None))
            covered=np.all(~live | (abs(x.scores-x.y)<=q+1e-8),axis=1)
            report_band=reported(x.scores,live,q)
            for model,L,C in (("peak",np.inf,peak),("change",change,np.inf),
                              ("joint",change,peak)):
                premise=assumptions(x.y,C,L)&covered
                a,b=bounds(*report_band,x.hours,L,C)
                rows.append(dict(**key,method=model,**interval_row(x,(a,b),premise,test_ref),
                                 calibration_radius=q))
                if model=="joint":
                    final=b-a
            if noisy:
                # This protection is policy-specific and cannot survive switching
                # designs after seeing results. It uses a distinct calibration set.
                selected_q=radius(np.max(np.where(cm & cal.live,abs(cal.scores-cal.y),0.),
                                         axis=1),cal.groups)
                sim_good=np.all(~live|(abs(x.scores-x.y)<=selected_q+1e-8),axis=1)
                selected=limits(x,live,change,peak,selected_q)
                rows.append(dict(**key,method="joint_selected",
                                 **interval_row(x,selected,sim_good&bounded,test_ref),
                                 calibration_radius=selected_q,
                                 selected_anchor_coverage=sim_good.mean()))
            # Distinguish absence of retrieval and imprecision at valid slots.
            # Nested-width attribution is valid on the simultaneous good event.
            if base or mode!="perfect":
                a0,b0=limits(x,mask,change,peak)
                a1,b1=limits(x,live,change,peak)
                good=bounded&covered
                w0,w1,w2=[v[good] for v in (b0-a0,b1-a1,final)]
                if (np.any(w1<w0-1e-7) or np.any(w2<w1-1e-7) or
                    not np.isfinite(w2).all()):
                    raise AssertionError("non-nested decomposition")
                whole=np.all(~x.live | (abs(x.scores-x.y)<=q+1e-8),axis=1)
                if good.any():
                    parts.append(dict(**key,n=len(x.y),attributed=int(good.sum()),
                        anchor_coverage=covered.mean(),all_slot_coverage=whole.mean(),
                        sampling=w0.mean(),retrieval=(w1-w0).mean(),detector=(w2-w1).mean(),
                        total=w2.mean(),radius=q))
            if bounded.all() and not noisy:
                if not np.all(np.isfinite(final)):
                    raise AssertionError("invalid paired comparison")
                widths[strategy]=final
        if widths:
            for alt in strategies[1:]:
                diff=widths["uniform"]-widths[alt]
                bygroup=np.array([diff[x.groups==g].mean() for g in np.unique(x.groups)])
                paired.append(dict(dataset=name,channel=mode,attempts=k,alternative=alt,
                   n_groups=len(bygroup),mean_advantage_kg=diff.mean(),
                   equal_group_advantage_kg=bygroup.mean(),
                   se_group_mean=bygroup.std(ddof=1)/math.sqrt(len(bygroup)),
                   fraction_strictly_narrower=(diff>1e-8).mean()))
    return rows,parts,paired


def restricted_sensitivity(training, test):
    """Uniform 12-visit check after removing mismatch days from both cohorts."""
    def clean(d):
        return {k:(v[d["consistent"]] if isinstance(v,np.ndarray) else v) for k,v in d.items()}

    source, holdout=clean(training),clean(test)
    D=float(np.abs(np.diff(source["y"])).max())
    C=float(source["rawpeak"].max())
    cal=observe(source,"perfect",651)
    x=observe(holdout,"perfect",650)
    def uniform(z):
        return schedule("uniform",z.live,z.scores,12,z.draws,None,0)
    r=radius(abs(cal.mass-readout(cal,uniform(cal))[3]),cal.groups)
    mask=uniform(x)
    est=readout(x,mask)[3]
    rank_result=metrics(x.mass,np.maximum(0,est-r),est+r,est)
    joint_result=interval_row(x,limits(x,mask,D,C),assumptions(x.y,C,D))
    return dict(peak=C,change=D,n_train=len(cal.y),n_test=len(x.y),radius=r,
                joint=joint_result,rank=rank_result)


def run(out,raw,blocks,synthetic_only=False):
    out.mkdir(exist_ok=True,parents=True)
    reference_summaries={}
    cal=synthetic(600,307)
    sim=synthetic(1200,308)
    shift=synthetic(1200,308,abrupt=True)
    suites=[("simulation",cal,sim,CAP,DELTA,1,637),
            ("abrupt",cal,shift,CAP,DELTA,1,641)]
    if not synthetic_only:
        meters,reference_summaries["arizona"]=load_meters(blocks)
        a,reference_summaries["metec22"]=metec(raw,2022)
        b,reference_summaries["metec23"]=metec(raw,2023)
        training,holdout=meters["900_10"],meters["900_11"]
        # Publish the consequences of transferring a historical limit.
        L=float(np.quantile(np.abs(np.diff(training["y"])).max(axis=1),.9,method="higher"))
        C0=float(reference_summaries["metec22"]["peak_listed"])
        L0=float(np.abs(np.diff(a["y"])).max())
        reference_summaries["metec23"]["transfer"] = dict(
            above_original=int((b["rawpeak"]>C0).sum()),
            above_cell=int((b["y"].max(1)>C0).sum()),
            above_change=int((np.abs(np.diff(b["y"])).max(1)>L0).sum()),
            cell_model_violations=int((~assumptions(b["y"],C0,L0)).sum()))
        c={k:(v[b["consistent"]] if isinstance(v,np.ndarray) else v) for k,v in b.items()}
        suites += [("arizona",training,holdout,2000.,L,32,645),
                   ("metec",a,b,C0,L0,32,650),("metec_complete",a,c,C0,L0,32,650)]
        reference_summaries["metec_restricted_both"]=restricted_sensitivity(a,b)
        save_json(out,"references.json",reference_summaries)
        save_json(out,"events.json",events.analyze(raw))
    channels,params,rows,parts,paired,masks,stress={},{},[],[],[],[],[]
    for name,train,test,peak,change,reps,seed in suites:
        params[name]=dict(peak=peak,change=change,hours=test["hours"],
            train=len(train["y"]),test=len(test["y"]),repetitions=reps,seed=seed)
        masks.extend(check_mask(name,test,peak,change))
        stress.extend(stress_limits(name,test,peak,change))
        modes={"simulation":["perfect","outages","clustered","dependent"],"abrupt":["perfect","shift"],
               "arizona":["perfect","outages"],"metec":["perfect"],
               "metec_complete":["perfect"]}[name]
        for mode in modes:
            print(name,mode,flush=True)
            if mode in ("dependent","shift"):
                channels[name]=audit_channel(observe(test,mode,seed))
            r,p,m=run_trials(name,train,test,mode,peak,change,reps,seed)
            rows.extend(r)
            parts.extend(p)
            paired.extend(m)
    if not synthetic_only:
        hour=meters["3600_all"]
        masks.extend(check_mask("arizona_hour",hour,2000.,4*L))
        masks.extend(check_mask("arizona_hour_november",meters["3600_11"],2000.,4*L))
    summary_gain(rows)
    save_rows(out,"frontier.csv",frontier())
    save_json(out,"assumptions.json",params)
    save_json(out,"channels.json",channels)
    for file,d in [("policy.csv",rows),("widths.csv",parts),("paired.csv",paired),
                   ("mask.csv",masks),("stress.csv",stress)]:
        save_rows(out,file,d)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--synthetic-only",action="store_true")
    p.add_argument("--raw",type=Path,default=Path("work/raw"))
    p.add_argument("--blocks",type=Path,default=Path("work/blocks"))
    p.add_argument("--out",type=Path,default=Path("results"))
    args=p.parse_args()
    if args.synthetic_only and args.out==Path("results"):
        args.out=Path("work/synthetic")
    run(args.out,args.raw,args.blocks,args.synthetic_only)
