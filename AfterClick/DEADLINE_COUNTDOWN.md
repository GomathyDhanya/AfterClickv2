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

## Countdown-only collection against the historical hidden arm

```sh
PLAN_ONLY=1 bash run-visible-27b.sh B01 guided-thinking
bash run-visible-27b.sh
```

This runs only 320 new model episodes (16 per task) in
`workflow-visible-27b`, preserving the original seeds and condition order.
Optional task and configuration filters permit staged collection. The
historical hidden results and paired launcher are untouched. The historical
comparison is not a newly randomized experiment: report any serving drift.

The raw layout is the same as the historical single-arm layout:
`<task>/<configuration>/model/1/<cell>/`. Every episode keeps its original
config, result, timing JSON, browser JSONL, PNG/ARIA/visible-text observations
and WebM recording. Each batch retains its manifest and qualification copies.
The event trace also contains the exact transmitted countdown and sampled
budgets. No API authorization headers are added to these logs.

## Validate and package the new evidence

From the repository root, using Python 3.11+:

```sh
python3 -m unittest discover -s tools/tests -p 'test_countdown_evidence.py'
python3 tools/countdown_evidence.py --audit-only
python3 tools/countdown_evidence.py
(cd AfterClick/countdown-package && shasum -a 256 -c SHA256SUMS VIDEO-SHA256SUMS)
```

The audit compares the 320 expected cells against the frozen historical
`dataset/episodes.jsonl`, including the original seeds, plan positions,
prompts, model settings and budgets. It checks completeness, validity,
countdown treatment, observations, raw logs, video and qualification provenance.
An incomplete or mismatched cohort is never presented as a complete package.
A failed/partial run is retained locally; inspect and archive it separately
before moving it out of the collection path and retrying. The runner does
not silently retry or replace infrastructure failures.

The package is a separate directory containing per-task lossless tar.gz
archives, original model WebM recordings, qualification copies in separate
support archives, an input-only JSONL and a result inventory CSV. Checksums
cover all published files other than the checksum lists themselves. Archive
members retain their original paths relative to AfterClick; the model video
directory mirrors the raw path beneath `workflow-visible-27b`. The package
does not delete or alter the raw evidence and refuses to overwrite an existing
package. For a custom collection root, supply `--raw` and `--out`.

The old restore and full forensic analysis scripts remain frozen to the
historical cohort; they do not automatically ingest the new package.
The new audit and inventory are a foundation, not a replacement for those
analysis scripts. Check Git file sizes before publication (GitHub rejects
individual files above 100 MiB); review any endpoint URLs or private data
before committing evidence. Do not embed secrets in endpoint URLs.
