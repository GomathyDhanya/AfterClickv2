"""Experimental local GPU REST adapter for closed-loop browser-agent steering.

Uses HF rendering/generation plus the existing Cookbook token parser. The
adapter MUST pass a real GPU/preflight pilot before any experiment. Bind
only to localhost; no provider credentials or private state are required.
"""
import argparse
import json
import math
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

from .replay import load_model, render, layers_for
from .steering import load_direction, prefill_hook
from ..tinker_backend import RENDERERS, normalize_response


def stop_patterns(values, tokenizer):
    patterns=[]
    for item in values:
        if type(item) is int:
            patterns.append([item])
        elif isinstance(item,str):
            patterns.append(tokenizer.encode(item,add_special_tokens=False))
        elif isinstance(item,(tuple,list)) and all(type(x) is int for x in item):
            patterns.append(list(item))
        else:
            raise ValueError("Unsupported renderer stop sequence")
    if not patterns or any(not p for p in patterns):
        raise ValueError("No usable renderer stop tokens")
    return patterns


class LocalBackend:
    def __init__(self, model_id, revision, direction=None, alpha=0, *, precision="bf16"):
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA required")
        from tinker_cookbook import renderers
        self.model_id,self.revision,self.alpha=model_id,revision,alpha
        self.precision=precision
        self.metadata=None
        if direction is not None:
            self.vector,self.metadata=load_direction(direction,model_id,revision)
        self.processor,self.model=load_model(model_id,revision,precision=precision)
        self.renderers={effort:renderers.get_renderer(name,self.processor.tokenizer,
                         image_processor=self.processor.image_processor,model_name=model_id)
                        for effort,name in RENDERERS.items()}

    def complete(self,payload,*,intervention=None):
        import torch
        from transformers import StoppingCriteria, StoppingCriteriaList
        effort=payload.get("reasoning_effort")
        if effort not in self.renderers or payload.get("model")!=self.model_id:
            raise ValueError("Unknown reasoning mode or model")
        if payload.get("temperature")!=0:
            raise ValueError("Pilot permits deterministic greedy generation only")
        max_tokens=payload["max_tokens"]
        if type(max_tokens) is not int or not 0<max_tokens<=4096:
            raise ValueError("Invalid generation budget")
        renderer=self.renderers[effort]
        inp=render(self.processor,self.model,payload,effort=="xhigh")
        n=inp["input_ids"].shape[-1]
        patterns=stop_patterns(renderer.get_stop_sequences(),self.processor.tokenizer)
        eos=self.model.generation_config.eos_token_id
        if type(eos) is int:
            patterns.append([eos])
        elif isinstance(eos,list):
            patterns.extend([x] for x in eos)
        def matched(ids):
            return any(len(ids)>=len(p) and ids[-len(p):]==p for p in patterns)
        class Stop(StoppingCriteria):
            def __call__(self,input_ids,scores,**kwargs):
                return torch.tensor([matched(row[n:].tolist()) for row in input_ids],
                                    device=input_ids.device,dtype=torch.bool)
        if intervention is None and self.metadata is not None:
            intervention=(self.metadata["layer"],prefill_hook(self.vector,self.alpha))
        handle=None
        if intervention is not None:
            layer,hook=intervention
            handle=layers_for(self.model)[layer].register_forward_hook(hook)
        try:
            with torch.inference_mode():
                output=self.model.generate(**inp,max_new_tokens=max_tokens,do_sample=False,
                    use_cache=True,stopping_criteria=StoppingCriteriaList([Stop()]))
        finally:
            if handle is not None:
                handle.remove()
        tokens=output[0,n:].tolist()
        stopped=matched(tokens)
        try:
            parsed,termination=renderer.parse_response(tokens)
            clean=termination.is_clean if hasattr(termination,"is_clean") else termination is True
        except ValueError:
            parsed,clean={"content":"","tool_calls":[]},False
        raw=normalize_response(self.model_id,RENDERERS[effort],parsed,clean,
                    SimpleNamespace(tokens=tokens,stop_reason="stop" if stopped else "length"),n,
                    tools=payload["tools"],tokenizer=self.processor.tokenizer)
        # Keep the existing response schema, but do not label local output as Tinker.
        metadata=raw.pop("tinker")
        raw["local_steering"]={**metadata,"revision":self.revision,"precision":self.precision}
        if self.metadata is not None:
            raw["local_steering"].update(alpha=self.alpha,layer=self.metadata["layer"],
                direction_sha256=self.metadata["archive_sha256"],kind=self.metadata["kind"],
                held_out_tasks=self.metadata["held_out_tasks"])
        return raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",default="Qwen/Qwen3.8-27B")
    p.add_argument("--revision",required=True)
    p.add_argument("--direction",required=True,type=Path)
    p.add_argument("--alpha",required=True,type=float)
    p.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    if not re.fullmatch("[0-9a-f]{40}",a.revision) or not math.isfinite(a.alpha):
        p.error("Require immutable revision and finite alpha")
    backend=LocalBackend(a.model,a.revision,a.direction,a.alpha)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!="/health":
                self.send_error(404);return
            self.reply(200,{"ready":True,"model":a.model,"revision":a.revision,
                "alpha":a.alpha,"direction":backend.metadata})
        def reply(self,status,value):
            data=json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_POST(self):
            if self.path!="/v1/chat/completions":
                self.send_error(404);return
            try:
                length=int(self.headers["Content-Length"])
                if not 0<length<=32*1024*1024:
                    raise ValueError("Payload size")
                payload=json.loads(self.rfile.read(length))
                result=backend.complete(payload)
            except Exception as exc:
                # Do not silently repair a model output or report success.
                self.reply(500,{"error":type(exc).__name__+": "+str(exc)})
                return
            self.reply(200,result)
    print(f"Local experimental server on http://127.0.0.1:{a.port}; run preflight first.",flush=True)
    HTTPServer(("127.0.0.1",a.port),Handler).serve_forever()

if __name__=="__main__":
    main()
