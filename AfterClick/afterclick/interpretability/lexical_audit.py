"""Counterfactual parser audit of recorded v6 rejections; never executes browser tools."""
import argparse
import json
import hashlib
from collections import Counter, defaultdict
from pathlib import Path

from ..tinker_backend import BASE_MODEL, normalize_numeric_text
from ..workflow_study import TOOLS, parse


def audit(root, rejections, tokenizer):
    refs = defaultdict(dict)
    with rejections.open() as f:
        for line in f:
            row = json.loads(line)
            if row["error_category"] == "argument_type":
                refs[row["trace"]][row["response_line"]] = row
    counts, tasks, reasons, examples = Counter(), defaultdict(Counter), Counter(), {}
    expected = sum(len(r) for r in refs.values())
    try:
        tokenizer_sha = hashlib.sha256(tokenizer.backend_tokenizer.to_str().encode()).hexdigest()
    except (AttributeError, TypeError, ValueError):
        tokenizer_sha = None
    for trace, targets in sorted(refs.items()):
        path = (root / trace).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Trace escapes dataset root")
        with path.open() as f:
            for n, line in enumerate(f, 1):
                if n not in targets:
                    continue
                row = targets[n]
                event = json.loads(line)
                if event["kind"] != "model_end" or event["observation_id"] != row["observation_id"]:
                    raise ValueError("Mismatched trace reference")
                raw = event["response"]
                native = raw["tinker"]
                recorded_sha = (native.get("renderer_provenance") or {}).get("tokenizer_serialization_sha256")
                if recorded_sha and tokenizer_sha != recorded_sha:
                    raise ValueError("Tokenizer fingerprint differs from the recorded v6 tokenizer")
                counts["tokenizer_verified" if recorded_sha else "tokenizer_fingerprint_unavailable"] += 1
                choice = raw["choices"][0]
                calls = choice["message"]["tool_calls"]
                if (len(calls) != 1 or choice["finish_reason"] != "tool_calls"
                        or native.get("clean_parse") is not True or native.get("stop_reason") != "stop"):
                    raise ValueError("Unexpected rejection envelope")
                entry, report = normalize_numeric_text(calls[0], TOOLS, tokenizer,
                                                       native["sampled_token_ids"])
                counts["checked"] += 1
                patched = { "choices": [{**choice, "message": {**choice["message"], "tool_calls": [entry]}}]}
                try:
                    parse(patched)
                except (ValueError, TypeError, KeyError) as exc:
                    status = "still_rejected"
                    reason = (report or {}).get("reason", str(exc))
                    reasons[reason] += 1
                else:
                    status = "strict_parser_accepts"
                    if not report or report["status"] != "restored":
                        raise ValueError("Acceptance without lexical restoration")
                counts[status] += 1
                tasks[row["episode"].split("/")[0]][status] += 1
                key = (status, (report or {}).get("tool"), (report or {}).get("reason"))
                if key not in examples:
                    examples[key] = {"trace": trace, "response_line": n, "normalization": report}
    if counts["checked"] != expected:
        raise ValueError("Missing response references")
    return {"tokenizer_sha256": tokenizer_sha, "counts": dict(counts), "by_task": {k: dict(v) for k,v in tasks.items()},
            "unresolved_reasons": dict(reasons), "examples": list(examples.values()),
            "interpretation": "Offline parser acceptance only; not executed actions or counterfactual task success."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--rejections", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    from tinker_cookbook.tokenizer_utils import get_tokenizer
    data = audit(a.root, a.rejections, get_tokenizer(BASE_MODEL))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
