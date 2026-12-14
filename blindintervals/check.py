"""Verify stored denominators, interval arithmetic, sample costs and replay parity."""
import argparse
import csv
import json
import math
from pathlib import Path

from .witnesses import audit, decode

EXAMPLES = Path(__file__).resolve().parents[1] / "examples.json"

TABLES=("policy","stress","mask","paired","widths","frontier")
JSON_FILES=("histories","assumptions","references","events","channels","stanford")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(x,y):
    if x==y:
        return True
    if isinstance(x,dict) and isinstance(y,dict):
        return x.keys()==y.keys() and all(same(x[k],y[k]) for k in x)
    if isinstance(x,list) and isinstance(y,list):
        return len(x)==len(y) and all(same(a,b) for a,b in zip(x,y))
    try:
        return math.isclose(float(x),float(y),rel_tol=2e-9,abs_tol=1e-9)
    except (TypeError,ValueError):
        return False


def data(folder, cases):
    records={}
    for name in TABLES:
        with (folder/(name+".csv")).open(newline="") as f:
            records[name]=list(csv.DictReader(f))
        require(records[name],f"no rows in {name}")
    for name in JSON_FILES:
        text = (folder/(name+".json")).read_text(encoding="utf-8")
        if name == "histories":
            records[name] = decode(text)
            audit(cases, records[name])
        else:
            records[name] = json.loads(text)
    return records


def check(folder,against=None,cases=EXAMPLES):
    inputs = decode(cases.read_bytes())
    book=data(folder, inputs)
    for k in ("policy","stress","mask"):
        for r in book[k]:
            n=int(r["n"])
            require(n>0 and int(r["excluded"])==sum(int(r[x]) for x in
                    ("empty","below_truth","above_truth")),f"exclusion count {r}")
            require(same(r["coverage"],1-int(r["excluded"])/n),f"coverage {r}")
            require(0<=int(r["finite_width"])<=n-int(r["empty"]),f"denominator {r}")
            if r.get("excluded_with_valid_premise"):
                require(int(r["excluded_with_valid_premise"])==0,f"premise failure {r}")
    prev={}
    for r in book["policy"]:
        require(int(r["n"])==int(r["histories"])*int(r["repetitions"]),"repeat count")
        k=int(r["attempts"])
        require(0<=float(r["mean_retrieved"])<=k,"unpaid visit")
        key=(r["dataset"],r["channel"],r["strategy"],r["method"])
        if key in prev:
            old=prev[key]
            require(k>int(old["attempts"]),"duplicate or nonmonotone trial cell")
            if r["width_gain_per_attempt"]:
                actual=(float(old["mean_width"])-float(r["mean_width"]))/(k-int(old["attempts"]))
                require(abs(actual-float(r["width_gain_per_attempt"]))<1e-5,"gain mismatch")
        prev[key]=r
    for r in book["widths"]:
        terms=[float(r[x]) for x in ("sampling","retrieval","detector")]
        require(min(terms)>=-1e-7 and same(sum(terms),r["total"]),"width identity")
        require(0<int(r["attributed"])<=int(r["n"]),"attribution group count")
    for r in book["paired"]:
        require(math.isfinite(float(r["mean_advantage_kg"])),"incomplete pairing")
    for r in book["frontier"]:
        require(float(r["expected_worst_width"])>=0,"invalid expected width")
    for r in book["channels"].values():
        require(r["potential"]==sum(r[k] for k in ("tp","fp","tn","fn","missing")),
                "detector denominator")
    for k in ("satellite_2021","satellite_2022","satellite_2022_direct_ch4"):
        evt=book["events"][k]
        require(sum(evt["counts"].values())==evt["attempt_rows"],"archive denominator")
    if against:
        other=data(against, inputs)
        for k,records in book.items():
            matches = records == other[k] if k == "histories" else same(records, other[k])
            if not matches:
                if isinstance(records,list):
                    for i,(a,b) in enumerate(zip(records,other[k])):
                        if not same(a,b):
                            raise ValueError(f"drift in {k} row {i+1}: {a} vs {b}")
                raise ValueError(f"drift in {k}")
    print("Certified", len(inputs), "exact cases in histories.json")
    print("Checked",", ".join(f"{len(book[k])} {k} rows" for k in TABLES))
    if against:
        print("All 12 result files agree with",against)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path,nargs="?",default=Path("results"))
    p.add_argument("--against",type=Path)
    p.add_argument("--cases", type=Path, default=EXAMPLES,
                   help="case definitions for histories.json (default: shipped examples)")
    o=p.parse_args()
    try:
        check(o.folder, o.against, o.cases)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.error(str(exc))
