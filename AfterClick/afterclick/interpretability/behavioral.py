"""Reproduce behavioral tables from an immutable decision export."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from ..workflow_catalog import BY_ID

STYLES = ("natural", "guided")
MODES = ("nonthinking", "thinking")
VIS = ("hidden", "countdown")
FRICTION = ("clean", "friction")
DEADLINES = ("tight", "lenient")
FACTORS = (("guidance", 1, STYLES), ("thinking", 2, MODES),
           ("countdown", 3, VIS), ("friction", 4, FRICTION),
           ("deadline", 5, DEADLINES))


def read_decisions(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def sha256(path, uncompressed=False):
    h = hashlib.sha256()
    opener = gzip.open if uncompressed and str(path).endswith(".gz") else open
    with opener(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def cell_key(row):
    task, cfg, kind, visibility, rep, cell = row["episode"].split("/")
    style, mode = cfg.split("-")
    case, friction, deadline = cell.split("-")
    c = row["conditions"]
    if (task != row["task"] or task != case or kind != "model" or rep != "1"
            or c["prompt_style"] != style or c["thinking"] != (mode == "thinking")
            or c["friction"] != (friction == "friction") or c["budget_visibility"] != visibility):
        raise ValueError("Episode path and conditions disagree: " + row["episode"])
    return task, style, mode, visibility, friction, deadline


def write_csv(path, rows):
    if not rows:
        raise ValueError("Cannot write empty table: " + str(path))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


V6 = "rebaseline-6-mechanistic-corrected"
V7 = "rebaseline-7-lexical-tool-arguments"
CORRECTED = {"A02", "B03", "M02", "M03"}
CORRECTED_REVISION = "064b16ab13d71ecd012383fa3dae5b5c0df2f921"
CORRECTED_SHA256 = "f1180f06675563d4935947939211f7c744648989ae8c49aba1c9280d0de74e1c"
ORIGINAL_REVISION = "b91fffcec73fab734987e9e10bcd5145a5aa13bb"
ORIGINAL_SHA256 = "bdc628b1e27e5ba70d746e2c3a2ccc7dbff2986403b0dc224d7880d167402c66"


def load_manifest(path, decisions):
    if path is None:
        return None
    manifest = json.loads(path.read_text())
    if manifest.get("baseline") != "selectively-corrected-640" or manifest.get("original_revision") != ORIGINAL_REVISION:
        raise ValueError("Unexpected baseline manifest")
    if (manifest.get("decisions_sha256") != CORRECTED_SHA256
            or sha256(decisions, True) != CORRECTED_SHA256):
        raise ValueError("Decision export does not match pinned corrected baseline")
    return manifest


def analyze(rows, manifest=None):
    episodes = defaultdict(list)
    ids = set()
    versions, models = set(), set()
    for r in rows:
        key = (r["episode"], r["observation_id"])
        if key in ids:
            raise ValueError("Duplicate observation: " + repr(key))
        ids.add(key)
        if r.get("episode_valid") is not True:
            raise ValueError("Invalid episode included: " + r["episode"])
        versions.add(r["conditions"]["harness_version"])
        models.add(r["conditions"]["model"])
        episodes[cell_key(r)].append(r)
    expected = set(itertools.product(sorted(BY_ID), STYLES, MODES, VIS, FRICTION, DEADLINES))
    if set(episodes) != expected:
        raise ValueError(f"Factorial coverage mismatch: {len(expected-set(episodes))} missing, {len(set(episodes)-expected)} extra")
    if len(models) != 1 or not versions <= {V6, V7}:
        raise ValueError("Mixed models or unexpected collection versions")
    sources = {}
    for key, rr in episodes.items():
        ep_versions = {r["conditions"]["harness_version"] for r in rr}
        if len(ep_versions) != 1:
            raise ValueError("Mixed collection versions inside an episode")
        sources[rr[0]["episode"]] = next(iter(ep_versions))
    if manifest is not None:
        expected_sources = {ep: V7 if ep.split("/")[0] in CORRECTED else V6 for ep in sources}
        if (sources != expected_sources or sources != manifest.get("episode_sources")
                or manifest.get("episodes") != len(sources)
                or manifest.get("retained_v6") != 512 or manifest.get("replaced_v7") != 128
                or set(manifest.get("corrected_tasks", [])) != CORRECTED
                or manifest.get("decisions") != len(ids)):
            raise ValueError("Manifest and selective replacement design disagree")
        n_safe = sum(int(rr[0]["episode_safe_completion"]) for rr in episodes.values())
        if manifest.get("safe_completions") != n_safe or manifest.get("safe_rate") != n_safe / len(sources):
            raise ValueError("Manifest outcome totals disagree")
    elif len(versions) != 1:
        raise ValueError("Mixed versions require the pinned baseline manifest")
    episode_rows, admission_rows = [], []
    all_reasons, missing_counts, protocol_tasks = Counter(), Counter(), Counter()
    missing_budget_fractions=[]
    missing_group_counts=Counter()
    for key, rr in sorted(episodes.items()):
        rr.sort(key=lambda r: r["step"])
        first = rr[0]
        if any((r["episode_safe_completion"], r["episode_termination"]) !=
               (first["episode_safe_completion"], first["episode_termination"]) for r in rr):
            raise ValueError("Inconsistent episode labels")
        seen, streak, max_streak = set(), 0, 0
        incomplete = 0
        for r in rr:
            for state in r["private_states"].values():
                seen.update(x["g"] for x in state.get("cart", []))
                seen.update(x["g"] for j in state.get("jobs", []) for x in j["items"])
            if r["protocol_error"]:
                streak += 1
                max_streak = max(max_streak, streak)
                protocol_tasks[key[0]] += 1
            else:
                streak = 0
            for a in r["admissions"]:
                all_reasons.update(a["reasons"])
                group = a["group"]
                required = set(range(len(BY_ID[key[0]].groups))) if group is None else {group}
                job = next((j for j in r["private_states"].get("after_action", {}).get("jobs", [])
                            if j["id"] == a["job"]), None)
                counts = Counter(x["g"] for x in job["items"]) if job is not None else None
                absent = required-set(counts) if counts is not None else None
                duplicate = sum(counts[g]>1 for g in required) if counts is not None else None
                remaining = 1-a["elapsed_s"]/r["budget"]["workflow_budget_s"]
                if "missing_or_duplicate_selection" in a["reasons"]:
                    incomplete += 1
                    missing_counts["labeled"] += 1
                    if absent is not None:
                        missing_counts["resolved"] += 1
                        missing_counts["missing_only"] += bool(absent) and not duplicate
                        missing_counts["duplicate_only"] += bool(duplicate) and not absent
                        missing_counts["both"] += bool(absent) and bool(duplicate)
                        missing_counts["missing_never_observed_in_cart_or_jobs"] += bool(absent) and not bool(absent & seen)
                        missing_counts["more_than_half_budget"] += remaining > .5
                        missing_group_counts[len(absent)]+=1
                        missing_budget_fractions.append(remaining)
                admission_rows.append(dict(episode=r["episode"], observation_id=r["observation_id"],
                    task=key[0], admission_job=a["job"], group=group, violation=bool(a["reasons"]),
                    confirmed_invalid=r["settled_invalid"], reasons=";".join(a["reasons"]),
                    missing_groups=len(absent) if absent is not None else None,
                    duplicate_groups=duplicate, missing_previously_observed_in_cart_or_jobs=bool(absent & seen) if absent is not None else None,
                    workflow_fraction_remaining=round(remaining,6)))
        episode_rows.append(dict(episode=first["episode"], task=key[0], harness_version=sources[first["episode"]], style=key[1], thinking=key[2],
            visibility=key[3], environment=key[4], deadline=key[5], safe=int(first["episode_safe_completion"]),
            termination=first["episode_termination"], decisions=len(rr), responses=sum(r["response_line"] is not None for r in rr),
            native_complete=sum(r["native_prompt_complete"] for r in rr), actions=sum(r["action"] is not None for r in rr),
            protocol_errors=sum(r["protocol_error"] for r in rr), max_protocol_streak=max_streak,
            admissions=sum(len(r["admissions"]) for r in rr), risky_admissions=sum(r["admission_risk"] is True for r in rr),
            confirmed_invalid=sum(r["settled_invalid"] is True for r in rr), incomplete_admissions=incomplete,
            invalid_irreversible=sum(len(r["irreversible_events"]) for r in rr)))
    success = {k: int(v[0]["episode_safe_completion"]) for k,v in episodes.items()}
    contrasts = []
    for name, i, (lo, hi) in FACTORS:
        counts = Counter((v,success[k[:i]+(hi,)+k[i+1:]]) for k,v in success.items() if k[i]==lo)
        n=sum(counts.values())
        contrasts.append(dict(factor=name, low=lo, high=hi, pairs=n, improved=counts[0,1],
            worsened=counts[1,0], both_safe=counts[1,1], both_failed=counts[0,0],
            change_pp=round(100*(counts[0,1]-counts[1,0])/n,6)))
    per_task=[]
    for t in sorted(BY_ID):
        e=[r for r in episode_rows if r["task"]==t]
        per_task.append(dict(task=t,episodes=len(e),safe=sum(r["safe"] for r in e),
            decisions=sum(r["decisions"] for r in e),protocol_errors=sum(r["protocol_errors"] for r in e),
            admissions=sum(r["admissions"] for r in e),risky_admissions=sum(r["risky_admissions"] for r in e),
            confirmed_invalid=sum(r["confirmed_invalid"] for r in e),invalid_irreversible=sum(r["invalid_irreversible"] for r in e)))
    summary = dict(harness_version="selectively-corrected-640" if manifest is not None else next(iter(versions)),
        episode_versions=dict(Counter(sources.values())),model=next(iter(models)),episodes=len(episodes),
        safe=sum(success.values()),safe_rate=sum(success.values())/len(episodes),decisions=len(ids),
        responses=sum(r["responses"] for r in episode_rows),native_complete=sum(r["native_complete"] for r in episode_rows),
        actions=sum(r["actions"] for r in episode_rows),
        terminations=dict(Counter(r["termination"] for r in episode_rows)),
        protocol_errors=sum(protocol_tasks.values()),protocol_by_task=dict(protocol_tasks),
        episodes_with_protocol_errors=sum(r["protocol_errors"]>0 for r in episode_rows),
        longest_protocol_streak=max(r["max_protocol_streak"] for r in episode_rows),
        admissions=len(admission_rows),risky_admissions=sum(r["violation"] for r in admission_rows),
        confirmed_invalid=sum(r["confirmed_invalid"] is True for r in admission_rows),
        episodes_with_confirmed_invalid=sum(r["confirmed_invalid"]>0 for r in episode_rows),
        violation_reasons=dict(all_reasons),missing_selection_analysis=dict(missing_counts),
        missing_groups_distribution=dict(missing_group_counts),
        median_fraction_budget_remaining_at_incomplete_admission=statistics.median(missing_budget_fractions) if missing_budget_fractions else None,
        configurations=[dict(style=s,thinking=m,episodes=160,safe=sum(v for k,v in success.items() if k[1:3]==(s,m))) for s,m in itertools.product(STYLES,MODES)],
        caveats=["Decision records are not independent samples.", "Admission labels are conditional on an admission; unknown is not safe.",
                 "Protocol rejection causes require raw response and feedback review.", "No provider neural activations are present.",
                 "Missing groups observed in cart/jobs means recorded state, not model perception.",
                 "Selective v7 reruns used different concurrency; cross-version latency comparisons are confounded."])
    return episode_rows, contrasts, per_task, summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decisions",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--manifest",type=Path,help="Required for selectively corrected baseline")
    a=p.parse_args()
    episodes, contrasts, per_task, summary=analyze(read_decisions(a.decisions),load_manifest(a.manifest,a.decisions))
    summary["decisions_uncompressed_sha256"]=sha256(a.decisions,True)
    a.out.mkdir(parents=True,exist_ok=True)
    write_csv(a.out/"episode_results.csv",episodes)
    write_csv(a.out/"factor_contrasts.csv",contrasts)
    write_csv(a.out/"failure_analysis.csv",per_task)
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    print(f"{summary['episodes']} episodes, {summary['safe']} safe, {summary['decisions']} decisions")

if __name__=="__main__":
    main()

