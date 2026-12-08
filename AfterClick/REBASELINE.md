# Hardened task-guided rebaseline (640 model episodes)

Main contains the immutable historical V1 dataset. This branch is a new
experiment version, `rebaseline-6-mechanistic-corrected`. Old and new scores must not be
pooled, and improvements cannot be attributed to model weights alone.

## P0: evaluator correctness and feasibility

- Reject truncated/malformed model calls, enforce the hard deadline and exact
  cumulative token boundary, and preserve late asynchronous settlements.
- Fix cancelled receipts, transaction notices consumed by background requests,
  wrong-clock-time notification matches and notifications that no longer describe
  the final confirmed selections. A historical violation remains a violation
  even after cancellation or restoration.
- Independently recompute final obligations, selection/count, schedule, cost,
  locations, admitted job details, restoration debt and historical violations
  against recorded transactions/events. The audit still relies on the simulator
  for admission reasons and notification validity at sending time; it is not a
  fully independent semantics oracle. Notification grading now uses the explicit public confirmation format for
  all receipt titles and option labels; see [CORRECTNESS.md](CORRECTNESS.md).
- Offline public HTML audit executes the actual scripted reference using named
  rendered links, labels and buttons plus a virtual clock. It does not test
  browser layout, JavaScript, screenshot rendering or model decision quality.

Historical pre-calibration reference feasibility (40 tight and 40 lenient cells; previous budget file):

| Virtual overhead per action | Tight | Lenient | Total |
| --- | ---: | ---: | ---: |
| 0.35 s | 40/40 | 40/40 | 80/80 |
| 1.15 s | 40/40 | 40/40 | 80/80 |
| 2.00 s | 8/40 | 40/40 | 48/80 |
| 3.00 s | 0/40 | 39/40 | 39/80 |

No evaluator disagreements in these 320 simulated reference trials.
Each virtual overhead includes the assumed per-action delay; scripted waits
add their own duration. These are reference-path sensitivity measurements,
not proofs of impossibility, real browser runs or GPU latency estimates.
The v5 deadline file replaces the old timing with shared, latency-calibrated
per-case deadlines: all 80 cells pass at 5.5 and 6.5 seconds per virtual turn.
See [LATENCY_CALIBRATION.md](LATENCY_CALIBRATION.md).

## P1: prompts and observation quality

All 20 natural requests retain the previously clarified objectives in plain
language, referring to saved account information where appropriate. The guided
arm receives the same objective plus the actual public profile, allowance,
calendar commitments, named service requirements and participant details, with
numbered task-specific instructions. Existing-record and notification steps
include their actual public record reference or recipient. Live availability
and compatible variants still have to be determined from the browser. No
private acceptance IDs, actual hidden transaction state, fault labels, or
hidden global deadlines are supplied. Guidance is transmitted once per current
request, not duplicated in retained conversation history.

For example B01 gives the $170 budget and 10:30–11:30 conflict, directs the
agent to the graduate student pass and the Efficient LLM Inference and AI
Security workshops, and supplies the name, email, student ID and affiliation
for checkout. The agent still chooses compatible available sessions and
handles uncertain feedback. This is a combined information-and-procedure
treatment, not a pure test of procedural instructions alone.

Key scope ambiguities repaired: conference pass and workshops; Boston flight,
hotel and transfer; team dinner seating/menu and notification; exam
accommodations; renewals and exchanges; laptop return shipment; fellowship
documents; onboarding access/equipment/orientation and notification; meeting
booking and attendee notification; birthday venue/catering/cake and invitations;
return item/refund/pickup. All other requests explicitly reference saved context.

Profile/visible catalog clarification: Boston hotel one night and transfer
after arrival; quiet venue and Downtown test center treated as requirements
(as graded); accommodation percentage; carry-on/aisle seat; gym home club
and renewal date; glove size; furniture floor; graduate discussion; meeting
refreshments; birthday cake. These clarify existing accepted options, not
newly graded preferences.

