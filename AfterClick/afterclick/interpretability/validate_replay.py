"""Validate the output of an actual GPU replay pilot; never fabricate activations."""
import argparse
import json
import re
from pathlib import Path


def validate(archive, metadata):
    import numpy as np
    x, labels, tasks = archive["activations"], archive["labels"], archive["tasks"]
    records = metadata["records"]
    if x.ndim != 3 or not x.size or len(x) != len(labels) or len(x) != len(tasks) or len(x) != len(records):
        raise ValueError("Replay shape/record mismatch")
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite activations")
    if not re.fullmatch("[0-9a-f]{40}",metadata["revision"]):
        raise ValueError("Replay must use an immutable checkpoint revision")
    from collections import Counter
    layout = Counter(r["layout"] for r in records)
    first = [r for r in records if r.get("recorded_sampled_token") is not None]
    return dict(model=metadata["model"],revision=metadata["revision"],decisions=len(x),
                layers=x.shape[1],width=x.shape[2],finite=True,layout=dict(layout),
                token_agreement=sum(r["local_greedy_token"]==r["recorded_sampled_token"] for r in first),
                token_comparisons=len(first), checkpoint_equivalence_established=False,
                interpretation="Local activations only; token agreement is a diagnostic, not proof of Tinker equivalence.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--activations",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    import numpy as np
    with np.load(a.activations,allow_pickle=False) as archive:
        result=validate(archive,json.loads(a.activations.with_suffix(".json").read_text()))
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
