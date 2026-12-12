"""Public-source input checks. No archived files are distributed here."""
import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen
from time import sleep

SU = "sahar-elabbadi/SU-Controlled-Releases-2022/cd8d50e6eed32bef8accae4547b13f6bafa781d3/"
SAT = "esherwin/SatelliteTesting/4d7c182acee290014d9e0fa8ec95dcc06d79cd27/"
METEC = "wsdaniels/CMS-durations/763e8c6ca8bd3d44fc267f546e486e5b3a2c71f9/input_data/"
FILES = {
    "matchedDF_Satellites_230130.csv":
        (SAT+"Data/matchedDF_Satellites_230130.csv","c756588311f7d59111d745d34ecb669e3875fbb7"),
    "satellites22.csv":
        (SU+"05_satellites/01_input_data/Satellite_results_consolidated_clean_20230627.csv",
         "5a36becd18dfce29a41151cea552904650cf8885"),
    "ADED2022_leak_data.csv":
        (METEC+"ADED2022_leak_data.csv","2eae444baaadd7f791ac418ca4e05eec4f43a1a7"),
    "ADED2023_leak_data.csv":
        (METEC+"ADED2023_leak_data.csv","77199b545844ccca2cfc16d9d3fd424a75670f39")
}


def manifest():
    return json.loads(Path("meter-blobs.json").read_text())


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def verified(path, sha):
    if blob(path.read_bytes()) != sha:
        raise ValueError(f"Git blob mismatch: {path}")
    return path


def table(root, name):
    with verified(root/name, FILES[name][1]).open(newline="", encoding="utf-8-sig") as src:
        return list(csv.DictReader(src))


def prepare(root, offline=False, github_cli=False):
    items = FILES.copy()
    for day, digest in manifest().items():
        items[day+".csv"] = (SU+"02_meter_data/daily_meter_data/whole_gas_clean/ms/"+day+".csv",digest)
    root.mkdir(exist_ok=True, parents=True)
    for name,(suffix, sha) in items.items():
        path = root/name
        if path.exists() or offline:
            verified(path, sha)
        else:
            request = Request("https://raw.githubusercontent.com/"+suffix,
                              headers={"User-Agent":"blind-intervals-research/1"})
            for attempt in range(3):
                try:
                    if github_cli:
                        owner, repo, ref, path_in_repo = suffix.split("/", 3)
                        endpoint = f"repos/{owner}/{repo}/contents/{path_in_repo}?ref={ref}"
                        data = subprocess.check_output(
                            ["gh","api","-H","Accept: application/vnd.github.raw+json",endpoint],
                            timeout=120)
                    else:
                        with urlopen(request, timeout=90) as response:
                            data = response.read()
                    break
                except (OSError,subprocess.SubprocessError):
                    if attempt == 2:
                        raise
                    sleep(2**attempt)
            if blob(data) != sha:
                raise ValueError(f"unexpected response, no file saved: {name}")
            with path.open("xb") as dst:
                dst.write(data)
        print(name,sha)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group()
    source.add_argument("--offline",action="store_true")
    source.add_argument("--github-cli",action="store_true",
                        help="use gh api for public files instead of raw URLs")
    p.add_argument("--raw",type=Path,default=Path("work/raw"))
    o=p.parse_args()
    prepare(o.raw,o.offline,o.github_cli)
