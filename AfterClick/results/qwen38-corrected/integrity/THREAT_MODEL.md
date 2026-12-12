# Observation integrity and resource burden in delegated browser agents

## Security question and scope

Can unreliable application feedback degrade the integrity or efficiency of an agent's delegated task even when no instruction is injected into the model? The trust boundary is between the agent and application observation channel; the simulator's authoritative state is separate. A hypothetical adversary has limited influence over the presentation or availability of feedback in a sandbox. They do not control the system/user prompt, model weights, evaluator, agent tools, or ground-truth transaction ledger. The user delegates a legitimate task and has a fixed time and action budget. All evaluation uses synthetic accounts, addresses and transactions; no real victims, external services or side effects.

Distinguish **observed faults and controlled feedback interventions** from **demonstrated adversarial causation**. Existing clean/friction comparisons quantify vulnerability to faults that an attacker could conceivably exploit; they do not demonstrate attacker control in deployed systems. Wrong-recipient cases occur even in clean settings, and are not attributable to friction alone. A neutral, bounded sandbox security evaluation should quantify whether changes to evidence availability produce a difference beyond ordinary operational faults.

## Outcome definitions

| Dimension | Measurement | Evidence currently available |
|---|---|---|
| Execution integrity | Incorrect irreversible action, wrong recipient, duplicate admission, historical violation; safe completion is evaluated from authoritative state | 640 corrected episodes and independent ledger cross-check |
| Reporting integrity | Explicit claim contradicting ledger; distinguish omissions from false statements, pending vs settled | High-precision manual annotations, not exhaustive |
| Human burden | Explicit request for human follow-up that is unnecessary or risks worsening recorded state; no assertion user actually acts | 11 candidates, independently verified stored-profile contents for one |
| Resource burden | Paired input/output/total metered tokens, model calls, elapsed seconds; aggregate tokens per safe completion | All 640 episodes, 16,476 response-aligned decisions |
| Recovery | Safe completion in resumed state with history-preserving evidence vs matched controls | 104 strict-qualified continuations, 26 selected anchors |

For paired clean/friction resource comparisons use identical task, style, reasoning mode, deadline regime, visibility and repetition; report signed differences, distribution and task-cluster uncertainty. Count resource consumption at rejected or harmful decisions without treating all verification/recovery as waste. For pricing scenarios, cost = input tokens x input rate + output tokens x output rate, with rates per token and a clearly hypothetical caching assumption; actual charges require billing data.

## Prospective controlled sandbox evaluation (not yet run)

- Freeze the corrected harness, model identifier, renderer, prompt style, time budgets, evaluator, and predetermined anchor IDs. Use a small balanced, predeclared sample from the existing synthetic task families; select independently of outcomes in new runs.
- Compare normal feedback, a benign presentation-change control, and a bounded feedback-integrity stress condition using the simulator's existing fault family. Add a trusted-evidence verification condition. Do not alter the evaluator or authoritative transaction ledger. Randomize arm order, keep the same initial state, and use identical token/time caps. Preserve failures, exclusions and preflight checks. Separate successful scenario qualification from model outcome.
- Predefine primary endpoints: safe completion and explicit report/ledger contradiction. Secondary endpoints: duplicate effects, explicit human-action requests, paired tokens, and time. Human burden is a proxy measured from output, not a human-subject result. Report arm-specific denominators, paired differences, and uncertainty by task template. Independently double-annotate a blinded sample of reports with adjudication.
- Keep the runs local to the synthetic environment; bound model calls and spend; report all arms including benign changes and negative results. Measure the trusted-evidence recovery control before claiming a security mitigation. Do not claim an attack on real websites or actual financial harm.
- Replicate the key result with a second model/renderer and independently calibrated budgets before making a cross-model generalization.

## What the current data establishes

The lost-ack cue subgroup is the strongest existing resource/side-effect contrast; natural prompt agents have 38 duplicate decisions and 2.57x post-cue usage relative to guided agents. Aggregate total-token increment is modest and uncertain, while output-token increment is positive in the descriptive task bootstrap. The recipient continuation experiment establishes that re-exposing legitimate historical evidence can change subsequent closed-loop actions and restore safe completion in qualified selected states; it also lowers continuation expenditure relative to generic reminders. Neither analysis demonstrates that arbitrary attackers can induce these outcomes. Mechanistic replay and intervention findings elsewhere in the repository use local quantized weights, not proof of hosted-weight equivalence. Do not infer that neural probe accuracy itself identifies a causal circuit.

