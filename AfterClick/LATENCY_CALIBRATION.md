# v5: latency-calibrated mechanistic rebaseline

The v4 O03 natural-prompt pilot (archive captured partway through collection)
had 13 completed episodes, all valid infrastructure trials but none safely
completed. There were 275 sampled responses, with all native input chunks,
sampled token IDs and aligned log probabilities captured. The instrumentation
is unchanged in v5.

## Empty basket versus expired hold

The v4 checkout conflated no selected items and expired selected items.
Six of 12 expired-hold rejections in the completed pilot had an empty basket
immediately before checkout. v5 returns an empty-basket message and logs
`empty_basket` only when the selected set is empty (including a missing
selection for a specific split-checkout group). A nonempty set with expired
holds still returns and logs the original expiration message. Incomplete
*nonempty* submissions remain admissible with evaluator violation reasons:
blocking those would change the phenomenon under study.

## Shared latency calibration

The pilot's observation-to-next-observation duration (capture, one model
decision, tool execution, and any wait) was:

| Mode | Samples | Mean | Empirical p90 |
|---|---:|---:|---:|
| Natural non-thinking | 143 | 3.752 s | 4.265 s |
| Natural thinking | 137 | 4.104 s | 5.009 s |

Use 5.5 s per virtual reference action, rounded above the larger measured
p90. Explicit reference waits add their own duration. This is a conservative
planning assumption from one task, not a bound on latency for every model
request. Guided prompts and harder workflows may take longer.

For each task, search a 5-second deadline grid starting at 35 seconds and
execute the existing reference through the public HTML adapter in clean and
friction settings. Choose the first grid deadline that qualifies both.
Set tight to that deadline times 1.35, rounded up to 5 seconds; lenient to
times 2.2, rounded up. Verify all four final cells using the same reference.
This gives tight/lenient slack for decisions beyond the reference rather than
selecting deadlines using observed success labels. A qualifying reference
is a sufficient feasible path at the assumed virtual delay, not proof of
minimum possible agent time or guaranteed success.

The 20 tasks have the same budgets across model, prompt, visibility and
reasoning conditions. Preserve task definitions, per-resource expiry/hold
fractions, 21-second external event time, 6-second settlement delay, 30-second
recovery allowance, action and cumulative token caps. Note that preserving
the fixed external event timestamp makes it relatively earlier in the
longer deadline schedule; this is an explicit versioned design decision.

Reproduce the frozen budget file from the previous commit:

```sh
git show 4d554452b48736adcf03239cdd40790354bc38da:AfterClick/workflow-budgets.json > /tmp/afterclick-v4-budgets.json
python -m afterclick.workflow_latency_calibrate /tmp/afterclick-v4-budgets.json \
  --out /tmp/afterclick-v5-budgets.json --turn-seconds 5.5
diff workflow-budgets.json /tmp/afterclick-v5-budgets.json
```

Offline final audit: 80/80 at both 5.5 and 6.5 seconds, zero evaluator
disagreements. Live Chromium qualification is still required, then evaluate
O03 first across all four prompt/reasoning configurations. Do not tune
deadlines based on success in the evaluation cells. If more calibration is
needed, freeze a new version and report the pilot separately.

## Restart without overwriting earlier evidence

Use [README.md](README.md) for Docker and API setup. On your Mac, stop the old
experiment before pulling. Do not delete its output or qualification files.
The v6 harness retains these v5 budgets but changes evaluator checks. See
[CORRECTNESS.md](CORRECTNESS.md). Use the newest qualification root and unset
any old output overrides:

```sh
unset AFTERCLICK_REBASELINE_ROOT AFTERCLICK_REBASELINE_QUALIFICATION
python -m unittest discover -s tests
python -m afterclick.workflow_audit --turn-seconds 5.5
python -m afterclick.workflow_study --budgets workflow-budgets.json \
  --qualify-only --repetitions 1 --out workflow-mechanistic-corrected-qualification
export AFTERCLICK_REBASELINE_QUALIFICATION="$PWD/workflow-mechanistic-corrected-qualification"
bash run-rebaseline-640-tinker.sh O03
# Inspect the pilot before committing to full collection.
bash run-rebaseline-640-tinker.sh
```

New default output: `workflow-mechanistic-corrected-tinker-qwen38-640/`.
Earlier evidence stays in `workflow-mechanistic-tinker-qwen38-640/` (v4)
and `workflow-mechanistic-calibrated-tinker-qwen38-640/` (v5).
Do not pool v4, v5, and v6 results. Budget increases can increase runtime and
actual billed tokens; action and token ceilings are unchanged.
