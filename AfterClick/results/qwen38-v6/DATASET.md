# Qwen3.8 v6 evidence and reproducibility

- Collection code: [199680d227262eec1651a38953fe7494e7591a54](https://github.com/GomathyDhanya/AfterClickv2/commit/199680d227262eec1651a38953fe7494e7591a54)
- Harness: rebaseline-6-mechanistic-corrected; 20 tasks × 2 environments × 2 deadline pressures × 2 visibility modes × 2 prompt styles × 2 reasoning modes.
- Provider model string: Qwen/Qwen3.8-27B:peft:262144. Provider checkpoint revision and serving precision were not verified; do not identify this with local HF weights.
- Evidence repository: [yaygomii/AfterClick-Qwen38-640](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640). Pinned raw-run upload revision: [271c640ae92804bf7e9b17ae8fc31f251d5b565f](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/271c640ae92804bf7e9b17ae8fc31f251d5b565f). The upload CLI reported 81,143 files and 91 commits. On 2026-12-09, the signed-in Hub UI confirmed this revision, 7.66 GB, all 20 task directories, the interpretability directory, and sampled B01 observations. This is a verified remote revision and spot-check, not a complete byte-level audit.
- Final supplemental-evidence revision: [b91fffcec73fab734987e9e10bcd5145a5aa13bb](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/b91fffcec73fab734987e9e10bcd5145a5aa13bb). Hub UI checked on 2026-12-09: 7.95 GB, 112 commits, all 20 raw task directories, all 80 expected qualification directories (no missing or unexpected cells), qualification manifest, seven infrastructure retry directories, both decision export formats, and workflow budget metadata. Directory-level verification only; complete file-level integrity validation remains pending.
- SHA-256 of the **uncompressed** decision export supplied for analysis: bdc628b1e27e5ba70d746e2c3a2ccc7dbff2986403b0dc224d7880d167402c66.
- Actual audited export: 640 distinct cells, 183 safe completions, 25,073 decisions, 24,984 completed responses marked native-complete, 685 admission-labeled decisions. Raw image bytes and logprobs have not yet been independently fully verified for v6.

## Evidence layout

Raw per-task directories A01…M04, etc. are at the dataset repository root. Each contains configuration directories and nested model/visibility/1/cell trajectories, configs, results, screenshots, videos, and browser_events.jsonl. The exported decisions are in interpretability/decisions.jsonl. At the supplemental revision, qualification is under qualification/qualification/ (80 cells) with qualification/manifest.json, infrastructure retry evidence is under infrastructure-retries/ (seven directories), and frozen budgets are at metadata/workflow-budgets.json. The compressed decision export is at interpretability/decisions.jsonl.gz. Preserve the hierarchy, including trace line references. Do not publish credits or API tokens.

Authenticate in a separate environment using a read-capable HF token. The following command can check the current head, but use the pinned revision below for reproduction:

```sh
hf auth login
python - <<'PY'
from huggingface_hub import HfApi
print(HfApi().repo_info("yaygomii/AfterClick-Qwen38-640", repo_type="dataset").sha)
PY
```

From AfterClick/ on the analysis machine:

```sh
export DATASET_REVISION='b91fffcec73fab734987e9e10bcd5145a5aa13bb'
export DATA="$PWD/workflow-mechanistic-corrected-tinker-qwen38-640"
python -m afterclick.interpretability.download_evidence \
  --revision "$DATASET_REVISION" --out "$DATA"
python -m afterclick.interpretability.behavioral \
  --decisions "$DATA/interpretability/decisions.jsonl" \
  --out interpretability-output/behavioral
python -m afterclick.interpretability.forensics \
  --root "$DATA" --decisions "$DATA/interpretability/decisions.jsonl" \
  --out interpretability-output/forensics
```

The downloader checks all 640 expected result/config/timeline/trace paths and the exact decision-export digest before trusting the data. It does not prove all individual screenshots or the entire provider checkpoint are authentic. The forensics pass checks observation references, native chunk lengths, sampled-logprob alignment, image hashes and protocol rejection categories. Use the provided export rather than running collect against the full HF root: that root also includes preserved infrastructure retries.

Do not replace the pinned revision with a later head without checking provenance. Compare regenerated CSV/JSON outputs with the committed tables. The 640 rows in episode_results.csv are derived from decision records (not an independent audit of result.json). The task catalog disambiguates missing vs duplicate selections at admission using the job snapshot, and preceding recorded cart/job states. Zero evidence of a group in those snapshots does not prove what the model internally believed. Factor contrasts are descriptive paired binary differences; repeated cells within a task are not independent.

See [POSTCOLLECTION.md](../../POSTCOLLECTION.md) for the GPU pilot and intervention gates.
