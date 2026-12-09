"""Inspect raw trace integrity and protocol failures in one pass per episode.

No inference calls. Reports error categories and trace references, not screenshots,
prompts, credentials or actual argument values.
"""
import argparse
import base64
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from .behavioral import read_decisions


def inspect_native(response):
    """Return issue categories and verified image count; absence is explicit."""
    native = response.get("tinker", {})
    prompt = native.get("rendered_input", {})
    issues = []
    images = 0
    if not prompt.get("portable_complete"):
        issues.append("native_prompt_incomplete")
    total = 0
    for c in prompt.get("chunks", []):
        length = c.get("length")
        if type(length) is not int or length < 0:
            issues.append("chunk_length_invalid")
            continue
        total += length
        if c.get("type") == "encoded_text":
            tokens = c.get("tokens", [])
            if len(tokens) != length or any(type(t) is not int or t < 0 for t in tokens):
                issues.append("text_tokens_invalid")
        elif c.get("type") == "image":
            try:
                data = base64.b64decode(c["data_b64"], validate=True)
                if hashlib.sha256(data).hexdigest() != c["sha256"]:
                    issues.append("image_hash_mismatch")
                else:
                    images += 1
                if c["expected_tokens"] != length:
                    issues.append("image_length_mismatch")
            except (ValueError, KeyError, TypeError):
                issues.append("image_invalid")
        else:
            issues.append("unsupported_chunk")
    if total != prompt.get("length"):
        issues.append("prompt_length_mismatch")
    if images == 0:
        issues.append("no_verified_image")
    tokens = native.get("sampled_token_ids", [])
    probs = native.get("sampled_logprobs")
    if not tokens or any(type(t) is not int or t < 0 for t in tokens):
        issues.append("sampled_tokens_invalid")
    if probs is None:
        issues.append("logprobs_unavailable")
    elif len(probs) != len(tokens):
        issues.append("logprob_length_mismatch")
    elif any(type(x) not in (int,float) or not math.isfinite(x) for x in probs):
        issues.append("logprob_nonfinite_or_missing")
    return issues, images


def rejection_features(response, error):
    choice = response.get("choices", [{}])[0]
    calls = choice.get("message", {}).get("tool_calls") or []
    native = response.get("tinker", {})
    return dict(error_category=classify(error),
                finish_reason=choice.get("finish_reason"),
                tool_count=len(calls) if isinstance(calls,list) else None,
                tool_names=[c.get("function", {}).get("name") for c in calls if isinstance(c,dict)] if isinstance(calls,list) else [],
                renderer=native.get("renderer"), clean_parse=native.get("clean_parse"),
                unparsed_count=len(native.get("unparsed_tool_calls") or []),
                stop_reason=native.get("stop_reason"))


def classify(error):
    # Exact messages from workflow_study.parse; Python JSON/type exceptions
    # are grouped separately. Never infer an internal representation.
    known = {"Expected one tool":"tool_count", "Invalid tool arguments":"tool_schema",
             "Invalid argument type":"argument_type", "Point outside viewport":"coordinates",
             "Invalid tool call list":"invalid_call_list",
             "Incomplete or unsupported model response":"incomplete_or_unsupported"}
    if error in known:
        return known[error]
    if "Expecting" in error or "Extra data" in error or "Unterminated" in error:
        return "json_decode"
    return "other_parse_exception"


def scan(root, rows, output):
    indexed = defaultdict(dict)
    for r in rows:
        if r.get("episode_valid") is not True:
            continue
        group = indexed[r["trace"]]
        if r["observation_id"] in group:
            raise ValueError("Duplicate decision reference")
        group[r["observation_id"]] = r
    counts, issues, kinds, by_task = Counter(), Counter(), Counter(), defaultdict(Counter)
    seen = set()
    for trace, references in sorted(indexed.items()):
        path = (root / trace).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Trace escapes dataset root")
        current = {}
        with path.open(encoding="utf-8") as f:
            for line, text in enumerate(f, 1):
                e = json.loads(text)
                oid, k = e.get("observation_id"), e["kind"]
                if oid not in references:
                    continue
                r = references[oid]
                key = (trace,oid)
                if k == "model_start":
                    if line != r["request_line"] or key in seen:
                        raise ValueError("Mismatched request reference")
                    seen.add(key)
                    counts["requests"] += 1
                    current[oid] = {}
                elif k == "model_end":
                    if line != r["response_line"] or oid not in current:
                        raise ValueError("Mismatched response reference")
                    raw = e["response"]
                    result, images = inspect_native(raw)
                    issues.update(result)
                    counts["responses"] += 1
                    counts["verified_images"] += images
                    counts["native_responses_without_issues"] += not result
                    current[oid]["response"] = raw
                elif k == "protocol_error":
                    if not r["protocol_error"] or "response" not in current.get(oid,{}):
                        raise ValueError("Mismatched protocol rejection")
                    features = rejection_features(current[oid]["response"],e.get("error",""))
                    counts["protocol_rejections"] += 1
                    kinds[features["error_category"]] += 1
                    by_task[r["task"]][features["error_category"]] += 1
                    # Preserve trace line references for manual review; no generated text.
                    output.write(json.dumps(dict(episode=r["episode"],trace=trace,
                        observation_id=oid,response_line=r["response_line"],error_line=line,
                        recoverable=e.get("recoverable"),**features))+"\n")
                # Discard huge response data once a subsequent decision is observed.
                if k == "model_start":
                    current = {oid:current[oid]}
    if len(seen) != sum(len(x) for x in indexed.values()):
        raise ValueError("Missing trace references")
    expected_responses = sum(r["response_line"] is not None for g in indexed.values() for r in g.values())
    expected_errors = sum(r["protocol_error"] for g in indexed.values() for r in g.values())
    if counts["responses"] != expected_responses or counts["protocol_rejections"] != expected_errors:
        raise ValueError("Trace totals do not match decision export")
    return dict(counts=dict(counts),native_issues=dict(issues),rejection_categories=dict(kinds),
                by_task={k:dict(v) for k,v in by_task.items()})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--decisions",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    temp=a.out/"protocol_rejections.jsonl.tmp"
    with temp.open("w",encoding="utf-8") as f:
        summary=scan(a.root,read_decisions(a.decisions),f)
    temp.replace(a.out/"protocol_rejections.jsonl")
    (a.out/"forensics_summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()
