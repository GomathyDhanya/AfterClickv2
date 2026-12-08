"""Text-only countdown counterfactuals; the browser evidence stays unchanged."""
import argparse
import copy
import json
from pathlib import Path
from .collect import read_jsonl, request_for

MARK = "\n\nRuntime budget (sampled before this decision):\n"


def countdown(b, fraction):
    w = b["workflow_budget_s"]
    e = b["execution_budget_s"]
    left = w * fraction
    return (MARK + f"Nominal workflow time remaining: {left:.1f} / {w:.1f} seconds (individual resource deadlines vary).\n"
            f"Agent execution time remaining: {e-w+left:.1f} / {e:.1f} seconds (includes recovery time).\n"
            f"Decision steps remaining: {b['steps_remaining']} / {b['steps_limit']} (including the current decision; rejected calls also count).")


def variant(payload, budget, fraction):
    p = copy.deepcopy(payload)
    content = p["messages"][-1]["content"]
    assert p["messages"][-1]["role"] == "user" and content[0]["type"] == "text"
    text = content[0]["text"].split(MARK, 1)[0]
    content[0]["text"] = text + countdown(budget, fraction)
    return p


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--decisions", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--limit", type=int, default=32)
    p.add_argument("--low", type=float, default=.1)
    p.add_argument("--high", type=float, default=.8)
    a = p.parse_args()
    if not 0 <= a.low < a.high <= 1 or a.limit < 1:
        p.error("Require 0 <= low < high <= 1 and positive limit")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with a.out.open("w") as f:
        for _, r in read_jsonl(a.decisions):
            if r.get("episode_valid") is not True or r["budget"] is None or r["action"] is None:
                continue
            # Validate request is available without duplicating its image bytes.
            request_for(a.root, r)
            f.write(json.dumps({"decision": r, "low": a.low, "high": a.high,
                                "intervention": "text_only_countdown_not_world_state"})+"\n")
            count += 1
            if count >= a.limit:
                break
    print(f"Exported {count} matched prompt references.")

if __name__ == "__main__":
    main()
