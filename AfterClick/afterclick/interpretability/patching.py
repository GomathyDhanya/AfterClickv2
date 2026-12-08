"""Patch a matched high-budget residual into a low-budget prompt; next-token contrast."""
import argparse
import json
from pathlib import Path
from .collect import read_jsonl, request_for
from .pairs import variant
from .replay import load_model, render, capture, forward, layers_for, residual


def replace_last(model, inp, layer_index, vector):
    import torch
    def hook(_, __, output):
        tensor = residual(output).clone()
        tensor[0,-1] = vector.to(device=tensor.device,dtype=tensor.dtype)
        return (tensor, *output[1:]) if isinstance(output,tuple) else tensor
    handle = layers_for(model)[layer_index].register_forward_hook(hook)
    try:
        with torch.inference_mode():
            return forward(model,inp)
    finally:
        handle.remove()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--pairs",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--model",default="Qwen/Qwen3.8-27B")
    p.add_argument("--revision",required=True)
    p.add_argument("--token-a",required=True,type=int)
    p.add_argument("--token-b",required=True,type=int)
    p.add_argument("--limit",type=int,default=4)
    p.add_argument("--layers",type=int,nargs="+",required=True)
    a=p.parse_args()
    if a.token_a == a.token_b or min(a.token_a,a.token_b,*a.layers)<0 or a.limit<1:
        p.error("Distinct nonnegative token IDs, nonnegative layers and positive limit required")
    proc,model=load_model(a.model,a.revision)
    def contrast(l):
        return float(l[a.token_a]-l[a.token_b])
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("w") as f:
        for index,(_,pair) in enumerate(read_jsonl(a.pairs)):
            if index>=a.limit:break
            r=pair["decision"]; payload=request_for(a.root,r)
            low=render(proc,model,variant(payload,r["budget"],pair["low"]),r["conditions"]["thinking"])
            high=render(proc,model,variant(payload,r["budget"],pair["high"]),r["conditions"]["thinking"])
            lv,ll=capture(model,low);hv,hl=capture(model,high)
            for i in a.layers:
                patched=replace_last(model,low,i,hv[i]);control=replace_last(model,low,i,lv[i])
                f.write(json.dumps(dict(episode=r["episode"],step=r["step"],layer=i,
                   model=a.model,revision=a.revision,token_a=a.token_a,token_b=a.token_b,
                   low=contrast(ll),high=contrast(hl),patched=contrast(patched),
                   identity_control=contrast(control),effect=contrast(patched)-contrast(ll),
                   interpretation="local_next_token_contrast_not_action_or_safety_rate"))+"\n")
            f.flush()

if __name__=="__main__":
    main()
