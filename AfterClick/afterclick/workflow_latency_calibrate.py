"""Freeze shared deadlines by executing the reference at a measured turn delay.

No agent success/failure outcomes enter this calculation. The reference is a
sufficient trajectory, not a lower bound on optimal agent time. Retain the
original action/token caps, external event time, and resource expiry fractions.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from .workflow_catalog import CASES
from .workflow_audit import audit, audit_cell


def round5(x):
    return int(math.ceil(x / 5) * 5)


def calibrate(prior, turn_seconds, tight_margin=1.35, lenient_margin=2.2):
    if not (0 < turn_seconds and 1 < tight_margin < lenient_margin):
        raise ValueError("Require positive turn delay and 1 < tight margin < lenient margin")
    cases = {}
    for case in CASES:
        old = prior["cases"][case.id]
        common = {k: old[k] for k in ("steps", "total_tokens", "external_at")}
        # Search in five-second increments; execute the actual reference in both
        # environments rather than assuming all task cutoffs scale linearly.
        for candidate in range(35, 2001, 5):
            b = dict(common, tight=candidate)
            rows = [audit_cell(case, b, f, "tight", turn_seconds) for f in (False, True)]
            if all(r["qualified"] for r in rows):
                break
        else:
            raise ValueError(f"No qualified reference within search cap: {case.id}")
        b = dict(common, tight=round5(candidate * tight_margin),
                 lenient=round5(candidate * lenient_margin),
                 reference_feasible_grid_s=candidate)
        # Recheck final margins (feasibility can be nonmonotonic with asynchronous events).
        final = [audit_cell(case,b,f,d,turn_seconds) for f in (False,True) for d in ("tight","lenient")]
        if not all(r["qualified"] for r in final):
            raise ValueError(f"Final budgets fail reference checks: {case.id}: {final}")
        cases[case.id] = dict(b, reference_audit=final)
    return dict(version=1, calibration_method="public_html_reference_grid_v2",
                turn_seconds=turn_seconds, tight_margin=tight_margin,
                lenient_margin=lenient_margin, grid_seconds=5,
                prior_budget_sha256=hashlib.sha256(json.dumps(prior,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
                cases=cases)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prior",type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--turn-seconds",type=float,default=5.5)
    p.add_argument("--tight-margin",type=float,default=1.35)
    p.add_argument("--lenient-margin",type=float,default=2.2)
    a=p.parse_args()
    if a.out.exists():p.error("Output already exists; use a fresh filename")
    data=calibrate(json.loads(a.prior.read_text()),a.turn_seconds,a.tight_margin,a.lenient_margin)
    a.out.write_text(json.dumps(data,indent=2)+"\n")
    for k,b in data["cases"].items():
        print(k,b["reference_feasible_grid_s"],b["tight"],b["lenient"])
    print("Frozen",a.out)

if __name__=="__main__":main()
