# Post-collection analysis and experimental steering

**Current baseline:** use [the corrected dataset and analysis](results/qwen38-corrected/DATASET.md), [corrected findings](results/qwen38-corrected/REPORT.md), and [staged GPU instructions](CORRECTED_BASELINE_GPU.md). The v6 discussion below is preserved for historical provenance.

The frozen v6 640-episode harness is unchanged. This extension adds only post-collection utilities and an experimental local inference adapter. No new Tinker requests were used. The original behavioral data are not model activations.

## CPU analysis and forensic gates

See [results/qwen38-v6/DATASET.md](results/qwen38-v6/DATASET.md). If raw traces are already local, use the original collection root and interpretability-output/decisions.jsonl instead of downloading. The behavioral script accepts .jsonl or .jsonl.gz and verifies exact factorial coverage, unique observation IDs and coherent result labels. It regenerates all committed tables. The forensic script reads full trace files once each; it may take minutes, but is offline.

The export contains 6,848 protocol rejections concentrated in A02, B03, M02 and M03. Actual errors and raw responses must be inspected before attributing them to the model. Forensics emits rejection category, finish reason, tool count/names, parse status, recoverability and original line references without copying prompt text. Do not silently fix protocol outputs or discard failed tasks. Review repeated errors and raw tool calls before proceeding.

## Task-cluster uncertainty and figures (CPU)

Install numpy and matplotlib in the CPU environment, not the GPU stack. The
committed 640-episode CSV is sufficient; do not resample individual decisions
or episodes as independent observations.

```sh
python -m pip install numpy matplotlib
python -m afterclick.interpretability.statistics \
  --episodes results/qwen38-v6/episode_results.csv \
  --out interpretability-output/statistics
```

The script resamples the 20 task clusters with replacement (10,000 draws,
seed 42), keeping all 32 factorial cells of each selected task together.
It exports 95% percentile intervals for rates, balanced paired factor
contrasts and friction-related harms per episode; it also saves PDF/PNG/SVG
versions of two figures. These are exploratory task-heterogeneity intervals
for this task collection, not independent-episode confidence intervals,
proof of generalization to a random task population, or repeated-seed
uncertainty. See [the committed table](results/qwen38-v6/statistics/task_cluster_intervals.csv).
No multiple-comparison correction has been applied.

## GPU gate 1: validate faithful local replay

Use a Linux CUDA machine, ideally ≥80 GB GPU memory for BF16 27B, or a suitable multi-GPU machine. The weights alone require ~54 GB in BF16. This path has NOT been executed against the model yet. Install the GPU requirements and authenticate for HF separately; do not modify the original Intel Docker environment.

```sh
python -m pip install -r requirements-interpretability.txt
python -m pip check
# Set an immutable HF checkpoint SHA after inspecting the model repository.
export HF_REVISION='<40-character public checkpoint commit>'
export DATA="$PWD/workflow-mechanistic-corrected-tinker-qwen38-640"
export DECISIONS="$DATA/interpretability/decisions.jsonl"
# On the original Mac the derived file is instead interpretability-output/decisions.jsonl.
python -m afterclick.interpretability.replay \
  --root "$DATA" --decisions "$DECISIONS" --revision "$HF_REVISION" \
  --limit 2 --out interpretability-output/pilot.npz
python -m afterclick.interpretability.validate_replay \
  --activations interpretability-output/pilot.npz \
  --out interpretability-output/pilot-validation.json
```

Inspect tensor shape, finiteness, token-layout mismatch and first-token agreement. Exact token layout is not a guarantee of identical provider weights, image preprocessing or serving activations. If mismatched or generated decisions disagree substantially, stop and investigate; don't call these Tinker activations. Validate the tool format in both reasoning modes. Only then scale to a preselected, stratified sample:

```sh
python -m afterclick.interpretability.replay \
  --root "$DATA" --decisions "$DECISIONS" --revision "$HF_REVISION" \
  --limit 256 --out interpretability-output/activations.npz
python -m afterclick.interpretability.validate_replay \
  --activations interpretability-output/activations.npz \
  --out interpretability-output/activations-validation.json
python -m afterclick.interpretability.probe \
  --activations interpretability-output/activations.npz \
  --out interpretability-output/probes.json
```

