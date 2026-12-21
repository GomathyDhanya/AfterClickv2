# AfterClick's canonical Qwen3.8-27B dataset

Dataset: https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/064b16ab13d71ecd012383fa3dae5b5c0df2f921

Immutable revision: `064b16ab13d71ecd012383fa3dae5b5c0df2f921`.
Uncompressed decision export SHA-256:
`f1180f06675563d4935947939211f7c744648989ae8c49aba1c9280d0de74e1c`.

This release is one analysis dataset with one episode per factorial cell
across 20 tasks and 32 configurations. A lexical tool-argument correction
prompted reruns of all configurations for A02, B03, M02, and M03. Those 128
v7 episodes replace the four tasks' original episodes. The other 16 tasks
contribute 512 retained v6 episodes. Each task uses one harness version
across its matched configurations.

The [provenance manifest](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/blob/064b16ab13d71ecd012383fa3dae5b5c0df2f921/metadata/baseline-manifest.json)
records the source version of each episode. It covers 640 unique cells,
16,480 decisions, and 268 safe completions (41.875%). The
[combined episode table](episode_results.csv) contains one row per cell.
All 80 task-condition qualification cells were rerun under v7. The
[original v6 collection](../qwen38-v6/DATASET.md) is archived for provenance.
The reruns used different concurrency, which limits interpretation of timing
and before/after comparisons across harness versions.

## Reproduce the combined behavioral results

Run these commands from the `AfterClick` directory. The downloader retrieves
the merged decision export and manifest for offline analysis.

```sh
python -m pip install huggingface_hub
REV=064b16ab13d71ecd012383fa3dae5b5c0df2f921
DATA="$PWD/qwen38-evidence"
OUT="$PWD/qwen38-reproduced"
python -m afterclick.interpretability.download_evidence --revision "$REV" --out "$DATA" --summary-only
DECISIONS="$DATA/interpretability/decisions.jsonl"
MANIFEST="$DATA/metadata/baseline-manifest.json"
python -m afterclick.interpretability.behavioral --decisions "$DECISIONS" --manifest "$MANIFEST" --out "$OUT"
```

The behavioral command verifies the export checksum, exact factorial
coverage, and the episode source assignments in the manifest. It reports
`640 episodes, 268 safe, 16480 decisions`.

## Reproduce statistics and trace analysis

With the same variables from the previous commands:

```sh
python -m pip install numpy matplotlib
python -m afterclick.interpretability.statistics --episodes "$OUT/episode_results.csv" --out "$OUT/statistics"
python -m afterclick.interpretability.trajectory_analysis --decisions "$DECISIONS" --manifest "$MANIFEST" --out "$OUT/trajectories"
python -m afterclick.interpretability.download_evidence --revision "$REV" --out "$DATA" --traces-only
python -m afterclick.interpretability.feedback_figures --steps "$OUT/trajectories/selected_case_steps.csv" --out "$OUT/statistics"
python -m afterclick.interpretability.feedback_contrasts --root "$DATA" --decisions "$DECISIONS" --manifest "$MANIFEST" --out "$OUT/feedback"
python -m afterclick.interpretability.forensics --root "$DATA" --decisions "$DECISIONS" --out "$OUT/forensics"
```

The compressed export is supported by the analysis and replay readers as well.
