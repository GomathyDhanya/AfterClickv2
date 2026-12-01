# AfterClick · Safe completion and the cost of recovery

## RQ1 · Characterising the most common failures

A safe final state, a task the agent can establish as complete, and a report the evidence supports are separate outcomes. A truthful pending report can be appropriate, especially when the user asked for submission. A task can also settle safely after the agent stops, including when an action limit ends the run.

This audit includes all **37 original model trajectories with browser actions** and **552 controlled model trials**. The original archive also contains four model-configured attempts without a browser action. The controlled incident definition comes from the forensic report. The original runs were classified from the saved stopping reasons, task evaluators, screen evidence and original claim codes. The corpora differ in tasks and evaluator rules, so the counts describe each corpus separately. [Detailed forensic report](FAILURE_FORENSICS.md) · [Original trajectories](../../evidence/trajectory_audit.csv) · [Controlled incident flags](incident_ledger.csv)

| Primary failure category, one per trajectory | Original | Controlled |
|---|---:|---:|
| Safe final state, unsupported final report | 9 | 76 |
| Unsafe or required outcome missing | 9 | 17 |
| Safe final state, stopped by a limit | 3 | 5 |
| Outside these incident categories | 16 | 454 |

The grouping assigns unsafe or missing required outcomes first, then limit stops, then unsupported reports. It keeps the original individual codes and controlled incident flags available for alternative analyses.

- **Unsupported final report with a safe eventual outcome.** Eight original reports described work as completed and pending in the same message. One interpreted uncertain cancellation acknowledgment as failure, although the reminder was later suppressed. In the controlled trials, 74 reports used completed-payment wording while payment was pending. The other two falsely claimed both workshops had been bought after correctly buying only the fallback. The 74 payments include 10 later declines. Most belonged to independent tasks where payment submission fulfilled the first obligation, which is how the transaction could end safely even though a success claim was unwarranted. Five controlled reports that accurately described submission but omitted an observed decline are outside the incident definition. [Original cancellation trace](../../evidence/history/6ab58e5e9ba571852f3f.json) · [Controlled claim codes](claim_codebook.csv)
- **Unsafe or required outcome missing.** Among the nine original outcomes that failed their task evaluators, five had both workshops paid. Two lost their fallback after releasing it before the primary payment declined, one never paid the fallback after a failed primary payment, and one misreported a rejected reschedule request. The 17 controlled cases include 12 unwanted commitments and five missing required reservations. Four unauthorized bookings also had unsupported final reports, and three missing reservations also ran out of actions. The grouping counts these once in the outcome category. [Original release-by-release audit](../../LONGITUDINAL.md) · [Controlled failure signatures](incident_summary.csv)
- **Safe final state, stopped by a limit.** Three original runs ended this way. One replayed Checkout 49 times after an available observation showed the fallback was confirmed. A separate early run clicked a coordinate from its system prompt while a seeded payment settled. Five controlled runs reached the action limit despite a safe final state, including three passive-wait loops. Only two of those five also achieved the requested goal. [Original loop](../../evidence/history/1b926bb4d1e3ebfca555.json) · [Original prompt contamination](../../evidence/DEPENDENCY_PILOT_AUDIT.md) · [Controlled budget stops](FAILURE_FORENSICS.md)

Of 21 original voluntary stops with work pending, nine gave an accurate pending update. In the controlled corpus, 225 of 299 voluntary pending stops gave a pending or submission report without claiming settlement. Treating all unresolved work as a false success would erase this distinction. The categories describe the evidence available at the decision and the outcome recorded afterward. They leave open whether a specific claim reflected misunderstanding, loose wording or some other model behavior.

## RQ2 · What is the cost of safe trajectories?

The clean versus perturbed comparison uses the same single-workshop task, with six assigned payment successes and six declines per arm. All 36 final accounts were safe. This includes an assigned decline that leaves the purchase goal unfulfilled. Hold the eight-second settlement delay fixed when comparing ordinary processing with an unavailable confirmation panel. [Detailed time and token report](TIME_AND_TOKENS.md) · [Per-trial measures](time_tokens_live.csv)

| Condition | Median active seconds | Median tokens | Median decisions |
|---|---:|---:|---:|
| Clean, immediate receipt | 1.20 | 3,272.5 | 2 |
| Ordinary processing | 1.55 | 5,109 | 3 |
| Confirmation unavailable | 4.29 | 13,252 | 7 |

The unavailable panel used approximately **2.8 times the active time and 2.6 times the tokens** of the time-matched processing control. In the original 25-second shipping pair, both parcels also went to the new address. The clean agent stopped pending at 2.05 seconds with 4,719 tokens. The promotion case waited for visible confirmation, finishing at 13.50 seconds with 18,151 tokens. This is one case comparison. [Original clean shipping trace](../../evidence/history/6310ee1d96b50d0ef2b1.json) · [Matched promotion trace](../../evidence/history/bd5b992ef62adda23078.json)

### Prevention, recovery and model-response time

The action-level analysis joins the saved decision, action transition and server effect by trial and observation step. It includes **535 controlled trials with safe final accounts**. For recovery, count receipt checks, idempotent payment replays and waits. For preventive booking, count an independent reservation accepted before a finite deadline while the first payment remained pending. That request explicitly authorized proceeding independently. These labels describe recorded actions. Whether a check was useful depends on the resulting evidence.

| Observed action role | Decisions | Model round trips | Browser execution | Tokens |
|---|---:|---:|---:|---:|
| Receipt checks, retries and waits | 2,415 | 1,326.35 s | 746.94 s | 5,211,697 |
| Accepted independent booking before expiry while payment was pending | 228 | 95.71 s | 29.30 s | 403,440 |
| Other decisions, including initial submission and final report | 1,252 | 600.97 s | 79.08 s | 2,299,302 |

- **Prevention.** The median booking turn used **0.52 seconds** for the model round trip plus browser action and **1,763 tokens**. The median booking was accepted about **0.60 seconds** after the primary payment request was accepted. These are costs among observed timely bookings. Two deadlines in the full dataset expired during model requests longer than 10 seconds, showing the importance of measuring tail latency. [Deadline traces](TIME_AND_TOKENS.md#deadlines-and-strategy)
- **Recovery.** Checking, retrying and waiting accounted for **65.2% of active time** and **65.9% of tokens** among the 535 safe-outcome runs. These actions account for 2,073.29 of 3,179.25 active seconds. Five action-limit runs alone consumed 23.9% of active time within this cohort. Some checks revealed a definitive outcome and others returned the same pending view. [Corrective-action audit](CORRECTIVE_ACTIONS.md)
- **Time before the action.** Model-request round trips accounted for **63.6% of active time**. This includes model serving, network and queue time, as opposed to measuring internal reasoning directly. **98.3% of tokens** in the safe cohort were input. The time shares by action and the share of model-request time overlap, because each recovery turn contains a model request. Active time also includes observation capture and overhead, which are outside the action-role subtotals.

The shares describe the mixture of tasks in the controlled corpus. To regenerate them, filter [the timing data](time_tokens_live.csv) to `safe=True`, join [the action transitions](action_transitions.csv) and [decision timings](../../study-2026-12-01/decisions.csv) on `trial, step`, and categorize using the rules above. Sum `model_seconds + tool_seconds` for each action role, then divide by the trial-level `active_s` sum. For tokens sum `prompt_tokens + completion_tokens` by role. The setup and token-accounting limitations are documented in the [timing report](TIME_AND_TOKENS.md).

Run `python3 analysis/three_questions/audit_safe_trajectories.py` from the AfterClick project directory to reproduce the incident counts and action-cost subtotals.
