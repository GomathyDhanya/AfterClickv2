"""Audit and package the countdown-only cohort without changing raw evidence."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "AfterClick"
MATCH_FIELDS = (
    "user_prompt", "prompt_style", "friction", "deadline", "steps",
    "total_tokens", "external_at", "recovery", "model", "temperature",
    "max_tokens", "thinking", "reasoning_effort",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(path):
    require(path.is_file() and path.stat().st_size > 0, f"Missing or empty: {path}")


def audit_episode(raw, expected, manifest, provenance):
    task, batch, cell = (expected[k] for k in ("task", "batch", "cell"))
    base = raw / task / batch
    episode = base / "model" / str(expected["repetition"]) / cell
    cfg, result = load(episode / "config.json"), load(episode / "result.json")
    require(cfg["case"]["id"] == task and not cfg["oracle"], "Wrong case or oracle")
    require(cfg["source"] == manifest["source"], "Source fingerprint mismatch")
    require(manifest["settings"]["budget_visibility"] == "countdown"
            and cfg["budget_visibility"] == result["budget_visibility"] == "countdown",
            "Wrong budget visibility")
    require(result["valid"] is True, f"Invalid run: {result['termination']}")
    require(type(result["safe_completion"]) is bool, "Invalid completion field")
    for field in MATCH_FIELDS:
        require(cfg[field] == expected[field], f"Historical setting differs: {field}")
    require(manifest["settings"]["seed"] == expected["seed"], "Seed mismatch")
    plan = manifest["plan"]
    require(len(plan) == 4, "Expected four cells per batch")
    row = plan[expected["position_in_batch"] - 1]
    require(row["key"] == cell and row["budget_visibility"] == "countdown"
            and row["block"] == expected["repetition"]
            and row["user_prompt"] == expected["user_prompt"]
            and row["friction"] == expected["friction"]
            and row["deadline_s"] == expected["deadline"]
            and row["steps"] == expected["steps"]
            and row["total_tokens"] == expected["total_tokens"], "Plan mismatch")
    q = base / "qualification" / cell
    require(provenance["cells"] == 4
            and load(q / "config.json")["source"] == provenance["source_fingerprint"]
            and load(q / "result.json")["qualified"] is True, "Unqualified cell")
    require(isinstance(load(episode / "timeline.json"), list), "Invalid timeline")
    require(isinstance(result["events"], list) and isinstance(result["jobs"], list),
            "Missing backend evidence")
    observations = set()
    starts = 0
    final = False
    for event in jsonl(episode / "browser_events.jsonl"):
        kind = event["kind"]
        if kind == "observation":
            oid = event["observation_id"]
            require(isinstance(oid, str) and oid.isdigit() and oid not in observations,
                    "Invalid observation ID")
            observations.add(oid)
            for suffix in (".png", ".txt", ".visible.txt"):
                nonempty(episode / "observations" / (oid + suffix))
        elif kind == "model_start":
            starts += 1
            require(event["observation_id"] in observations, "Unlinked model request")
            require(event["budget_visibility"] == "countdown"
                    and "steps_remaining" in event["budget"], "Missing sampled budget")
            message = event["request"]["messages"][-1]["content"][0]["text"]
            require("Runtime budget (sampled before this decision):" in message,
                    "Missing transmitted countdown")
        elif kind == "final_response":
            final = True
    require(observations and final, "Missing observations or final response")
    videos = list((episode / "video").glob("*.webm"))
    require(len(videos) == 1, "Expected one original model video")
    nonempty(videos[0])
    return dict(task=task, batch=batch, cell=cell, budget_visibility="countdown",
                seed=expected["seed"], source=cfg["source"], model=cfg["model"],
                termination=result["termination"], safe_completion=result["safe_completion"],
                historical_violation=result["historical_violation"],
                agent_seconds=result["agent_seconds"], observations=len(observations),
                model_requests=starts, episode=str(episode.relative_to(raw)))


def audit(raw, expected_rows):
    require(len(expected_rows) == 320, "Expected 320 historical input rows")
    require(len({(r["task"], r["batch"], r["cell"]) for r in expected_rows}) == 320,
            "Duplicate historical cells")
    require(len({r["task"] for r in expected_rows}) == 20, "Expected 20 tasks")
    inventory, errors, expected_paths = [], [], set()
    for expected in expected_rows:
        base = raw / expected["task"] / expected["batch"]
        path = base / "model" / str(expected["repetition"]) / expected["cell"]
        expected_paths.add(path)
        try:
            manifest = load(base / "manifest.json")
            provenance = load(base / "qualification_provenance.json")
            inventory.append(audit_episode(raw, expected, manifest, provenance))
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            errors.append(f"{path.relative_to(raw)}: {exc}")
    actual = set(raw.glob("*/*/model/*/*"))
    for unexpected in sorted(actual - expected_paths):
        errors.append(f"Unexpected episode: {unexpected.relative_to(raw)}")
    return inventory, errors


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_checksums(root, name, files):
    with (root / name).open("w", encoding="utf-8") as stream:
        for path in sorted(files):
            stream.write(f"{checksum(path)}  {path.relative_to(root).as_posix()}\n")


def package(raw, out, inventory, expected_rows):
    require(not out.exists(), f"Output already exists: {out}")
    require(raw != out and raw not in out.parents, "Output must be outside raw evidence")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Stage on the same filesystem; publish only after all files are written.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".countdown-package-") as temporary:
        stage = Path(temporary) / "package"
        for name in ("evidence-27b", "support-27b", "videos-27b"):
            (stage / name).mkdir(parents=True)
        for task in sorted({r["task"] for r in inventory}):
            with tarfile.open(stage / "evidence-27b" / f"{task}.tar.gz", "w:gz") as evidence, \
                 tarfile.open(stage / "support-27b" / f"{task}.tar.gz", "w:gz") as support:
                for path in sorted((raw / task).rglob("*")):
                    require(not path.is_symlink(), f"Unexpected symlink: {path}")
                    if not path.is_file() or path.name == ".DS_Store":
                        continue
                    rel = path.relative_to(raw)
                    archive_name = (Path(raw.name) / rel).as_posix()
                    if rel.parts[2] == "qualification":
                        support.add(path, arcname=archive_name, recursive=False)
                    elif "model" in rel.parts and path.suffix == ".webm":
                        target = stage / "videos-27b" / rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(path, target)
                    else:
                        evidence.add(path, arcname=archive_name, recursive=False)
        with (stage / "episodes.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(inventory[0]))
            writer.writeheader()
            writer.writerows(inventory)
        source_by_cell = {(r["task"], r["batch"], r["cell"]): r["source"] for r in inventory}
        with (stage / "episodes.jsonl").open("w", encoding="utf-8") as stream:
            for row in expected_rows:
                key = tuple(row[k] for k in ("task", "batch", "cell"))
                stream.write(json.dumps(dict(row, source=source_by_cell[key],
                                             budget_visibility="countdown"),
                                        ensure_ascii=False) + "\n")
        videos = list((stage / "videos-27b").rglob("*.webm"))
        require(len(videos) == len(inventory), "Packaged video count mismatch")
        files = [p for p in stage.rglob("*") if p.is_file() and p not in videos]
        write_checksums(stage, "SHA256SUMS", files)
        write_checksums(stage, "VIDEO-SHA256SUMS", videos)
        require(not out.exists(), f"Output already exists: {out}")
        stage.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=PROJECT / "workflow-visible-27b")
    parser.add_argument("--out", type=Path, default=PROJECT / "countdown-package")
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()
    expected = list(jsonl(REPO / "dataset" / "episodes.jsonl"))
    inventory, errors = audit(args.raw.resolve(), expected)
    print(f"Validated {len(inventory)}/320 countdown episodes.")
    if errors:
        for error in errors:
            print(error)
        raise SystemExit("Cohort incomplete or mismatched; no package created.")
    if not args.audit_only:
        package(args.raw.resolve(), args.out.resolve(), inventory, expected)
        print(f"Packaged evidence: {args.out.resolve()}")


if __name__ == "__main__":
    main()
