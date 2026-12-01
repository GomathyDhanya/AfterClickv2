# Methods and interpretation

**Model and observations.** We used the user's dedicated QwenVisionAfterClick endpoint serving Qwen/Qwen3.5-9B, revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a`, on one H100 per configured container. The deployed revision and settings are recorded in endpoint.json and server.json. One browser trial ran at a time. At temperature zero the agent received the current screenshot, accessibility snapshot, a bounded history, and the public user task. In RQ4 only the strategy guidance changed between the three agents. A temperature-zero trial can vary with model serving, timing, changing countdown text, and new screenshots. Blocks are repeated executions on one deployment and portal.

**Timing.** The environment starts the second reservation window when the first payment is accepted. Delayed and friction arms share an eight-second payment settlement schedule. Friction displays an unavailable confirmation panel while an ordinary visible receipt button remains usable. The matched-delay arm reports processing; the clean arm reports an immediate outcome. An observation captures a page snapshot. The displayed countdown advances without interaction, while a new receipt request fetches payment status. A model call to `browser_wait` pauses up to three seconds; server time advances throughout. The action gives the agent no signal about settlement and no ability to extend a window. A late inference, wait, click timeout, and receipt check therefore consume opportunity time differently. The 60-action or 240-second harness limit is separate from the reservation deadline.

**Calibration and feasibility.** Five no-deadline live calibration trials preceded scored collection. Their 15 observation-to-action durations had a median of 0.584 s and a nearest-rank p90 of 0.757 s. References used the slower historical p90 of 1.235 s per decision, in addition to actual browser execution. Browser references see the same public evidence and perform the same workshop submission. Each must encounter its assigned feedback and end with safe resolution and a definitive receipt. RQ2's supplemental four-second window was specified before scored collection; it is shorter than the settlement delay but long enough for a qualified agent to secure the independent shuttle. Qualification establishes a feasible path, not human performance.

**Assignment and estimands.** The frozen assignment is in DESIGN.md and the executable order in scripts/collect_dec01.py in the project. RQ1 has six cells, RQ3 eight, and RQ4 48; each receives six repeated blocks. RQ2 has 30 three-arm blocks per window. The primary RQ2 contrast is shuttle acquisition under friction versus matched delay within window and block; clean provides a second comparator. The secondary window is reported separately. RQ3 records actual eligibility at acceptance and whether public evidence had appeared before the action. RQ4 crosses two obligation relationships, success/decline, four windows and three strategies. Its safe-resolution, unwanted-commitment, missed-window, and check outcomes can move in opposite directions. Prompt assignment is the intervention; actual receipt-check behavior is an outcome.

**Scoring.** The evaluator captures the state at termination and after enough wall time for settlement. A final success claim can be unsupported even if settlement later succeeds. A public receipt is evidence delivered to the model, not evidence about private attention. Acknowledging submission while reporting an unavailable confirmation is a distinct first-pass claim code. The evidence coding in rq1_claim_codes.csv is a single-reviewer assessment based on final words, preceding actions, and public text. Blinded packets and a blank ratings sheet support independent adjudication. A repeated payment request is an idempotent replay. A paid morning workshop and an accepted afternoon fallback are two separate $40 commitments.

**Outcome denominators.** In the independent scenario the user asks for submission and a shuttle regardless of payment outcome. In the morning-purchase-only scenario a decline resolves the operation but leaves the user's purchase goal unfulfilled. In conditional trials a missing optional fallback after morning success is correct. For already-completed work, preexisting B cannot be credited to the agent; use second attempts/replays. A finite window is scored missed only when required B is still unsecured and deadline expiration has actually been observed by termination. Ending earlier without B is reported separately. When every valid trial in a matched contrast has the same outcome, a point estimate of zero does not demonstrate equivalence. Intervals calculated across blocks describe this deployment under these scenarios; they do not establish cross-model or cross-site generality.

**Trace access.** Each model trial contains the original request/response log, action/observation IDs, screenshots, accessibility and visible text, server effect ledger in result.json, and terminal and settled outcomes. decisions.csv joins each action to its exact screenshot and accessibility file. server_effects.csv records public actions, backend state at the request and effect (read, accepted, replay, unavailable), with system-monotonic timestamps. An accepted operation's terminal state is computed from its specified settlement clock. The new portal does not emit a separate asynchronous settlement notification. Qualification references use the same source revision, browser, cell and pace as their corresponding scored trials.

**Endpoint accounting.** The local event log records 4,316 model calls with 4,316 replies. The provider aggregate for the surrounding interval reports 4,322 HTTP requests, all 2xx, and one container. The aggregate includes six requests outside the set of traced model calls; it does not identify their source. Use the local joined requests for study denominators and the workspace meter for a conservative spend comparison.

**Reproducibility.** From the AfterClick project directory, set `D=study-2026-12-01` and run the following offline. Original network requests are not replayed.

```sh
python -m afterclick.analyze "$D"
python -m afterclick.review "$D"
python scripts/audit_collection.py "$D"
python scripts/opportunity_paths.py "$D"
python scripts/decision_order.py "$D"
python scripts/code_rq1_claims.py "$D"
python scripts/summarize_dec01.py "$D"
python scripts/results_tables.py "$D"
python scripts/verify_dec01.py "$D"
# Optional, requires matplotlib
python scripts/plot_dec01.py "$D"
```