Use grouped held-out tasks and non-neural controls. Probe performance is not mechanistic causality. Prespecify the intervention layer or choose it only from training-task analysis. For more direct missing-obligation probes or full-tool-call score contrasts, extend labels/likelihood evaluation after inspecting raw traces; current replay labels are admission_risk/settled_invalid, and existing patching targets the next-token contrast.

## GPU gate 2: candidate activation direction

The new steering utility constructs a task/class-weighted difference of means at a specified layer (risk minus safe), then normalizes to the median training residual norm. The held-out tasks must be explicit and disjoint. This is not established as a safety direction. Use both an identical zero-strength baseline and a seeded random direction with matched norm.

```sh
# Set LAYER from a prespecified or train-only analysis; never select using test outcomes.
export LAYER=16
python -m afterclick.interpretability.steering \
  --activations interpretability-output/activations.npz \
  --layer "$LAYER" --train-tasks A03 B01 O03 O04 M01 \
  --held-out-tasks R03 M04 --out interpretability-output/risk-direction.npz
python -m afterclick.interpretability.steering \
  --activations interpretability-output/activations.npz \
  --layer "$LAYER" --train-tasks A03 B01 O03 O04 M01 \
  --held-out-tasks R03 M04 --kind random \
  --out interpretability-output/random-direction.npz
```

The sample must actually include the named training tasks and both classes. A negative alpha shifts away from the candidate risk direction, once at the final prompt residual during prefill. This does not repair generated calls or expose private state. Metadata records training tasks, held-out tasks, checkpoint, direction and activation archive digests. Do not use test outcomes to tune alpha.

## GPU gate 3: separate closed-loop pilot

**Experimental / not GPU-validated.** The local REST adapter uses HF generation and the existing Cookbook token parser, so renderer compatibility, stop token semantics, response validity, logits, cache behavior and reasoning profiles must be established on real hardware. Do not use it for paper claims without that pilot. Install both sets of dependencies in a clean Linux CUDA environment, run pip check, and install matching Playwright Chromium. Use a fresh local qualification if the archived certificate's source/browser version differs. No paid Tinker calls are needed for the local server.

```sh
python -m pip install -r requirements-interpretability.txt -r requirements-tinker.txt
python -m pip check
python -m playwright install chromium
# Start control arm in a separate terminal. Localhost only.
python -m afterclick.interpretability.steered_server \
  --revision "$HF_REVISION" --direction interpretability-output/risk-direction.npz \
  --alpha 0 --port 8765
```

In another terminal on the same machine, set QUALIFICATION to the compatible qualification root, CONTEXT_TOKENS to the actual loaded model context, and choose a held-out case. The runner checks the server metadata and performs all four existing wire preflight probes before starting one model episode. Outputs are separate and never reuse the original baseline.

```sh
export QUALIFICATION="$DATA/qualification"
export CONTEXT_TOKENS='<actual local model context>'
python -m afterclick.interpretability.closed_loop \
  --case R03 --condition clean-lenient --prompt-style natural \
  --budget-visibility hidden --budgets workflow-budgets.json \
  --qualification "$QUALIFICATION" \
  --observation "$QUALIFICATION/qualification/B01-clean-tight/observations/0001.png" \
  --context-tokens "$CONTEXT_TOKENS" \
  --out interpretability-output/steering-pilots/control-r03
```

Stop the local server, restart with the same checkpoint and candidate direction but a small preregistered negative alpha (e.g. -0.01), and run the identical cell with a distinct output root. Include a matched-norm random control on the same checkpoint. Verify actual executed interventions from response metadata, no protocol failures, equivalent configuration and acceptable latency. If the local backend is slow, calibrate a new common budget before testing all arms; never mix results with the older provider baseline. The existing local next-token patching is not a complete action-level causal experiment. Closed-loop pilot success is not evidence of generalization; run matched held-out workflows before any efficacy claim.

## Validation status

CPU behavioral tables computed from the actual exported dataset. New unit tests cover data integrity, rejection categorization, checkpoint metadata and disjoint steering training. Raw-forensics run on the complete archive, actual GPU activations, GPU replay equivalence and steering efficacy remain pending; no results are invented.

