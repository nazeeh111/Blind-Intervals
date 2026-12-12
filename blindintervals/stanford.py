"""Stanford v17 audit. Ground summaries, code dependencies and selected examples.

Only read notebooks as JSON. Never execute their code or require any credentials.
"""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import statistics
from urllib.parse import quote
from urllib.request import urlopen

ROOT="https://stacks.stanford.edu/file/qh001qt3946/"
DATA="2024-2025 release data - all Phases/"
PHASE1="Phase 1 (Jan - Mar 2025)/"
PHASE2="Phase 2 (Apr - Jun 2025)/"
EXAMPLES=("02162025_GO4","04292025_TG1","06032025_ET","06072025_GH4")
NAMES=["README.md",*(f"Phase_{i}_comparison.ipynb" for i in range(1,5)),
       "gas_release_variables.txt","06032025_ET_releasedata.csv",
       *(k+"_summary.csv" for k in EXAMPLES)]
# Rounded estimates from Reuland et al., Research Square v1, Figure 3.
# These are illustrative, outcome-selected reports, not a sampling frame.
DISPLAY={
    "02162025_GO4":[(425,191,658)],
    "04292025_TG1":[(1123,751,1494)],
    "06032025_ET":[(504,None,None),(1406,10,2803),(348,0,1196),(410,309,512),
        (806,0,2244),(486,348,623),(720,221,1219),(87,30,249),(561,228,893),
        (953,315,1591)],
    "06072025_GH4":[(937,366,1508)]
}


def source(name):
    if name not in NAMES:
        raise ValueError(name)
    if name.endswith((".md",".ipynb")):
        suffix="Code scripts/"+name
    elif name.endswith(".txt"):
        suffix=DATA+name
    else:
        key=name.rsplit("_",1)[0]
        suffix=DATA+(PHASE1 if key==EXAMPLES[0] else PHASE2)+key+"/"+name
    return ROOT+quote(suffix,safe="/")


def verify(root, fetch=False):
    manifest=json.loads(Path("stanford-sha256.json").read_text())
    if set(manifest)!=set(NAMES):
        raise ValueError("Stanford inventory mismatch")
    for name,expected in manifest.items():
        path=root/name
        if fetch and not path.exists():
            with urlopen(source(name),timeout=60) as r:
                received=r.read()
            if hashlib.sha256(received).hexdigest()!=expected:
                raise ValueError("archive changed: "+name)
            with path.open("xb") as target:
                target.write(received)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError("bad Stanford input: "+name)


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def audit(root):
    verify(root)
    codes={}
    for i in range(1,5):
        notebook=json.loads((root/f"Phase_{i}_comparison.ipynb").read_text())
        text="\n".join("".join(c["source"]) for c in notebook["cells"])
        keys=["FN","FP","TP","TN","Cloudy","NT","AT_Filtered_other","ET_Filtered"]
        codes[i]=dict(output_cells=sum(bool(c.get("outputs")) for c in notebook["cells"]),
                      uses_external_reports="team_reports_path" in text,
                      outcome_fields=[s for s in keys if "'"+s+"'" in text])
    summary={}
    for key in EXAMPLES:
        row,=rows(root/(key+"_summary.csv"))
        if row["release_ID"]!=key or datetime.strptime(row["date"],"%Y-%m-%d").strftime("%m%d%Y")!=key[:8]:
            raise ValueError("misaligned release")
        y,s,a,b=[float(row[f]) for f in ("ch4_kgh_mean","ch4_kgh_sigma","ci95_lower","ci95_upper")]
        if max(abs(y-1.96*s-a),abs(y+1.96*s-b))>.00001:
            raise ValueError("ground interval changed")
        est=DISPLAY[key]
        bands=[(l,h) for z,l,h in est if l is not None and h is not None]
        summary[key]=dict(n=len(est),mean_kg_h=y,utc=row["time_UTC"],ground_interval=[a,b],
            display_range=[min(x[0] for x in est),max(x[0] for x in est)],
            intervals=len(bands),disjoint=sum(h<a or l>b for l,h in bands),
            contain_mean=sum(l<=y<=h for l,h in bands),contain_band=sum(l<=a and b<=h for l,h in bands),
            mae=statistics.mean(abs(z-y) for z,l,h in est))
    raw=rows(root/"06032025_ET_releasedata.csv")
    t=[datetime.strptime(r["date"]+" "+r["time_UTC"],"%m/%d/%Y %H:%M:%S") for r in raw]
    x=[float(r["methaneflow_KGperHR"]) for r in raw]
    if not all((v-u).total_seconds()==1 for u,v in zip(t,t[1:])) or not all(0<=v<float("inf") for v in x):
        raise ValueError("non-contiguous meter trace")
    until=datetime.fromisoformat("2025-06-03T"+summary["06032025_ET"]["utc"])
    lags=[(until-v).total_seconds() for v in t]
    checks={}
    for low,top in ((0,299),(1,300),(0,300),(1,299)):
        v=[r for r,d in zip(x,lags) if low<=d<=top]
        checks[f"lag_{low}_{top}"]=dict(n=len(v),rate=statistics.mean(v),
                    delta=statistics.mean(v)-summary["06032025_ET"]["mean_kg_h"])
    check_time=datetime.fromisoformat("2025-06-03T17:37:00")
    return dict(phase_notebooks=codes,examples=summary,examples_source="Reuland et al. v1 Fig. 3",
        team_reports=sum(r["n"] for r in summary.values()),bands=sum(r["intervals"] for r in summary.values()),
        disjoint=sum(r["disjoint"] for r in summary.values()),emit_meter=dict(n_seconds=len(x),
            first=t[0].isoformat(),last=t[-1].isoformat(),lag_checks=checks,
            figure_minute_available_seconds=sum(0<(check_time-u).total_seconds()<=300 for u in t)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("work/raw/stanford17"))
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--out",type=Path,default=Path("results/stanford.json"))
    args=p.parse_args()
    args.raw.mkdir(parents=True,exist_ok=True)
    verify(args.raw,args.fetch)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(audit(args.raw),indent=2,sort_keys=True)+"\n")
