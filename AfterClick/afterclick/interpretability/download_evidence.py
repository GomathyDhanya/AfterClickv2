"""Restore the Hugging Face dataset layout without copying data or rerunning agents."""
import argparse
import json
import re
from pathlib import Path

from ..workflow_catalog import BY_ID

REPO="yaygomii/AfterClick-Qwen38-640"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--revision",required=True,help="Full immutable dataset commit SHA, after all uploads complete")
    p.add_argument("--out",required=True,type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--summary-only",action="store_true")
    mode.add_argument("--traces-only",action="store_true",help="All raw browser events and decision export; no loose screenshots")
    mode.add_argument("--replay-sample",type=int,help="Only traces for the four-record pilot plus this many admission-risk replay decisions (0 = pilot only)")
    a=p.parse_args()
    if not re.fullmatch("[0-9a-f]{40}",a.revision):
        p.error("Specify a full dataset commit SHA")
    from huggingface_hub import HfApi, snapshot_download
    from .behavioral import (sha256, load_manifest, CORRECTED_REVISION, ORIGINAL_REVISION, ORIGINAL_SHA256, CORRECTED_SHA256)
    if a.revision not in (CORRECTED_REVISION, ORIGINAL_REVISION):
        p.error("Revision not registered as a verified baseline")
    api=HfApi()
    files=set(api.list_repo_files(REPO,repo_type="dataset",revision=a.revision))
    expected={f"{t}/{s}-{m}/model/{v}/1/{t}-{f}-{d}/result.json"
              for t in BY_ID for s in ("natural","guided") for m in ("thinking","nonthinking")
              for v in ("hidden","countdown") for f in ("clean","friction") for d in ("tight","lenient")}
    required={str(Path(f).with_name(name)) for f in expected for name in ("result.json","config.json","timeline.json","browser_events.jsonl")}
    missing=required-files
    if missing:
        p.error(f"Dataset revision incomplete: {len(missing)} primary evidence files missing")
    if "interpretability/decisions.jsonl" not in files:
        p.error("Missing exported decisions.jsonl")
    if a.replay_sample is not None and a.replay_sample < 0:
        p.error("--replay-sample must be nonnegative")
    allow=["interpretability/decisions.jsonl"] if (a.summary_only or a.traces_only or a.replay_sample is not None) else None
    if a.revision == CORRECTED_REVISION:
        if "metadata/baseline-manifest.json" not in files:
            p.error("Missing corrected baseline manifest")
        if allow is not None:
            allow.append("metadata/baseline-manifest.json")
    if a.traces_only:
        allow += sorted(f for f in required if f.endswith("/browser_events.jsonl"))
    snapshot_download(REPO,repo_type="dataset",revision=a.revision,local_dir=a.out,allow_patterns=allow)
    digest=sha256(a.out/"interpretability/decisions.jsonl",True)
    expected_digest=CORRECTED_SHA256 if a.revision == CORRECTED_REVISION else ORIGINAL_SHA256
    if digest!=expected_digest:
        p.error("Decision export hash differs from the pinned dataset")
    if a.revision == CORRECTED_REVISION:
        load_manifest(a.out/"metadata/baseline-manifest.json",a.out/"interpretability/decisions.jsonl")
    if a.replay_sample is not None:
        from .behavioral import read_decisions
        from .replay import pilot_rows, select_rows
        rows=list(read_decisions(a.out/"interpretability/decisions.jsonl"))
        traces=sorted({r["trace"] for r in pilot_rows(rows,"admission_risk")
                       + select_rows(rows,"admission_risk",a.replay_sample)})
        if set(traces)-files:
            p.error("Replay sample references missing raw traces")
        snapshot_download(REPO,repo_type="dataset",revision=a.revision,local_dir=a.out,allow_patterns=traces)
    print(json.dumps(dict(repo=REPO,revision=a.revision,primary_results=len(expected),decisions_sha256=digest),indent=2))

if __name__=="__main__":
    main()

