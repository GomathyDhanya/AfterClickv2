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
    p.add_argument("--summary-only",action="store_true")
    a=p.parse_args()
    if not re.fullmatch("[0-9a-f]{40}",a.revision):
        p.error("Specify a full dataset commit SHA")
    from huggingface_hub import HfApi, snapshot_download
    from .behavioral import sha256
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
    allow=["interpretability/decisions.jsonl"] if a.summary_only else None
    snapshot_download(REPO,repo_type="dataset",revision=a.revision,local_dir=a.out,allow_patterns=allow)
    digest=sha256(a.out/"interpretability/decisions.jsonl",True)
    expected_digest="bdc628b1e27e5ba70d746e2c3a2ccc7dbff2986403b0dc224d7880d167402c66"
    if digest!=expected_digest:
        p.error("Decision export hash differs from the analyzed v6 dataset")
    print(json.dumps(dict(repo=REPO,revision=a.revision,primary_results=len(expected),decisions_sha256=digest),indent=2))

if __name__=="__main__":
    main()