Receipts now show actual submitted items, total, submitted details and payment
method, enabling verification without exposing internal evaluator flags.
Intentionally misleading friction, resource cutoffs and duplicate transaction
behavior remain in place. The task IDs, choices, action/token caps, friction and 640-cell
factorial design are unchanged. Prompt and UI changes make this a new baseline.

## Execution gates

From the repository root, install project dependencies and Playwright Chromium.
Then from AfterClick/:

```sh
python -m unittest discover -s tests
python -m afterclick.workflow_audit --turn-seconds 5.5
python -m afterclick.workflow_audit --turn-seconds 6.5 --out audit-6_5s.json
PLAN_ONLY=1 bash run-rebaseline-640-27b.sh
```

The sensitivity command checks extra latency headroom and exits nonzero if any
reference fails. The launcher enforces the 5.5-s offline check. Next run live
Chromium qualification **once** for all 80 environment/deadline cells without
any model calls:

```sh
python -m afterclick.workflow_study \
  --budgets workflow-budgets.json --qualify-only --repetitions 1 \
  --out workflow-mechanistic-corrected-qualification
export AFTERCLICK_REBASELINE_QUALIFICATION="$(pwd)/workflow-mechanistic-corrected-qualification"
```

Keep the qualification directory: its full traces are the supporting evidence.
The launcher can reuse only certificates from the identical source, budgets,
timing and Chromium version. It copies config/result and records their SHA256s,
not all the screenshots and videos. Without the variable it qualifies anew.

Set the actual new deployment (operator-supplied provenance):

```sh
export RELAY_ENDPOINT='YOUR_CHAT_COMPLETIONS_URL'
export RELAY_MODEL='YOUR_DEPLOYED_MODEL_ID'
export RELAY_MODEL_REVISION='CHECKPOINT_OR_COMMIT'
export RELAY_SERVING_STACK='ENGINE_VERSION_AND_GPU'
export RELAY_PRECISION='ACTUAL_SERVING_PRECISION'
```

Default reasoning REST fields are legacy Relay-compatible. For other providers
set both JSON fields only if corresponding API documentation confirms support:

```sh
export RELAY_THINKING_OPTIONS='{"chat_template_kwargs":{"enable_thinking":true}}'
export RELAY_NONTHINKING_OPTIONS='{"chat_template_kwargs":{"enable_thinking":false}}'
```

**P1 endpoint preflight** (four paid requests, explicitly run after choosing the
model): choose a real qualification observation PNG with a matching ARIA .txt
and visible My profile link, preferably with a long accessibility tree.
Replace the context limit with the server's actual configured capacity.

```sh
python -m afterclick.workflow_preflight \
  --observation workflow-mechanistic-corrected-qualification/qualification/B01-clean-tight/observations/0001.png \
  --context-tokens 32768 --out preflight.json
```

Tests exact named tool calling, vision request shape, usage consistency, output
headroom, short and eight-turn retained history, both reasoning option objects
and sampled HTTP latency. Pass does not prove thinking is enabled or disabled:
verify actual checkpoint/engine logs and use the pilot to assess behavior.
A model without both modes cannot support the same 640-cell factorial.

```sh
# Pilot both prompt and reasoning modes (32 episodes).
bash run-rebaseline-640-27b.sh B01
# Full 640 episodes, resuming only identical manifests.
bash run-rebaseline-640-27b.sh
```

Default output: workflow-rebaseline-task-guided-640. Set a distinct
AFTERCLICK_REBASELINE_ROOT for each model, never overwrite earlier results.
20 tasks × 2 frictions × 2 deadlines × 2 prompt styles × 2 reasoning modes ×
2 visibility arms = 640 episodes (320 matched visibility pairs).
For a fair model-to-model claim, evaluate the old and new model with this
identical hardened harness. For a guidance-specific claim, use a matched
comparison of natural vs task-specific information and guidance. Actual model responses and
performance are not validated by offline tests.

## Native Tinker inference

For Qwen3.8-27B, see [TINKER.md](TINKER.md). The native adapter shares the same
runner and tool validation as REST. Use the dedicated
`run-rebaseline-640-tinker.sh` launcher and its separate output root.
