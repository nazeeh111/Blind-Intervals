"""Check or regenerate sharp bounds and histories from fixed observations."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .certificates import Linear, lipschitz, windows
from .witnesses import audit, decode, validate_case, verify


def packed(trace):
    if trace is None:
        return None
    if isinstance(trace, Linear):
        return {"knots": trace.knots, "kg": trace.total}
    return {"edges": trace.edges, "rates": trace.rates, "overrides": trace.overrides,
            "kg": trace.total}


def solve(case):
    validate_case(case)
    if "slope" in case:
        bounds = lipschitz(case["hours"], case["points"], case["slope"], case.get("cap"))
    else:
        bounds = windows(case["hours"], case.get("windows", []),
                         points=case["points"], cap=case.get("cap"))
    answer = {"lower": packed(bounds.lower), "upper": packed(bounds.upper)}
    if "target" in case:
        trace = bounds.witness(case["target"])
        answer["target"] = packed(trace)
    return answer


def _publish(out, data):
    """Only expose a complete verified file. An identical rerun is harmless."""
    out.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=out.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        try:
            out.hardlink_to(tmp.name)
        except FileExistsError:
            if out.read_bytes() != data:
                raise ValueError(f"{out} already exists with different contents, choose a new path")


def generate(src, dst, *, check=False):
    cases = decode(Path(src).read_text(encoding="utf-8"))
    out = Path(dst)
    if check:
        data = out.read_bytes()
    else:
        if not isinstance(cases, dict) or not cases:
            raise ValueError("expected a nonempty object of named input cases")
        answers = {}
        for name, case in cases.items():
            try:
                answers[name] = solve(case)
            except (ValueError, ZeroDivisionError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
        data = (json.dumps(answers, indent=2, default=str, sort_keys=True)+"\n").encode()
    report = audit(cases, decode(data))
    if not check:
        _publish(out, data)
    for name, totals in report.items():
        print(name, totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="prove the supplied histories without solving or writing files")
    parser.add_argument("src", nargs="?", default="examples.json", help="input cases")
    parser.add_argument("dst", nargs="?", default="results/histories.json", help="histories JSON")
    args = parser.parse_args()
    try:
        generate(args.src, args.dst, check=args.check)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
