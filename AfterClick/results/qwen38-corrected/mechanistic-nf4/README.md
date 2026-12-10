# AfterClick: mechanistic interpretability, NF4 replay

Completed exploratory run on NVIDIA L4 with Qwen/Qwen3.8-27B, exact recorded native prompt layout and NF4 local weights. The corrected 640-episode dataset is pinned at [064b16ab](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/064b16ab13d71ecd012383fa3dae5b5c0df2f921). Model revision: `37561816e66b5b9153b1b64c10968c18c1e6f4a0`. This is a supplementary study, not a replacement for the behavioral dataset.

## Reproduction

Use [the Colab notebook](../../../notebooks/AfterClick_Mechanistic_Interpretability_L4_v2.ipynb) and [native replay hotfix](../../../notebooks/AfterClick_native_replay_hotfix.py). The completed run includes pilot, admission activations, probe, feedback/deadline diagnostics, patching, steering, and trajectory PCA. The recorded run configuration's stage remains "pilot" from the initial setup; the output inventory and empty failure logs establish completion of subsequent stages.

The compact CSV, JSON and SVG files in this directory are direct copies of the completed archive. `artifact_manifest.json` records SHA-256 digests of the archive and every member. The original archive also includes full activation tensors, steering directions, pilot tensors and PNG figures. Those belong on the existing [Hugging Face dataset](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640), under `mechanistic/nf4-064b16ab-37561816/results.zip`; this describes the intended upload location, not a confirmation of Hub availability. Upload from the authenticated environment:

```bash
hf upload yaygomii/AfterClick-Qwen38-640 "064b16ab-37561816-nf4-results (1).zip" mechanistic/nf4-064b16ab-37561816/results.zip --repo-type dataset
```

## Findings and limits

- **Replay:** 256 admission decisions (140 valid, 116 risky) spanning 20 task IDs. All had exact recorded native token layout, verified tokenizer/vision evidence, and no extraction failures. The recorded first sampled token was locally greedy in 233/256 cases (91.0%). Exact input matching does not prove equality to the provider's numerical weights or logits; NF4 is a quantized approximation.
- **Risk representation:** exploratory task-grouped five-fold probe peaks at layer 18 (AUROC 0.799, balanced accuracy 0.759), versus non-neural AUROC 0.706 and shuffled AUROC 0.495. Layer selection on these folds is exploratory, not a validated generalization gain. A separate coarse nested task-grouped check found little incremental benefit over non-neural controls (neural 0.707; non-neural 0.706; combined 0.709). Do not claim a universal risk detector.
- **Misleading feedback:** 75 matched text-only cases, both answer orders. False-success feedback lowered verify-versus-commit log odds by 1.898 on average across 31 cases (all 31 order-averaged shifts negative). Lost acknowledgments (+0.209, n=28) and wrong receipts (+0.551, n=16) did not follow that pattern. All tested prompts still favored verification in absolute preference; these are changes in forced-choice margin, not behavioral action flips.
- **Deadline:** eight matched text-only cases, 10% versus 80% remaining time, average margin shift +0.141 (7/8 positive). Small selected sample; not evidence about all deadlines.
- **Patching:** four lost-ack cases at five layers, identity controls passed. Mean patch effect on the forced-choice margin was 0 at layers 0/16/32, -0.313 at 47, and -1.125 at 63 (random control -0.188 at 63). Late-layer sensitivity is not an isolated circuit or a demonstrated safety improvement.
- **Steering:** direction trained on B01, evaluated on four A03 cases in both option orders. Layer-32 strength sweep did not establish improvement over matched random control. No validated closed-loop safety intervention.
- **Trajectory representations:** included PCA and a matched clean/friction example; page state and context differ, so this is descriptive rather than an isolated causal effect.

## Figures

- [Layerwise risk probes](layerwise_risk_probe.svg)
- [Feedback preferences](feedback_preference_shift.svg)
- [Observed feedback choices](observed_feedback_choices.svg)
- [Deadline diagnostic](deadline_preference_shift.svg)
- [Activation patching](activation_patching_heatmap.svg)
- [Steering sweep](steering_strength_curve.svg)
- [Admission PCA](admission_pca.svg)
- [Trajectory PCA](trajectory_pca.svg)

The primary defensible workshop claim is a behavioral trajectory analysis with exploratory neural evidence that false-success feedback systematically reduces verification preference. The forced-choice diagnostic is text-only, and provider equivalence, closed-loop intervention efficacy, and robust cross-model generalization remain unestablished.
