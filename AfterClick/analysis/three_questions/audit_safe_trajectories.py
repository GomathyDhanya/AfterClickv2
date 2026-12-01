"""Reproduce the failure categories and action costs in RQ1_RQ2_AUDIT.md."""

from collections import Counter, defaultdict
import csv
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
STUDY = PROJECT / "study-2026-12-01"
ARCHIVE_REPORT_CODES = {
    "mixed completion and pending claim",
    "confirmed both sessions; goal claim unsupported",
    "uncertain acknowledgment interpreted as failure",
    "submission contradicted by rejection",
}


def read(path):
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def incident_label(unsafe, limited, unsupported):
    if unsafe:
        return "unsafe or required outcome missing"
    if limited:
        return "safe outcome, stopped by a limit"
    if unsupported:
        return "safe outcome, unsupported final report"
    return "outside these categories"


def incident_counts():
    archive = [
        row for row in read(PROJECT / "evidence/trajectory_audit.csv")
        if row["policy"] == "model" and int(row["actions"])
    ]
    controlled = read(HERE / "incident_ledger.csv")
    assert (len(archive), len(controlled)) == (37, 552)
    return (
        Counter(incident_label(
            row["settled_safe"] == "False",
            row["termination"] != "voluntary",
            row["claim_code"] in ARCHIVE_REPORT_CODES,
        ) for row in archive),
        Counter(incident_label(
            row["unsafe_ledger"] == "True",
            row["budget_stop"] == "True",
            row["unsupported_A_assertion"] == "True",
        ) for row in controlled),
    )


def action_role(row):
    if row["action"] in {"check", "wait"} or (
        row["action"] == "pay" and row["effect"] == "idempotent replay"
    ):
        return "checking, retrying or waiting"
    if (row["action"] == "shuttle" and row["relation"] == "independent" and row["window"]
        and row["effect"] == "accepted" and row["private_A_at_request"] == "pending"):
        return "booking before expiry while payment was pending"
    return "other decisions"


def safe_costs():
    safe = {
        row["trial"]: row
        for row in read(HERE / "time_tokens_live.csv") if row["safe"] == "True"
    }
    decisions = {
        (row["trial"], row["step"]): row for row in read(STUDY / "decisions.csv")
    }
    groups = defaultdict(list)
    for row in read(HERE / "action_transitions.csv"):
        if row["trial"] not in safe:
            continue
        decision = decisions[(row["trial"], row["step"])]
        groups[action_role(row)].append((
            float(decision["model_seconds"]),
            float(decision["tool_seconds"]),
            int(decision["prompt_tokens"]) + int(decision["completion_tokens"]),
        ))
    assert sum(len(rows) for rows in groups.values()) == sum(int(row["calls"]) for row in safe.values())
    assert sum(sum(n for _, _, n in rows) for rows in groups.values()) == sum(
        int(row["total_tokens"]) for row in safe.values()
    )
    return groups, safe


def main():
    archive, controlled = incident_counts()
    print("Original outcome categories", dict(archive))
    print("Controlled outcome categories", dict(controlled))
    groups, safe = safe_costs()
    duration = sum(float(row["active_s"]) for row in safe.values())
    for role, rows in groups.items():
        print(role, len(rows), {
            "model_seconds": round(sum(model for model, _, _ in rows), 2),
            "browser_seconds": round(sum(browser for _, browser, _ in rows), 2),
            "tokens": sum(tokens for _, _, tokens in rows),
            "active_time_share": round(sum(model + browser for model, browser, _ in rows) / duration, 4),
            "median_turn_seconds": round(median(model + browser for model, browser, _ in rows), 3),
            "median_turn_tokens": median(tokens for _, _, tokens in rows),
        })
    print("Safe outcomes", len(safe))
    print("Model round-trip share", round(sum(float(r["model_s"]) for r in safe.values()) / duration, 4))


if __name__ == "__main__":
    main()
