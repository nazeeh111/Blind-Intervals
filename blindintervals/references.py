"""Construct time-aligned exposures and report exclusions before analysis."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path

import numpy as np

from .archives import manifest, table


def load_meters(root=Path("work/blocks")):
    audits, blocks = [], []
    for day, sha in manifest().items():
        payload = json.loads((root/(day+".json")).read_text())
        if payload["sha"] != sha or payload["audit"]["day"] != day:
            raise ValueError(f"day metadata mismatch: {day}")
        audits.append(payload["audit"])
        blocks.extend(payload["blocks"])
    stats = {}
    for name in ("rows","usable","zero","rejected_qc0","repeats","steps","abs_step","sum",
                 "above_2000","full_15s","above_2000_15s"):
        stats[name] = sum(x[name] for x in audits)
    flags = Counter()
    for x in audits:
        flags.update(x["flags"])
    stats["flags"] = dict(flags)
    stats["all_mean_rate"] = stats["sum"]/stats["usable"]
    stats["all_mean_abs_step"] = stats["abs_step"]/stats["steps"]
    stats["all_peak"] = max(x["peak"] for x in audits)
    stats["all_15s_peak"] = max(x["peak_15s"] for x in audits)
    stats["above_2000_by_date"] = {x["day"]:x["above_2000"] for x in audits if x["above_2000"]}
    stats["days"] = len(audits)
    parts = {}
    for seconds in (900,3600):
        data = [b for b in blocks if b["seconds"]==seconds]
        for split in ("all","10","11"):
            subset = [b for b in data if split=="all" or b["utc"][5:7]==split]
            stamps = [b["utc"] for b in subset]
            if len(set(stamps))!=len(stamps):
                raise ValueError("duplicate block")
            y = np.array([b["means"] for b in subset])
            s = np.array([b["sigmas"] for b in subset])
            if y.shape!=(len(stamps),60) or y.shape!=s.shape or not np.all(
                    np.isfinite(y) & np.isfinite(s) & (y>=0) & (s>=0)):
                raise ValueError("invalid ground observations")
            inc = np.abs(np.diff(y,axis=1)).max(axis=1)
            name = f"{seconds}_{split}"
            H = seconds/3600
            parts[name] = dict(y=y, sigma=s, groups=np.array([x[:10] for x in stamps]),
                               hours=H, utc=stamps)
            stats[name] = dict(blocks=len(data) if split=="all" else len(subset),
                days=len(set(parts[name]["groups"])), seconds=seconds*len(subset),
                zero_seconds=sum(b["zero"] for b in subset),
                mean_rate=y.mean(), peak_one_second=max(b["peak"] for b in subset),
                mean_kg=H*y.mean(),total_kg=H*y.mean(1).sum(),
                mean_abs_step=sum(b["variation"] for b in subset)/len(subset)/(seconds-1),
                mean_independent_sigma_kg=np.mean([b["independent_sigma_kg"] for b in subset]),
                mean_common_sigma_kg=H*s.mean(),
                step_max=inc.max(), step_p90=np.quantile(inc,.9,method="higher"))
    return parts, stats


def metec(root, year):
    """Exact intersections of reported start/end times with 24-minute cells.

    Off-schedule zero is a definition for this list of records. Count gaps in
    the underlying experiment roster are not evidence of physical cessation.
    """
    rows = table(root, f"ADED{year}_leak_data.csv")
    experiment = defaultdict(list)
    seen = set()
    for r in rows:
        s, e = [datetime.fromisoformat(r[f"tc_Exp{k}Datetime"]) for k in ("Start","End")]
        if s.tzinfo is None or e.tzinfo is None or e<=s or (
                abs((e-s).total_seconds()-3600*float(r["tc_ExpDurationHrs"]))>1):
            raise ValueError("clock integrity")
        a,b=int(s.timestamp()),int(e.timestamp())
        key=(a,b,r["tc_EPID"])
        if key in seen:
            raise ValueError("duplicate emission point")
        seen.add(key)
        q=float(r["tc_C1MassFlow"])/1000
        err=float(r["tc_C1MassFlowUncertainty"])/1000
        if not 0<=q<math.inf or not 0<=err<math.inf:
            raise ValueError("invalid rate or uncertainty")
        experiment[a,b].append((q,err,int(r["tc_ExpEPCount"])))
    start=(min(a for a,b in experiment)//86400+1)*86400
    end=(max(b for a,b in experiment)//86400)*86400
    days=(end-start)//86400
    step=1440
    y=np.zeros((days*60,3))
    flagged=np.zeros(days,bool)
    rawpeak=np.zeros(days)
    bad=0
    mass=0.
    maximum=0.
    previous_end=0
    for (a,b),g in sorted(experiment.items()):
        if previous_end>a:
            raise ValueError("review overlapping experimental groups")
        previous_end=b
        mismatch=any(n!=len(g) for q,e,n in g)
        bad+=mismatch
        rates=np.array([sum(q for q,e,n in g),sum(max(q-e,0) for q,e,n in g),
                        sum(q+e for q,e,n in g)])
        maximum=max(maximum,rates[0])
        a,b=max(a,start),min(b,end)
        if b<=a:
            continue
        mass+=(b-a)*rates[0]/3600
        for day in range((a-start)//86400,(b-1-start)//86400+1):
            rawpeak[day]=max(rawpeak[day],rates[0])
        for j in range((a-start)//step,(b-1-start)//step+1):
            overlap=min(b,start+(j+1)*step)-max(a,start+j*step)
            y[j]+=rates*overlap/step
            flagged[j//60]|=mismatch
    if not np.isclose(y[:,0].sum()*step/3600,mass,rtol=1e-11):
        raise ValueError("mass conservation")
    dates=np.array([datetime.fromtimestamp(start+i*86400,timezone.utc).date().isoformat()
                    for i in range(days)])
    y=y.reshape(days,60,3)
    stats=dict(year=year, rows=len(rows), experiments=len(experiment), count_mismatch=bad,
               first_day=dates[0],last_day=dates[-1],days=days,
               days_consistent=int((~flagged).sum()),days_empty=int((y[:,:,0].sum(1)==0).sum()),
               peak_listed=maximum, mass_kg=mass,stress_low_kg=.4*y[:,:,1].sum(),
               stress_high_kg=.4*y[:,:,2].sum(), peak_bin=y[:,:,0].max())
    return dict(y=y[:,:,0], low=y[:,:,1], high=y[:,:,2], groups=dates,
                consistent=~flagged,rawpeak=rawpeak,hours=24.), stats
