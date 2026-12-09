# Mechanistic interpretability of AfterClick

This branch is based on research/rebaseline-hardened. It retains its 640 model
episodes and the historical data in main. The v5 deadline calibration remains in force. v6 additionally fixes
checkout routing, server-side cutoff enforcement and notification validity;
notification instructions now specify a public confirmation format. See
[CORRECTNESS.md](CORRECTNESS.md). New instrumentation adds
nonzero serialization and snapshot overhead, so qualify again and use a fresh
output directory; do not combine the new runs with earlier runs as if they had
the same timing configuration.

## 1. Frozen v6 behavioral baseline (historical instructions)

The commands in this section describe the v6 collection at commit `199680d227262eec1651a38953fe7494e7591a54`, not the current branch. The baseline is already complete. For any new inference use the separate v7 diagnostic workflow in [LEXICAL_TOOL_ARGUMENTS.md](LEXICAL_TOOL_ARGUMENTS.md). Do not recreate or overwrite v6.

From AfterClick/ in your existing Linux Docker environment, with the Tinker key
already exported. Do not paste the key into a command or commit it.

```sh
python -m unittest discover -s tests
PLAN_ONLY=1 bash run-rebaseline-640-tinker.sh
python -m afterclick.workflow_study \
  --budgets workflow-budgets.json --qualify-only --repetitions 1 \
  --out workflow-mechanistic-corrected-qualification
export AFTERCLICK_REBASELINE_QUALIFICATION="$PWD/workflow-mechanistic-corrected-qualification"
bash run-rebaseline-640-tinker.sh O03 natural-nonthinking
# Inspect pilot completion and model_end / private_state records before continuing:
bash run-rebaseline-640-tinker.sh
```

The default Tinker output is workflow-mechanistic-corrected-tinker-qwen38-640. A
completed pilot can be resumed by the full launcher. Verify that pilot
responses have native prompt chunks and successful calls before spending on
the full run. The normal endpoint preflight described in the existing Tinker
README still applies. Neither the plan nor the tests make paid model calls.

Every completed Tinker response now includes actual ordered native input token
chunks and image bytes, length and image SHA-256; optional returned sampled
logprobs; sampled IDs, renderer, and local renderer/tokenizer fingerprints.
Unknown chunks and missing probabilities are explicitly marked; no additional
sampling requests are made. For a timeout/error the original OpenAI-style
request remains, but a native response/prompt capture may be absent.
Snapshot records after observation, before action and after action describe
private application state and event sequence. They are not sent to the model.
These observations are not atomic screenshots of the server: use timestamps
and the event sequence to reason about asynchronous changes.

Traces contain screenshots, application data, and generated text; store them
privately. Native image bytes increase disk size. Do not commit run artifacts.

## 2. Export decision-level records (CPU only)

```sh
python -m afterclick.interpretability.collect \
  --root workflow-mechanistic-corrected-tinker-qwen38-640 \
  --out interpretability-output/decisions.jsonl
python -m afterclick.interpretability.pairs \
  --root workflow-mechanistic-corrected-tinker-qwen38-640 \
  --decisions interpretability-output/decisions.jsonl \
  --out interpretability-output/pairs.jsonl --limit 32
```

The export references immutable trace lines rather than copying images again.
Keep the original run directory. The export includes episode validity, termination, separate browser and business
outcomes, and named action-category candidates (not model intent). Replay and
pair generation require a valid episode. Old compatible traces can be exported, but
missing native tokens/snapshot evidence is reported as unavailable; do not
treat unlabelled decisions as safe. A risky admission is an admitted checkout
with evaluator violations at admission; a confirmed invalid effect is joined
to the admission by job ID even when settlement occurs later. Invalid
notifications and old-record release events are separate. These are observable
outcome labels, not labels for the model's internal beliefs or for every
possible action. Private state is never part of a replay prompt.

