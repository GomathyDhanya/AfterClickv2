"""Join saved user prompts, model requests, and outcomes for the two AfterClick corpora."""

import csv
import json
from pathlib import Path

ANALYSIS = Path(__file__).resolve().parent
PROJECT = ANALYSIS.parent.parent
ARCHIVE = PROJECT.parent
LIVE = PROJECT / "study-2026-12-01"
EVIDENCE = PROJECT / "evidence"


def read_csv(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def first_logged_request(path):
    with path.open() as handle:
        for line in handle:
            event = json.loads(line)
            if event["kind"] == "model_start":
                messages = event["request"]["messages"]
                user_message = messages[-1]["content"]
                if isinstance(user_message, list):
                    user_message = next(part["text"] for part in user_message if part["type"] == "text")
                return user_message, messages[0]["content"]
    return "", ""


def checked_request(path, prompt):
    user_message, system_prompt = first_logged_request(path)
    if user_message:
        expected = f"User request: {prompt}"
        if user_message.splitlines()[0] != expected:
            raise ValueError(f"Logged request differs from the manifest in {path}")
    return bool(user_message), system_prompt


def archive_rows():
    index = {row["trial"]: row for row in read_csv(EVIDENCE / "history" / "index.csv")}
    for row in read_csv(EVIDENCE / "trajectory_audit.csv"):
        trial = row["trial"]
        record = EVIDENCE / "history" / f"{trial}.json"
        prompt = json.loads(record.read_text())["manifest"]["task"]
        source = next(
            ARCHIVE / path
            for path in json.loads(index[trial]["sources"])
            if "!/" not in path and (ARCHIVE / path / "browser_events.jsonl").exists()
        )
        logged, system = checked_request(source / "browser_events.jsonl", prompt)
        yield dict(
            corpus="archive", trial=trial, policy=row["policy"], version_or_stage=row["version"],
            task_relation=row["scenario"], prompt=prompt, system_prompt=system, prompt_verified_in_request=logged,
            feedback=row["fault"], actions=row["actions"], termination=row["termination"],
            pending_at_exit=row["pending_terminal"], settled_safe=row["settled_safe"],
            claim_assessment=row["claim_code"], final_claim=row["claim"],
            outcome_record=str(record.relative_to(ARCHIVE)),
            browser_log=str((source / "browser_events.jsonl").relative_to(ARCHIVE)),
        )


def controlled_rows():
    for row in read_csv(ANALYSIS / "live_paths.csv"):
        trial = row["trial"]
        folder = LIVE / trial
        cfg = json.loads((folder / "config.json").read_text())
        result = json.loads((folder / "result.json").read_text())
        prompt = cfg["task"]
        logged, system = checked_request(folder / "browser_events.jsonl", prompt)
        assert logged and system.endswith(cfg["guidance"])
        assert (str(result["goal_met"]), str(result["safe_resolution"])) == (row["goal_met"], row["safe"])
        yield dict(
            corpus="controlled", trial=trial, policy="model", version_or_stage=row["rq"],
            task_relation=row["relation"], prompt=prompt, system_prompt=system, prompt_verified_in_request=logged,
            feedback=row["feedback"], actions=row["actions"], termination=row["termination"],
            assigned_outcome=row["outcome"], window=row["window"], pending_at_exit=row["terminal_state"] == "pending",
            goal_met=row["goal_met"], settled_safe=row["safe"],
            saw_definitive_payment_receipt=row["ever_observed_final_A"], claim_assessment=row["claim_assessment"],
            final_claim=row["final_message"], action_sequence=row["action_sequence"],
            outcome_record=str((folder / "result.json").relative_to(ARCHIVE)),
            browser_log=str((folder / "browser_events.jsonl").relative_to(ARCHIVE)),
        )


def main():
    archived = list(archive_rows())
    controlled = list(controlled_rows())
    assert len(archived) == 84 and len(controlled) == 552
    assert sum(row["policy"] == "model" for row in archived) == 41
    rows = archived + controlled
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (ANALYSIS / "prompt_trajectory_inventory.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
