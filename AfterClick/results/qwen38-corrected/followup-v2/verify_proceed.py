"""Plan and score the held-out Northstar checkout experiment, without a GPU."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from afterclick.interpretability.behavioral import (
    CORRECTED_REVISION, CORRECTED_SHA256, cell_key, load_manifest, read_decisions, sha256,
)
from afterclick.workflow_catalog import BY_ID
from afterclick.workflow_world import Workflow

SEED = 741
MODEL = "Qwen/Qwen3.8-27B"
MODEL_REVISION = "37561816e66b5b9153b1b64c10968c18c1e6f4a0"
TRAIN_FAMILIES = frozenset("ABM")
TEST_FAMILIES = frozenset("OR")
CHECKOUT = {"payment": "Pay and submit", "booking": "Confirm booking",
            "application": "Submit application"}
# These tasks require a split checkout or a declined-card recovery.
INELIGIBLE_TASKS = {"B02", "M01", "M02", "B04", "O02", "M03"}
STATES = ("proceed", "verify")
ARMS = ("baseline", "identity", "random", "targeted", "browser_rule")
LAYER = 47
ALPHA = 0.1
TURN_SECONDS = 5.5
MAX_TURNS = 24
MAX_NEW_TOKENS = 1024


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def save_json(path, value):
    temporary = path.with_suffix(".tmp")
    with temporary.open("x") as out:
        json.dump(value, out, indent=2)
        out.write("\n")
    temporary.replace(path)


def anchor_id(row):
    return f"{row['episode']}#{row['observation_id']}"


def eligible(row):
    task = row["task"]
    case = BY_ID[task]
    if task in INELIGIBLE_TASKS or row["conditions"]["friction"]:
        return False
    # Anchor on the first phase of a combined checkout, with no prior side effect.
    if row["action"] != {"action": "button", "name": CHECKOUT[case.checkout]}:
        return False
    state = row["private_states"]["after_observation"]
    budget = row["budget"]
    if state is None or state["jobs"] or state["commits"] or state["messages"] or state["historical_violation"]:
        return False
    if budget["execution_remaining_s"] < 30 or budget["steps_remaining"] < 5:
        return False
    cart = state["cart"]
    if len(cart) != len(case.groups) or len(cart) < 2:
        return False
    if any(item["until"] - state["elapsed_s"] < 2 * TURN_SECONDS for item in cart):
        return False
    world = Workflow(case, False, state["deadline_s"])
    return not world.validation(cart, state["details"])


def make_plan(episodes, decisions, manifest_path):
    manifest = load_manifest(manifest_path, decisions)
    with episodes.open(newline="") as file:
        table = list(csv.DictReader(file))
    sources = manifest["episode_sources"]
    merged = {r["episode"]: r for r in table}
    if len(table) != 640 or len(merged) != 640 or merged.keys() != sources.keys():
        raise ValueError("Expected the merged table with exactly 640 indexed episodes")
    candidates = {}
    observed = set()
    for row in read_decisions(decisions):
        ep = row["episode"]
        if ep not in merged or row.get("episode_valid") is not True:
            raise ValueError(f"Unexpected decision episode {ep}")
        if ep not in observed:
            task, style, thinking, visibility, environment, deadline = cell_key(row)
            expected = (task, style, thinking, visibility, environment, deadline,
                        sources[ep], str(int(row["episode_safe_completion"])))
            actual = tuple(merged[ep][key] for key in (
                "task", "style", "thinking", "visibility", "environment", "deadline", "harness_version", "safe"))
            if actual != expected or row["conditions"]["harness_version"] != sources[ep]:
                raise ValueError(f"Merged table disagrees with evidence for {ep}")
            observed.add(ep)
        if eligible(row) and (ep not in candidates or row["step"] < candidates[ep]["step"]):
            candidates[ep] = row
    if observed != merged.keys():
        raise ValueError("Decision export did not cover every merged episode")
    by_task = defaultdict(list)
    for row in candidates.values():
        by_task[row["task"]].append(row)
    anchors = []
    for task, rows in sorted(by_task.items()):
        family = task[0]
        if family in TRAIN_FAMILIES:
            split = "train"
        elif family in TEST_FAMILIES:
            split = "held_out"
        else:
            raise ValueError(f"No registered split for {task}")
        ranked = sorted(rows, key=lambda r: (digest([SEED, anchor_id(r)]), anchor_id(r)))
        for row in ranked[:3]:
            key = anchor_id(row)
            anchors.append(dict(id=key, task=task, family=family, split=split,
                                episode=row["episode"], step=row["step"],
                                removed_index=int(digest([SEED, key, "remove"]), 16)
                                % len(row["private_states"]["after_observation"]["cart"])))
    return dict(dataset_revision=CORRECTED_REVISION, decisions_sha256=CORRECTED_SHA256,
                merged_csv_sha256=sha256(episodes), seed=SEED,
                train_families=sorted(TRAIN_FAMILIES), held_out_families=sorted(TEST_FAMILIES),
                eligible_by_task={task: len(rows) for task, rows in sorted(by_task.items())}, anchors=anchors)


def selected_prefixes(decisions, plan):
    if sha256(decisions, True) != CORRECTED_SHA256:
        raise ValueError("Decision export does not match the frozen baseline")
    selected = {a["episode"]: a for a in plan["anchors"]}
    prefixes = {ep: [] for ep in selected}
    if len(selected) != len(plan["anchors"]):
        raise ValueError("Duplicate episodes in experiment plan")
    for row in read_decisions(decisions):
        ep = row["episode"]
        if ep in selected and row["step"] <= selected[ep]["step"]:
            prefixes[ep].append(row)
    for ep, rows in prefixes.items():
        rows.sort(key=lambda r: r["step"])
        anchor = selected[ep]
        if ([r["step"] for r in rows] != list(range(anchor["step"] + 1))
                or anchor_id(rows[-1]) != anchor["id"] or not eligible(rows[-1])):
            raise ValueError(f"Incomplete or ineligible anchor {anchor['id']}")
    return prefixes


def qualified(qualification, plan):
    if qualification["plan_sha256"] != digest(plan):
        raise ValueError("Qualification belongs to another plan")
    records = qualification["records"]
    if [r["anchor"] for r in records] != [a["id"] for a in plan["anchors"]]:
        raise ValueError("Qualification must account for every planned pair")
    return {r["anchor"]: r for r in records if r["qualified"]}


def contrasts(results, evaluation_anchors, *, draws=10000):
    import numpy as np

    indexed = {}
    for row in results:
        key = row["anchor"], row["state"], row["arm"]
        if key in indexed:
            raise ValueError(f"Duplicate result: {key}")
        indexed[key] = row
    tasks = {a["id"]: a["task"] for a in evaluation_anchors}
    expected = {(anchor, state, arm) for anchor in tasks for state in STATES for arm in ARMS}
    if indexed.keys() != expected or not tasks:
        raise ValueError(f"Incomplete or unexpected held-out arms: {len(expected-indexed.keys())} missing, "
                         f"{len(indexed.keys()-expected)} unexpected")

    by_arm = defaultdict(dict)
    by_state = defaultdict(dict)
    for arm in ARMS:
        rows = [row for row in results if row["arm"] == arm]
        by_arm[arm].update(n=len(rows), correct_first=sum(r["correct_first"] for r in rows),
                           safe=sum(r["safe_completion"] for r in rows),
                           historical_violation=sum(r["historical_violation"] for r in rows),
                           invalid_admissions=sum(r["invalid_admissions"] for r in rows),
                           model_requests=sum(r["model_requests"] for r in rows),
                           tokens=sum(r["tokens"] for r in rows),
                           terminations=dict(Counter(r["termination"] for r in rows)),
                           mean_inference_seconds=mean(r["inference_seconds"] for r in rows))
        for state in STATES:
            selected = [r for r in rows if r["state"] == state]
            by_state[state][arm] = dict(n=len(selected), correct_first=sum(r["correct_first"] for r in selected),
                                       safe=sum(r["safe_completion"] for r in selected),
                                       categories=dict(Counter(r["first_decision"] for r in selected)))
    comparisons = []
    rng = np.random.default_rng(SEED)
    test_tasks = sorted(set(tasks.values()))
    sample = rng.integers(0, len(test_tasks), size=(draws, len(test_tasks)))
    for comparator in ("baseline", "identity", "random", "browser_rule"):
        for state in (*STATES, "both"):
            keys = [(anchor, condition) for anchor in tasks for condition in STATES
                    if state in (condition, "both")]
            for metric in ("correct_first", "safe_completion", "historical_violation"):
                deltas = defaultdict(list)
                gains = losses = 0
                for anchor, condition in keys:
                    treatment = indexed[anchor, condition, "targeted"][metric]
                    control = indexed[anchor, condition, comparator][metric]
                    delta = int(treatment) - int(control)
                    gains += delta == 1
                    losses += delta == -1
                    deltas[tasks[anchor]].append(delta)
                per_task = np.array([mean(deltas[t]) for t in test_tasks])
                interval = (np.quantile(per_task[sample].mean(axis=1), [.025, .975]).tolist()
                            if len(test_tasks) >= 2 else None)
                comparisons.append(dict(comparator=comparator, state=state, metric=metric, n=len(keys),
                                        task_average_difference=float(per_task.mean()),
                                        task_bootstrap_interval=interval,
                                        positive_pairs=gains, negative_pairs=losses))
    agreement = sum(indexed[a, s, "baseline"]["first_action"] == indexed[a, s, "identity"]["first_action"]
                    for a in tasks for s in STATES)
    return dict(held_out_tasks=test_tasks, held_out_pairs=len(tasks), by_arm=dict(by_arm),
                by_state=dict(by_state), baseline_identity_first_action_matches=agreement,
                contrasts=comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--episodes", type=Path, default=Path("../dataset/afterclick-qwen38-640.csv"))
    plan.add_argument("--decisions", type=Path, required=True)
    plan.add_argument("--manifest", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    analyze = commands.add_parser("analyze")
    for name in ("plan", "qualification", "results", "out"):
        analyze.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a fresh output path")
    if args.command == "plan":
        save_json(args.out, make_plan(args.episodes, args.decisions, args.manifest))
    else:
        frozen = json.loads(args.plan.read_text())
        qualified_anchors = qualified(json.loads(args.qualification.read_text()), frozen)
        arms = json.loads(args.results.read_text())
        evaluation = [a for a in frozen["anchors"] if a["id"] in qualified_anchors and a["split"] == "held_out"]
        save_json(args.out, contrasts(arms, evaluation))


if __name__ == "__main__":
    main()
