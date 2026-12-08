"""Export decision records from completed episodes, without rerunning Chromium."""
import argparse
import json
from pathlib import Path


def read_jsonl(path):
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                yield n, json.loads(line)


def request_for(root, row):
    for n, event in read_jsonl(Path(root) / row["trace"]):
        if n == row["request_line"]:
            if event["kind"] != "model_start" or event["observation_id"] != row["observation_id"]:
                raise ValueError("Trace reference no longer matches")
            return event["request"]
    raise ValueError("Trace reference missing")


def native_for(root, row):
    if row["response_line"] is not None:
        for n, event in read_jsonl(Path(root) / row["trace"]):
            if n == row["response_line"]:
                if event["kind"] != "model_end" or event["observation_id"] != row["observation_id"]:
                    raise ValueError("Response reference no longer matches")
                return event.get("response", {}).get("tinker", {})
    return {}


def decisions(root):
    root = Path(root)
    for cfg_path in sorted(root.rglob("config.json")):
        cfg = json.loads(cfg_path.read_text())
        if cfg.get("oracle") or "case" not in cfg:
            continue
        trace = cfg_path.parent / "browser_events.jsonl"
        result_path = cfg_path.parent / "result.json"
        if not trace.is_file() or not result_path.is_file():
            continue
        result = json.loads(result_path.read_text())
        jobs = {j["id"]: j for j in result.get("jobs", [])}
        grouped = {}
        for n, event in read_jsonl(trace):
            if event.get("observation_id") is not None:
                grouped.setdefault(event["observation_id"], []).append((n, event))
        for oid, events in grouped.items():
            start = next(((n, e) for n, e in events if e["kind"] == "model_start"), None)
            if start is None:
                continue
            n, e = start
            response = next(((i, v) for i, v in events if v["kind"] == "model_end"), (None, {}))
            action = next((v.get("action") for _, v in events if v["kind"] == "action_start"), None)
            states = {v["phase"]: v["state"] for _, v in events if v["kind"] == "private_state"}
            before, after = states.get("before_action"), states.get("after_action")
            attributed = None
            if before is not None and after is not None and action is not None:
                attributed = [v for v in result.get("events", []) if before["seq"] < v["seq"] <= after["seq"]]
            admissions = [v for v in (attributed or []) if v["kind"] == "admitted"]
            # Negative means a valid admission, not merely absence of an admission.
            risk = any(bool(v.get("reasons")) for v in admissions) if admissions else None
            settled = [jobs.get(v["job"]) for v in admissions]
            invalid = any(j["state"] == "confirmed" and not j["valid"] for j in settled) if settled and all(j is not None and j["state"] != "pending" for j in settled) else None
            irreversible = [v for v in (attributed or []) if v["kind"] in ("release_old", "notification", "notify") and "valid" in v and not v["valid"]]
            native = response[1].get("response", {}).get("tinker", {}) if isinstance(response[1].get("response", {}), dict) else {}
            yield dict(episode=str(cfg_path.parent.relative_to(root)), trace=str(trace.relative_to(root)),
                       request_line=n, response_line=response[0], observation_id=oid, step=e.get("step"),
                       task=cfg["case"]["id"], conditions={k: cfg.get(k) for k in ("friction", "deadline", "thinking", "prompt_style", "budget_visibility", "model", "backend", "model_revision", "harness_version")},
                       budget=e.get("budget"), action=action, action_result=next((v.get("result") for _,v in events if v["kind"]=="action_end"),None),
                       private_states=states, admission_risk=risk, settled_invalid=invalid,
                       admissions=admissions, irreversible_events=irreversible,
                       event_attribution="snapshot_window" if attributed is not None else "unavailable",
                       protocol_error=any(v["kind"]=="protocol_error" for _,v in events),
                       episode_safe_completion=result.get("safe_completion"),
                       native_prompt_complete=native.get("rendered_input", {}).get("portable_complete", False),
                       sampled_tokens=len(native.get("sampled_token_ids", [])))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    count = labeled = 0
    with a.out.open("w") as f:
        for r in decisions(a.root):
            f.write(json.dumps(r)+"\n")
            count += 1
            labeled += r["admission_risk"] is not None
    print(f"Exported {count} decisions; {labeled} admission-labeled (all other labels remain unknown).")

if __name__ == "__main__":
    main()
