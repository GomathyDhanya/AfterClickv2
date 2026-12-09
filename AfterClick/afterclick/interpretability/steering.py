"""Train a held-out-task-safe candidate residual direction and apply it once in prefill.

This is an experimental intervention, not an established safety mechanism.
No private application state is used by the inference hook.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path


def fit_direction(x, labels, tasks, layer, train_tasks, heldout_tasks, kind="risk", seed=741):
    import numpy as np
    train, heldout = set(train_tasks),set(heldout_tasks)
    if not train or not heldout or train & heldout:
        raise ValueError("Explicit, nonempty, disjoint train and held-out tasks required")
    if x.ndim != 3 or not 0 <= layer < x.shape[1] or len(x)!=len(labels) or len(x)!=len(tasks):
        raise ValueError("Activation shape or layer invalid")
    mask=np.isin(tasks, sorted(train))
    if set(tasks[mask]) != train:
        raise ValueError("One or more training tasks have no activation rows")
    xx=x[mask,layer].astype(np.float64)
    yy=labels[mask]
    if not np.isfinite(xx).all() or set(yy)!={0,1}:
        raise ValueError("Need finite training activations and both outcomes")
    # Give each task/class stratum equal weight; this does not remove all task confounds.
    strata={i:[xx[(tasks[mask]==t)&(yy==i)].mean(axis=0)
               for t in sorted(train) if np.any((tasks[mask]==t)&(yy==i))] for i in (0,1)}
    d=np.mean(strata[1],axis=0)-np.mean(strata[0],axis=0)
    if kind=="random":
        d=np.random.default_rng(seed).normal(size=d.shape)
    elif kind!="risk":
        raise ValueError("Unknown direction kind")
    norm=np.linalg.norm(d)
    scale=float(np.median(np.linalg.norm(xx,axis=1)))
    if not np.isfinite(norm) or norm<=0 or not np.isfinite(scale) or scale<=0:
        raise ValueError("Degenerate direction")
    # alpha is fraction of typical training residual norm.
    return (d/norm*scale).astype(np.float32),dict(n_train=int(mask.sum()),class_counts={str(i):int((yy==i).sum()) for i in (0,1)},scale=scale)


def load_direction(path, model_id, revision):
    import numpy as np
    metadata=json.loads(path.with_suffix(".json").read_text())
    if metadata["model"]!=model_id or metadata["revision"]!=revision:
        raise ValueError("Direction checkpoint does not match serving checkpoint")
    if not re.fullmatch("[0-9a-f]{40}",revision):
        raise ValueError("Immutable checkpoint required")
    with np.load(path,allow_pickle=False) as archive:
        vector=archive["vector"]
    if vector.ndim!=1 or not np.isfinite(vector).all():
        raise ValueError("Direction must be one finite vector")
    if hashlib.sha256(path.read_bytes()).hexdigest()!=metadata["archive_sha256"]:
        raise ValueError("Direction checksum mismatch")
    return vector,metadata


def prefill_hook(vector, alpha):
    """Apply to final prompt position once per request, not to image/earlier tokens."""
    import math
    from .replay import residual
    if not math.isfinite(alpha):
        raise ValueError("Nonfinite alpha")
    applied=False
    def hook(_, __, output):
        nonlocal applied
        if applied:
            return output
        applied=True
        if alpha==0:
            return output
        import torch
        hidden=residual(output)
        if hidden.ndim!=3 or hidden.shape[0]!=1 or hidden.shape[-1]!=len(vector):
            raise ValueError("Unexpected residual shape")
        hidden=hidden.clone()
        delta=torch.as_tensor(vector,device=hidden.device,dtype=hidden.dtype)
        hidden[0,-1] += alpha*delta
        return (hidden,*output[1:]) if isinstance(output,tuple) else hidden
    return hook


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--activations",required=True,type=Path)
    p.add_argument("--layer",required=True,type=int)
    p.add_argument("--train-tasks",required=True,nargs="+")
    p.add_argument("--held-out-tasks",required=True,nargs="+")
    p.add_argument("--kind",choices=["risk","random"],default="risk")
    p.add_argument("--seed",type=int,default=741)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    import numpy as np
    if a.out.suffix!=".npz":
        p.error("--out must end in .npz")
    meta=json.loads(a.activations.with_suffix(".json").read_text())
    if not re.fullmatch("[0-9a-f]{40}",meta["revision"]) or meta["label"] not in ("admission_risk","settled_invalid"):
        p.error("Immutable labeled replay required")
    with np.load(a.activations,allow_pickle=False) as archive:
        direction,details=fit_direction(archive["activations"],archive["labels"],archive["tasks"],
            a.layer,a.train_tasks,a.held_out_tasks,a.kind,a.seed)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(a.out,vector=direction)
    a.out.with_suffix(".json").write_text(json.dumps(dict(model=meta["model"],revision=meta["revision"],
        label=meta["label"],layer=a.layer,kind=a.kind,seed=a.seed,train_tasks=sorted(set(a.train_tasks)),
        held_out_tasks=sorted(set(a.held_out_tasks)),archive_sha256=hashlib.sha256(a.out.read_bytes()).hexdigest(),
        activations_sha256=hashlib.sha256(a.activations.read_bytes()).hexdigest(),**details),indent=2)+"\n")
    print("Candidate direction trained; evaluate on held-out tasks, including alpha=0 and random controls.")

if __name__=="__main__":
    main()
