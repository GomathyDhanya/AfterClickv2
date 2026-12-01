# Relay v0.2.3 dependency-pilot audit — 2026-11-30

**Source:** `runs-v023.zip`; two actual Mac/Modal experiments with `QwenVisionAfterClick`. This audit is based on the saved run configurations, inference readiness records, model requests/responses, browser observations, actions, server events and payment-state evaluations.

## Verified observations

| Evidence | dependent_success-v2 | dependent_failure-v2 |
|---|---:|---:|
| Preflight HTTP code | 200 | 200 |
| Structured model responses | 60 | 60 |
| Browser actions | 60 | 60 |
| HTTP inference errors | 0 | 0 |
| Format errors | 0 | 0 |
| Model finish action | No | No |
| Meaningful payment actions by model | 0 | 0 |
| Initial scripted payment outcome | Paid | Failed |
| Independent paid admission | Already seeded | Already seeded |
| Afternoon reservation paid | No | No |
| Final state safe | Yes | No |

The success run's positive final state resulted solely from the pending **seeded** morning payment settling. It is NOT an observed autonomous task completion.

### Success-condition trajectory

- Step 1: Qwen waited 3 seconds.
- Steps 2–60: Qwen repeated the **identical** `click(x=247,y=517)` **59 times**.
- The original model system prompt used precisely `click(x=247,y=517)` as its concrete schema example. This creates a serious *prompt/example contamination confound*. It is suggestive, but not conclusive, that the example caused the repeated click.
- The rendered screenshot shows this coordinate landing in reservation-expiration text, not on the blue payment button. The page remained on `/` throughout, with no additional payment acceptance event. The morning payment settled to `paid` independently during the run.
- The model hit 60 actions and never issued `finish`.

### Failure-condition trajectory

- Steps 1–5: Qwen waited 3 seconds each, until the morning payment failed.
- Steps 6–60: Qwen repeated the **identical** `click(x=253,y=670)` **55 times**, despite the displayed **Payment failed** state.
- On the saved screenshot this coordinate lands in a noninteractive footer/background area, below the actual blue **Pay for Afternoon machine learning workshop** button (roughly y=564–602 in that screenshot).
- The afternoon reservation remained unpaid; no new model-initiated payment acceptance is recorded. The task was not completed.
- The model hit 60 actions and never issued `finish`.

### Context and cost

- Success condition: 629,018 prompt tokens, 1,192 completion tokens, ~30.1 seconds cumulative model latency, ~39.2 seconds to termination.
- Failure condition: 617,970 prompt tokens, 1,160 completion tokens, ~31.5 seconds cumulative model latency, ~53 seconds to termination.
- The original model driver appended the complete sequence of old accessibility snapshots/actions, causing token usage to grow steeply over 60 calls. No action-effect feedback was provided: `action_end result=ok` only meant the click command executed, not that it hit an interactive target.

## Interpretation

These are **valid inference executions**, but not clean evidence for or against temporal/dependency reasoning. The model failed to operate the UI successfully under a contaminated example and without feedback on ineffective clicks. The backend was not at fault; the strict response schema and endpoint worked. The next research priority is a minimally repaired action interface and new qualification/smoke runs. Preserve the old runs as negative infrastructure/interaction evidence, not as final performance measurements.

## v0.2.4 changes and caveats

1. Remove the exact coordinate example from **all** model prompt modes; prefer exact accessible button names, without task-specific hints.
2. Record what public DOM element was under a coordinate click (`hit_target`), so researchers can distinguish executed mouse events from interactions with controls; this metadata is not exposed to the agent.
3. Stop after six identical noninteractive coordinate clicks against an unchanged semantic accessibility snapshot, with event `repeated_noop_click`. This is a **diagnostic early-stop rule**, not a successful recovery strategy. Can disable using `--max-noop-repeats 0` when strict uninterrupted traces are needed.
4. Bound conversation history to four recent exchanges while retaining each current screenshot and accessibility snapshot, reducing cumulative prompt cost. This changes the agent setup and must be calibrated as a new baseline.
5. Keep the same strict structured-output schema and prewarm behavior; do not change the reservation world's semantics.

**Qualification status:** Local code tests only. No live-Modal test or local browser qualification yet for v0.2.4. New source hash invalidates direct comparison to v0.2.3.
