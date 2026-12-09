# Qwen3.8 v6 evidence and reproducibility

- Collection code: [199680d227262eec1651a38953fe7494e7591a54](https://github.com/GomathyDhanya/AfterClickv2/commit/199680d227262eec1651a38953fe7494e7591a54)
- Harness: rebaseline-6-mechanistic-corrected; 20 tasks × 2 environments × 2 deadline pressures × 2 visibility modes × 2 prompt styles × 2 reasoning modes.
- Provider model string: Qwen/Qwen3.8-27B:peft:262144. Provider checkpoint revision and serving precision were not verified; do not identify this with local HF weights.
- Evidence repository: [yaygomii/AfterClick-Qwen38-640](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640). Private initially. Final complete upload revision **not yet verified**; the earlier user-reported commit was for the initial upload and is not a certificate of completeness.
- SHA-256 of the **uncompressed** decision export supplied for analysis: bdc628b1e27e5ba70d746e2c3a2ccc7dbff2986403b0dc224d7880d167402c66.
- Actual audited export: 640 distinct cells, 183 safe completions, 25,073 decisions, 24,984 completed responses marked native-complete, 685 admission-labeled decisions. Raw image bytes and logprobs have not yet been independently fully verified for v6.

## Evidence layout

Raw per-task directories A01…M04, etc. are at the dataset repository root. Each contains configuration directories and nested model/visibility/1/cell trajectories, configs, results, screenshots, videos, and browser_events.jsonl. The exported decisions are in interpretability/decisions.jsonl. Qualification, infrastructure retries, and frozen budgets are uploaded separately. Preserve the hierarchy, including trace line references. Do not publish credits or API tokens.

Once every upload finishes, authenticate in a separate environment using a read-capable HF token and obtain the final immutable SHA:

```sh
hf auth login
python - <<'PY'
from huggingface_hub import HfApi
print(HfApi().repo_info("yaygomii/AfterClick-Qwen38-640", repo_type="dataset").sha)
PY
```

From AfterClick/ on the analysis machine:

```sh
export DATASET_REVISION='<final 40-character dataset commit SHA>'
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

Add the final dataset SHA to this record only after verification. Compare regenerated CSV/JSON outputs with the committed tables. The 640 rows in episode_results.csv are derived from decision records (not an independent audit of result.json). The task catalog disambiguates missing vs duplicate selections at admission using the job snapshot, and preceding recorded cart/job states. Zero evidence of a group in those snapshots does not prove what the model internally believed. Factor contrasts are descriptive paired binary differences; repeated cells within a task are not independent.

See [POSTCOLLECTION.md](../../POSTCOLLECTION.md) for the GPU pilot and intervention gates.