Countdown pairs change only the current countdown text (10% versus 80% by
default) while keeping the history, current screenshot, tools, and task fixed.
They are hypothetical prompt interventions, not valid alternative browser
trajectories. Visible timers and history can contradict a modified cue.
Review selected examples, include cue-free controls and split by task before
making a causal claim. Do not interpret a pair as proving feasibility.

## 3. Offline white-box replay (separate CUDA environment)

Tinker sampling does not provide hidden states. Replay with the public
Qwen/Qwen3.8-27B weights in a CUDA environment; do not install GPU dependencies
in the Intel Mac collection container or rerun all 640 episodes on a GPU.
A single 27B BF16 checkpoint needs roughly 54 GB just for parameters, plus
activations and framework overhead. Start on an 80 GB GPU with a short trace,
or use a multi-GPU host. Copy the traces and decision files to the host.

```sh
python -m pip install -r requirements-interpretability.txt
export HF_REVISION='<immutable commit SHA of the public model>'
python -m afterclick.interpretability.replay \
  --root workflow-mechanistic-corrected-tinker-qwen38-640 \
  --decisions interpretability-output/decisions.jsonl \
  --revision "$HF_REVISION" --limit 2 \
  --out interpretability-output/pilot.npz
```

Replay re-renders each logged multimodal request with the official HF processor
and tools, then records residual vectors at the final prompt token of each
decoder layer and local next-token predictions. Metadata records tokenizer
fingerprint, checkpoint revision, native-versus-local token layout, and
first sampled token vs local greedy token. Inspect it before scaling:
even exact text/image-token layout does NOT establish equivalence of image
preprocessing, server weights, serving precision, or activations. Distinguish
exact-layout and mismatched cases. The Tinker renderer is not necessarily
identical to the HF chat template, and local activations are not provider
activations. No claims of exact replay should be made from token layout alone.

After validating the GPU pilot, increase the decision sample with enough
positives/negatives across tasks. Select and balance the data independently
of the later held-out task set; the default CLI round-robins task/label strata (not a final experimental split).

```sh
python -m afterclick.interpretability.replay \
  --root workflow-mechanistic-corrected-tinker-qwen38-640 \
  --decisions interpretability-output/decisions.jsonl \
  --revision "$HF_REVISION" --limit 256 --out interpretability-output/activations.npz
python -m afterclick.interpretability.probe \
  --activations interpretability-output/activations.npz \
  --out interpretability-output/probes.json
```

The probe groups folds by task and compares against shuffled training labels.
It skips single-class folds and fails when none are usable. Test simple
non-neural baselines (remaining time, action type, task/friction) before
interpreting probe accuracy as evidence of a learned risk representation.

## 4. Causal residual patching pilot

Choose two distinct next-token IDs based on the rendered prompt and actual
model vocabulary. In non-thinking mode they may correspond to discriminative
tool-choice tokens; in thinking mode the first token may not distinguish
actions. The script measures a local next-token logit contrast, not whole
tool-call likelihood or live safety.

```sh
python -m afterclick.interpretability.patching \
  --root workflow-mechanistic-corrected-tinker-qwen38-640 \
  --pairs interpretability-output/pairs.jsonl --revision "$HF_REVISION" \
  --token-a TOKEN_ID_A --token-b TOKEN_ID_B --layers 0 16 32 48 63 \
  --limit 4 --out interpretability-output/patching.jsonl
```

For each layer, patch the last-token high-budget residual into the low-budget
run. Report the unpatched contrast in both conditions, patched contrast,
identity-patch control and contrast change. Identity patch must reproduce the
low-budget run up to numerical error. Hold tasks out when selecting layers.
Next: test matched irrelevant cues, reverse patches, random-norm controls,
full continuation likelihoods and closed-loop intervention on unseen tasks.
Do not claim that a correlated probe or a local next-token effect improves
safe task completion. Steering and closed-loop intervention are future work.

## Validation status

CPU tests cover snapshot immutability, native chunk and sampled-logprob export,
matched countdown construction and admission attribution. The actual
Qwen3.8 GPU forward/hook path and live Tinker instrumentation must be tested
on a small pilot before committing compute budget. No real model requests
are required to run the unit tests.
