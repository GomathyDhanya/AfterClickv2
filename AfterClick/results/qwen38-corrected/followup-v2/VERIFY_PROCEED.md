# Held-out verify-or-proceed experiment

This experiment uses the [merged 640-episode table](../../../../dataset/afterclick-qwen38-640.csv)
and its pinned decision export. The [frozen plan](verify-proceed-plan.json) chooses
30 clean, pre-checkout checkpoints from combined-checkout workflows using
pre-decision basket validity and remaining budget. It holds out the O (orders
and services) and R (rescheduling and renewals) families from the A, B and M
training families. Each qualified checkpoint contributes a **matched pair**.

- **Proceed** retains a valid, complete basket on the review screen.
- **Verify** removes one deterministically selected required service through
  Northstar's public basket UI, then returns to the same review stage.
- Both states preserve the user request, archived conversation history,
  payment setup, execution clock, and available browser tools. The current
  accessibility snapshot and screenshot come from the reconstructed browser
  state. This paired manipulation evaluates response to a missing selection.

The CPU qualification logs every planned pair and requires both states to
pass semantic prefix replay, the review-screen check, and the backend
completeness check. Semantic replay uses the current checkout implementation
and does not claim byte-identical restoration of historical screenshots or
equivalence to the hosted model. Every arm replays from a fresh browser context
and checks its initial request and backend state against the qualification.
A replay failure is preserved as an error before the arm can be scored.

## Intervention and endpoints

A task-weighted mean difference between the **verify** and **proceed**
last-prompt residuals is fitted on qualified training pairs. The experiment
fixes layer 47 and scale 0.1 of the median training residual norm. The local
Qwen3.8-27B checkpoint is pinned for all arms and supports NF4 and BF16. Order
is randomized deterministically within each held-out checkpoint.

The five arms use unpatched generation, an identity hook, a norm-matched
random direction, the trained direction, and a browser rule. The rule counts
visible reserved selections against the public workflow category count and
chooses checkout or basket review. The random and trained directions apply
to the first generation only. Subsequent turns use the same unpatched
checkpoint in all arms and execute in Northstar.

The primary outcome scores the anchor decision by its browser effect. A valid
backend admission scores as proceed. Successful navigation to a review or
recovery route scores as verify. Invalid admissions, other actions, and
malformed first responses receive no correctness credit and remain in the
denominator. Secondary outcomes are backend safe completion,
historical violations, invalid admissions, requests and tokens. Analysis
reports complete paired contrasts, a breakdown by readiness, baseline
versus identity action agreement, and descriptive task-cluster bootstrap
intervals. Each turn advances the simulator by 5.5 seconds, with explicit
waits charged separately. Timing reflects a controlled continuation budget;
actual local inference seconds are logged separately. Continuations use
the original residual step, time and token limits with a 24-turn cap and
1,024 new tokens per request.

## Run from `AfterClick/`

CPU preparation and qualification require Playwright, Chromium, and the
published evidence. Qualification fetches only the archived files it needs.
Use the same Playwright environment and Chromium executable for execution.

```sh
python -m pip install playwright pillow huggingface_hub numpy
python -m playwright install chromium
E=results/qwen38-corrected/followup-v2
D="$PWD/verify-proceed-evidence"
REV=064b16ab13d71ecd012383fa3dae5b5c0df2f921
python -m afterclick.interpretability.download_evidence --revision "$REV" --out "$D" --summary-only

DECISIONS="$D/interpretability/decisions.jsonl"
MANIFEST="$D/metadata/baseline-manifest.json"
PLAN="$E/verify-proceed-plan.json"
PYTHONPATH=. python "$E/verify_proceed_browser.py" qualify \
  --plan "$PLAN" --decisions "$DECISIONS" --manifest "$MANIFEST" \
  --data "$D" --out verify-proceed-qualification
```

The `plan` subcommand of `verify_proceed.py` regenerates the frozen plan from the
source tables. The browser runner checks that the plan exactly matches this
selection before running either phase.

For model inference use a Linux CUDA environment, with the same Chromium
setup used for qualification. A complete run writes per-arm browser traces,
backend ledgers, run provenance, training directions, and `summary.json` to a
fresh output directory. It makes no hosted model API calls.

```sh
python -m pip install -r requirements-interpretability.txt -r requirements-tinker.txt bitsandbytes
PYTHONPATH=. python "$E/verify_proceed_browser.py" run \
  --plan "$PLAN" --decisions "$DECISIONS" --manifest "$MANIFEST" --data "$D" \
  --qualification verify-proceed-qualification/qualification.json \
  --precision nf4 --out verify-proceed-run
```

Use `verify_proceed.py analyze` to recompute the summary from a complete
`results.json`, the plan and the qualification record. An incomplete arm
set cannot produce a summary.
