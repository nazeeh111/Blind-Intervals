"""Keep opportunity, response, detection and quantification denominators apart."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
import math

import numpy as np
from .archives import table


def numeric(text):
    try:
        v = float(text)
    except (ValueError,TypeError):
        return None
    if not math.isfinite(v) or v < 0:
        raise ValueError("unexpected numerical rate")
    return v


@dataclass(frozen=True)
class Response:
    day: str
    event: tuple
    team: str
    status: str
    truth: float | None
    a: float | None
    b: float | None
    estimate: float | None
    use_quant: bool

    @property
    def valid(self):
        return self.status in ("TP","TN","FP","FN")


def classify(truth, estimate):
    if truth is None:
        return "truth_unknown"
    if estimate is None:
        return "response_unknown"
    return ("TP" if estimate else "FN") if truth else ("FP" if estimate else "TN")


def early(rows):
    out = []
    for r in rows:
        if r["UnblindingStage"]!="1":
            continue
        label = r["tc_Classification"]
        t = datetime.fromisoformat(r["Stanford_timestamp"])
        y,a,b = [numeric(r[f"cr_kgh_CH4_{name}300"]) for name in ("mean","lower","upper")]
        estimate = numeric(r["FacilityEmissionRate"])
        if label not in ("FR","NT") and classify(y,estimate)!=label:
            raise ValueError("2021 code disagrees with rate fields")
        if y is not None and not 0<=a<=y<=b:
            raise ValueError("bad archived reference band")
        out.append(Response(str(t.date()),(t,r["Satellite"]),r["Team"],label,y,a,b,
                            estimate, True))
    return out


def later(rows, accept_gas_zero=True):
    out = []
    for r in rows:
        if r["UnblindingStage"]!="1":
            continue
        t = datetime.strptime(r["DateTime (UTC)"],"%m/%d/%y %H:%M")
        y,s = numeric(r["ch4_kgh_mean"]), numeric(r["ch4_kgh_sigma"])
        if y is None and accept_gas_zero and numeric(r["gas_kgh_mean"])==0:
            y=s=0.
        a,b = ((max(0,y-1.96*s),y+1.96*s) if y is not None and s is not None else (None,None))
        estimate = numeric(r["FacilityEmissionRate"])
        qc = r["QC"]
        status = classify(y,estimate) if qc=="OK" else "qc_"+qc
        # Do not score the late WorldView quantification as blind.
        quant = (r["Team"],r["Satellite"])!=("LARS","WorldView 3")
        out.append(Response(str(t.date()),(t,r["Satellite"]),r["Team"],status,y,a,b,
                            estimate,quant))
    return out


def count(rows):
    return dict(Counter(r.status for r in rows))


def summary(rows):
    valid = [r for r in rows if r.valid]
    if len(set((r.event,r.team) for r in rows))!=len(rows):
        raise ValueError("ambiguous duplicate team responses")
    groups = defaultdict(list)
    for r in valid:
        groups[r.event].append(r)
    positives, blanks = [], []
    for group in groups.values():
        if len(set(r.truth>0 for r in group))!=1:
            raise ValueError("inconsistent release indicator")
        frac = np.mean([r.estimate>0 for r in group])
        (positives if group[0].truth else blanks).append(frac)
    # Reported overpass minutes can differ across teams. Check an alternative
    # grouping to quantify, without claiming to solve, identity ambiguity.
    day_groups=defaultdict(list)
    for r in valid:
        day_groups[r.day,r.event[1]].append(r)
    alt=[]
    for g in day_groups.values():
        if len(set(r.truth>0 for r in g))!=1:
            raise ValueError("mixed release status within a satellite-day")
        if len(set(r.team for r in g))!=len(g):
            raise ValueError("repeated scorable team in a satellite-day")
        if g[0].truth:
            alt.append(np.mean([r.estimate>0 for r in g]))
    by_satellite_day=dict(groups=len(day_groups),positive=len(alt),
        blanks=len(day_groups)-len(alt),any_positive=sum(z>0 for z in alt),
        mixed=sum(0<z<1 for z in alt),equal_group_tpr=np.mean(alt),
        multiple_times=sum(len({r.event[0] for r in g})>1 for g in day_groups.values()))
    cp = count(valid)
    tp,fn,fp,tn = [cp.get(k,0) for k in ("TP","FN","FP","TN")]
    quant = [r for r in valid if r.status=="TP" and r.use_quant]
    # Sensitivity to correlation within day, including repeated teams/imagery.
    days = sorted(set(r.day for r in valid))
    by_day = np.array([[sum(r.status==k and r.day==d for r in valid) for k in
                        ("TP","FN","FP","TN")] for d in days])
    rng = np.random.default_rng(20261211)
    res = by_day[rng.integers(0,len(days),(3000,len(days)))].sum(axis=1)
    ok = res[:,0]+res[:,1]>0
    q = np.quantile(res[ok,0]/res[ok,:2].sum(1),[.05,.95])
    sensitivity=[]
    for threshold in (0,100,500,1000):
        nd = [r for r in valid if r.estimate==0 and r.a is not None]
        sensitivity.append(dict(threshold=threshold, scored=len(nd),
            guaranteed_conflicts_if_bands_hold=sum(r.a>threshold for r in nd),
            nominal_conflicts=sum(r.truth>threshold for r in nd),
            possible_conflicts=sum(r.b>threshold for r in nd)))
    return dict(attempt_rows=len(rows),all_events=len(set(r.event for r in rows)),
        counts=count(rows),valid=len(valid), valid_days=len(days),
        satellite_day_sensitivity=by_satellite_day,
        positive_events=len(positives),blank_events=len(blanks),
        valid_events=len(groups),release_response_tpr=tp/(tp+fn),
        blank_response_fpr=fp/(fp+tn) if fp+tn else None,
        release_event_equal_tpr=np.mean(positives),
        events_any_tp=sum(x>0 for x in positives),
        events_mixed=sum(0<x<1 for x in positives),
        events_any_fp=sum(x>0 for x in blanks), nd_sensitivity=sensitivity,
        tpr_day_resample_90=q.tolist(),tpr_resamples_without_release=int((~ok).sum()),
        quant_n=len(quant),positive_mae=np.mean([abs(r.estimate-r.truth) for r in quant]),
        positive_mape=np.mean([abs(r.estimate-r.truth)/r.truth for r in quant]),
        per_instrument={k:count([r for r in rows if r.event[1]==k])
                        for k in sorted(set(r.event[1] for r in rows))})


def transfer(train, test):
    """Stress a detector error radius trained only on an earlier campaign."""
    def event_scores(rows, band):
        groups=defaultdict(list)
        for r in rows:
            if not r.valid or not r.use_quant or r.a is None:
                continue
            z=max(abs(r.a-r.estimate),abs(r.b-r.estimate)) if band else abs(r.truth-r.estimate)
            groups[r.event].append(z)
        return np.array([max(v) for v in groups.values()])
    out={}
    for band in [False, True]:
        cal,hold=event_scores(train,band),event_scores(test,band)
        rank=math.ceil(.9*(len(cal)+1))
        if rank>len(cal):
            raise ValueError("too few calibration events")
        radius=float(np.sort(cal)[rank-1])
        out["band" if band else "nominal"]=dict(calibration_events=len(cal),rank=rank,
            radius=radius,heldout_events=len(hold),excluded=int((hold>radius).sum()),
            coverage=float((hold<=radius).mean()))
    return out


def analyze(raw):
    a=early(table(raw,"matchedDF_Satellites_230130.csv"))
    second=table(raw,"satellites22.csv")
    b=later(second)
    # Published counts (article and preprint), never expanded to invented rows.
    rel,blank,imaged_rel,imaged_blank=481,265,393,233
    responses, analyst, protocol=2259,488,21
    tp,tn,fn,fp=689,547,443,71
    if responses-analyst-protocol!=tp+tn+fn+fp or rel+blank!=746:
        raise ValueError("preprint reconciliation")
    publication=dict(releases=rel,blanks=blank,imaged_release=imaged_rel,imaged_blank=imaged_blank,
        event_acquisition_difference=imaged_rel/rel-imaged_blank/blank,
        responses=responses,analyst_filtered=analyst,protocol_filtered=protocol,
        tp=tp,tn=tn,fp=fp,fn=fn,valid=tp+tn+fp+fn,positive_unquantified=7,
        response_tpr=tp/(tp+fn),response_fpr=fp/(fp+tn))
    return dict(published_counts=publication, satellite_2021=summary(a),
                satellite_2022=summary(b), satellite_2022_direct_ch4=summary(later(second,False)),
                transfer_2021_to_2022=transfer(a,b))
