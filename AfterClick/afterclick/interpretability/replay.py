"""Offline Hugging Face replay, last prompt-position residuals, and token-layout checks."""
import argparse
import base64
import copy
import io
import json
import re
from pathlib import Path
from .collect import read_jsonl, request_for, native_for
from .provenance import renderer_provenance


def messages_for(payload):
    from PIL import Image
    messages = copy.deepcopy(payload["messages"])
    names = {}
    for m in messages:
        if isinstance(m.get("content"), list):
            for i, c in enumerate(m["content"]):
                if c["type"] == "image_url":
                    url = c["image_url"]["url"]
                    if not url.startswith("data:image/"):
                        raise ValueError("Only recorded inline images supported")
                    m["content"][i] = {"type": "image", "image": Image.open(io.BytesIO(base64.b64decode(url.split(",",1)[1]))).convert("RGB")}
        elif m.get("content") is None:
            m["content"] = ""
        for call in m.get("tool_calls", []):
            names[call["id"]] = call["function"]["name"]
            args = call["function"]["arguments"]
            if isinstance(args, str):
                call["function"]["arguments"] = json.loads(args)
        if m["role"] == "tool":
            m["name"] = names[m["tool_call_id"]]
    return messages


def load_model(model_id, revision, *, precision="bf16"):
    import torch
    from transformers import AutoProcessor, AutoModelForImageTextToText
    options = {}
    if precision == "nf4":
        from transformers import BitsAndBytesConfig
        options["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
    elif precision != "bf16":
        raise ValueError(f"Unsupported precision: {precision}")
    processor = AutoProcessor.from_pretrained(model_id, revision=revision)
    model = AutoModelForImageTextToText.from_pretrained(model_id, revision=revision,
                    torch_dtype=torch.bfloat16, device_map="auto", **options).eval()
    return processor, model


def render(processor, model, payload, thinking):
    inp = processor.apply_chat_template(messages_for(payload), tools=payload["tools"],
               tokenize=True, return_dict=True, return_tensors="pt",
               add_generation_prompt=True, enable_thinking=bool(thinking),
               reasoning_effort="xhigh" if thinking else None, preserve_thinking=False)
    return inp.to(model.get_input_embeddings().weight.device)


def token_layout(native, inputs, image_token_id):
    record = native.get("rendered_input", {})
    if not record.get("portable_complete"):
        return "unavailable"
    expected = []
    for c in record["chunks"]:
        if c["type"] == "encoded_text":
            expected.extend(c["tokens"])
        elif c["type"] == "image" and image_token_id is not None:
            expected.extend([image_token_id] * c["expected_tokens"])
        else:
            return "unavailable"
    return "exact_token_layout" if expected == inputs["input_ids"][0].tolist() else "mismatch"


def layers_for(model):
    for path in ("model.language_model.layers", "model.model.language_model.layers", "language_model.layers", "model.layers"):
        obj = model
        for name in path.split("."):
            obj = getattr(obj, name, None)
        if obj is not None and len(obj):
            return obj
    raise ValueError("Unsupported decoder layout; inspect model before hooking")


def residual(output):
    return output[0] if isinstance(output, tuple) else output


def forward(model, inp):
    return model(**inp, use_cache=False, logits_to_keep=1).logits[0,-1].float().cpu()


def capture(model, inp):
    import torch
    values = {}
    handles = []
    def hook(index):
        def save(_, __, out):
            values[index] = residual(out)[0,-1].detach().float().cpu()
        return save
    try:
        for i, layer in enumerate(layers_for(model)):
            handles.append(layer.register_forward_hook(hook(i)))
        with torch.inference_mode():
            logits = forward(model, inp)
    finally:
        for h in handles:
            h.remove()
    return torch.stack([values[i] for i in range(len(handles))]), logits


def select_rows(rows, label, limit):
    """Deterministically round-robin task/class strata rather than one task prefix."""
    from collections import defaultdict, deque
    strata = defaultdict(deque)
    for r in rows:
        if r.get("episode_valid") is True and r.get(label) is not None:
            strata[(r["task"], int(r[label]))].append(r)
    selected = []
    while len(selected) < limit and any(strata.values()):
        for key in sorted(strata):
            if strata[key] and len(selected) < limit:
                selected.append(strata[key].popleft())
    return selected



def pilot_rows(rows, label):
    """One short, distinct example per thinking mode and admission outcome."""
    selected = []
    for thinking in (False, True):
        for outcome in (False, True):
            eligible = [r for r in rows if r.get("episode_valid") is True
                        and r.get(label) is outcome
                        and r["conditions"]["thinking"] is thinking
                        and r.get("native_prompt_complete") is True]
            if not eligible:
                raise ValueError(f"Missing pilot stratum: {thinking}, {outcome}")
            selected.append(min(eligible, key=lambda r: (r["step"], r["episode"])))
    return selected


def control_features(row):
    """Pre-decision covariates only; no observed action, future label or private state."""
    b = row["budget"]
    c = row["conditions"]
    return [row["step"], b["workflow_remaining_s"]/b["workflow_budget_s"],
            b["execution_remaining_s"]/b["execution_budget_s"],
            b["steps_remaining"]/b["steps_limit"],
            float(c["thinking"]), float(c["prompt_style"]=="guided"),
            float(c["friction"]), float(c["budget_visibility"]=="countdown")]

def main():
    import numpy as np
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--decisions", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--model", default="Qwen/Qwen3.8-27B")
    p.add_argument("--revision", required=True, help="Immutable Hugging Face commit")
    p.add_argument("--limit", type=int, default=32)
    p.add_argument("--pilot", action="store_true", help="Four short mode/class strata")
    p.add_argument("--tasks", nargs="+", help="Restrict sample to prespecified task IDs")
    p.add_argument("--label", choices=["admission_risk","settled_invalid"], default="admission_risk")
    a = p.parse_args()
    if a.limit < 1:
        p.error("limit must be positive")
    if not re.fullmatch("[0-9a-f]{40}", a.revision):
        p.error("An immutable model revision is required")
    available = [r for _,r in read_jsonl(a.decisions) if a.tasks is None or r["task"] in a.tasks]
    rows = pilot_rows(available, a.label) if a.pilot else select_rows(available, a.label, a.limit)
    if not rows:
        p.error("No labeled decisions")
    processor, model = load_model(a.model, a.revision)
    xs, y, groups, controls, metadata = [], [], [], [], []
    for r in rows:
        inp = render(processor, model, request_for(a.root,r), r["conditions"]["thinking"])
        native = native_for(a.root,r)
        layout = token_layout(native, inp, getattr(model.config,"image_token_id",None))
        activation, logits = capture(model, inp)
        xs.append(activation.numpy()); y.append(int(r[a.label])); groups.append(r["task"]); controls.append(control_features(r))
        tokens = native.get("sampled_token_ids", [])
        metadata.append(dict(episode=r["episode"], step=r["step"], layout=layout,
                             local_greedy_token=int(logits.argmax()), recorded_sampled_token=tokens[0] if tokens else None))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out, activations=np.stack(xs), labels=y, tasks=groups, controls=np.asarray(controls))
    a.out.with_suffix(".json").write_text(json.dumps(dict(model=a.model,revision=a.revision,label=a.label,
                    renderer=renderer_provenance(processor.tokenizer,processor),records=metadata),indent=2))
    print(f"Captured {len(xs)} decisions; local replay is not a Tinker activation trace.")

if __name__ == "__main__":
    main()

