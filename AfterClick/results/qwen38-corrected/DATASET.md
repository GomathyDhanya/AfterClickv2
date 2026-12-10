# Qwen3.8-27B selectively corrected 640

Dataset: https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/064b16ab13d71ecd012383fa3dae5b5c0df2f921

Immutable revision: `064b16ab13d71ecd012383fa3dae5b5c0df2f921`.
Uncompressed decision export SHA-256:
`f1180f06675563d4935947939211f7c744648989ae8c49aba1c9280d0de74e1c`.

The manifest validates 640 unique complete factorial cells, 512 retained v6
episodes and 128 rerun v7 episodes (A02, B03, M02, M03), 16,480 decisions and
268 safe completions. All 80 task-condition qualification cells were rerun
under v7. The original v6 results remain separately archived. The reruns used
different concurrency; treat timing and before/after effects as descriptive,
not randomized causal estimates of the parser fix. No files from the original
baseline are overwritten in GitHub.

## Reproduce

From the AfterClick directory, install numpy, matplotlib and huggingface_hub:

```sh
python -m pip install numpy matplotlib huggingface_hub
REV=064b16ab13d71ecd012383fa3dae5b5c0df2f921
DATA="$PWD/evidence"
OUT="$PWD/results/qwen38-corrected"
python -m afterclick.interpretability.download_evidence --revision "$REV" --out "$DATA" --traces-only
DECISIONS="$DATA/interpretability/decisions.jsonl"
MANIFEST="$DATA/metadata/baseline-manifest.json"
python -m afterclick.interpretability.behavioral --decisions "$DECISIONS" --manifest "$MANIFEST" --out "$OUT"
python -m afterclick.interpretability.statistics --episodes "$OUT/episode_results.csv" --out "$OUT/statistics"
python -m afterclick.interpretability.trajectory_analysis --decisions "$DECISIONS" --manifest "$MANIFEST" --out "$OUT/trajectories"
python -m afterclick.interpretability.feedback_figures --steps "$OUT/trajectories/selected_case_steps.csv" --out "$OUT/statistics"
python -m afterclick.interpretability.feedback_contrasts --root "$DATA" --decisions "$DECISIONS" --manifest "$MANIFEST" --out "$OUT/feedback"
python -m afterclick.interpretability.forensics --root "$DATA" --decisions "$DECISIONS" --out "$OUT/forensics"
```

Use `--summary-only` instead of `--traces-only` for the first three analyses.
The compressed export is supported by the analysis and replay readers as well.
