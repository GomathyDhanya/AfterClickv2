# AfterClick: mechanistic follow-up v1 (core)

Completed offline NF4 study of Qwen3.8-27B on the corrected 640-episode browser-agent baseline. The prior baseline and earlier mechanistic run remain unchanged.

## Provenance and reproducibility

- Behavioral data: [yaygomii/AfterClick-Qwen38-640, pinned revision](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/064b16ab13d71ecd012383fa3dae5b5c0df2f921).
- Public model: Qwen/Qwen3.8-27B, revision `37561816e66b5b9153b1b64c10968c18c1e6f4a0`, 4-bit NF4 with BF16 compute.
- NVIDIA L4, PyTorch 2.11.0+cu130, transformers 5.20.2, bitsandbytes 0.50.2, accelerate 1.15.0; core signature `04ff453440e5e384`.
- [Standalone Colab notebook](../../../notebooks/AfterClick_Mechanistic_Followup_L4.ipynb). Dependency pins and Pandas column indexing corrected to reproduce the completed run. Select `MODE = "core"`; mount Drive for atomic per-arm checkpoints. Do not bypass the configuration-signature guard.
- [Archive manifest](artifact_manifest.json) specifies the exact expected evidence ZIP and SHA-256. Intended dataset path: `mechanistic/followup-v1/`. Availability should be checked against the dataset listing; the GitHub commit alone does not publish the evidence archive.
- Recompute the summary from the complete Drive export (Python 3.9+; standard library only): `python analyze_followup.py /path/to/export.zip --out summary.json`.

The core run completed 1,988/1,988 experimental arms, zero recorded runtime failures, 312/312 patch identity checks, 502/506 parseable unrestricted generations (three reached the token limit), peak allocation 19.92 GiB; recorded arm compute 9.03 h. Pilot evidence is distinct. All generated actions are **offline next-action predictions**, not executed browser actions or complete counterfactual episodes.

## Main results

| RQ | Result | Evidence |
|---|---|---|
| Feedback | False-success cues weaken forced verification preference by 1.898 logits on average (31 decisions); donor vs random effect +0.465 at layer 47, +1.954 at layer 63. | [Feedback](feedback_paired.csv), [patching](patch_paired.csv), [heatmap](patch_heatmap.svg) |
| Progress | Procedure-only instructions increase review margin by 2.539 logits versus natural (16 paired decisions, all increases). Native-style local generation commits 16/16 with natural, 16/16 facts only, 6/16 procedure (9 verify, 1 recovery), 15/16 full (1 unknown). | [Guidance](guidance_paired_scores.csv), [actions](rq2_guidance_actions.svg) |
| State probes | Nested held-out-task AUROC for missing requirements: neural 0.880, nonneural 0.961, combined 0.889; pending: 0.995, 0.884, 0.995 respectively. | [Missing](missing_groups_nested_subgroups.csv), [pending](pending_nested_subgroups.csv), [curves](rq2_probe_pending.svg) |
| Deadlines | Displayed 90% budget reduces forced verification margin in 15/16 states relative to hidden (mean −1.203); 10% versus 90% difference +0.012. | [Paired scores](deadline_paired_scores.csv), [sweep](rq3_deadline_sweep.svg) |
| Recovery opportunities | Historical recipient evidence restores correct next recipient entry in 35/35 wrong-recipient anchors (4 tasks); native, local no-addition and distractor all 0/35; reminder causes 7/35 retrieval actions, no direct correct entry. | [Memory contrasts](memory_paired_actions.csv), [chart](rq4_memory_recovery.svg) |
| Knowledge/action | 17 selected incomplete decision states: 9 explicitly misidentified as complete, 6 order-inconsistent, 2 correctly identified; all 17 native generations attempt commitment. | [Summary](summary.json), [chart](rq4_knowledge_action_gap.svg) |

## Interpretation limits

- Exact recorded token-layout reconstruction and structural verification are not evidence of hosted Tinker weights or output equivalence. Counterfactual edits share the local template; original native input is a distinct reference.
- Controlled A/B logit differences are not unrestricted tool-action probabilities. Layer-47 donor patch changed no action category in 24 tested generation cases. One exact tool/argument change is not evidence of recovery. Final-layer patching directly affects logits; no circuit or closed-loop steering claim.
- Guidance ablation changes a newly specified procedural checklist, not a pure factorial decomposition of the original instructions. More verification is not necessarily safer or faster.
- Pending-state labels are concentrated in verification-stage observations; stage and visible status cues can explain decodability. The non-neural baseline outperforms neural probes for missing group coverage. The sample is 120 decision points across 20 tasks.
- Deadline edits manipulate perceived displayed budgets, not actual resource deadlines. The fixed-state sample covers 8 tasks. Patch effects near zero.
- Memory originals and controls reproduce wrong-send actions; historical evidence prompts appropriate field entry, but no subsequent send or end-to-end recovery was executed. The 35 selected anchors cover B03, M01, M02 and M03; they are not a random sample of all agent failures. The knowledge-action diagnostic is prompted and separate from native generation.
- Task-cluster bootstrap summaries with very few task clusters (as few as one) are descriptive, not reliable population-level confidence intervals. All mechanistic analyses are exploratory.

The repository contains lightweight figures, paired tables, configurations, sample manifests and aggregate summaries; neural arrays, individual raw generated responses, and arm checkpoints belong in the separate evidence archive.
