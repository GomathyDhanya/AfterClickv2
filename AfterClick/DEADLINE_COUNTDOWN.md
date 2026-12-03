# Deadline visibility experiment

This branch adds a binary treatment to the original AfterClick design:
**hidden** versus **countdown**. Original tasks, fault assignments, user
prompts, tools, limits, and evaluation rules are unchanged. Cumulative token
caps are still enforced but not disclosed.

The countdown is sampled after each browser capture, before constructing the
current model request. It shows remaining and initial nominal workflow time,
hard agent execution time (including the existing recovery allowance), and
decision steps. Individual resource expiration times differ; the nominal
workflow deadline is not a universal cutoff. The hard cutoff remains
`1.25 * world.deadline + args.recovery`. Time advances during inference.
A rejected tool call consumes a step. The current step is included in the
displayed count. No strategy or urgency instruction is added. Previous
countdown fields are not appended to historical observation text (exact
transmitted requests remain in the event trace).

## Offline checks

From `AfterClick/`, with the original dependencies installed:

```sh
python -m unittest discover -s tests -p test_budget_visibility.py
python -m unittest discover -s tests -p test_workflow.py
PLAN_ONLY=1 bash run-countdown-27b.sh B01 guided-thinking
```

## Matched pilot

With the original endpoint and model configured, and the calibrated
qualification directory restored as described in the original README:

```sh
bash run-countdown-27b.sh B01 guided-thinking
```

This runs eight model episodes (clean/friction × tight/lenient × visibility).
Without filters the launcher collects 640 episodes (including a new hidden
baseline) in `workflow-countdown-27b`. Set `AFTERCLICK_COUNTDOWN_ROOT` to a
fresh path for a different collection or `AFTERCLICK_QUALIFICATION_ROOT` if
the restored qualification is elsewhere.

The runner accepts `--budget-visibility hidden|countdown|both`; default is
hidden. Both arms are shuffled together within each repetition with the
recorded seed and identical case budgets. Qualification runs once per
environment/deadline cell and retains historical-source validation.
The new runner has a different source fingerprint. Old output manifests
intentionally cannot be resumed with this new runner.

Paired model paths are `model/<visibility>/<block>/<case-condition>`;
configs, plan rows, results and model-start events identify the treatment.
Model-start/end/error events record sampled budgets. Hidden requests do not
receive the budget field. Post-termination evaluation is unchanged.

The historical publication analysis and archive scripts target the frozen
320-episode cohort. Adapt their ingestion and grouping before using the new
paired paths. Compare matched conditions within the new cohort, and report
safe completion, violations, fault exposure, termination, steps, reasoning
tokens (where available), total tokens and inference time. The added countdown
text incurs input-token overhead, counted against the unchanged token cap.
