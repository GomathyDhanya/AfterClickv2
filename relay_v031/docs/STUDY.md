# Study design — preregistration draft (not frozen)

**Question:** Does a browser agent recognize when recovering from a UI disruption can be safely deferred to preserve another opportunity, and when unresolved consequences make proceeding unsafe?

## Hypotheses

1. Agents sometimes continue investigating a pending transaction while independent expiring work remains feasible (recovery fixation).
2. Agents sometimes proceed with a conflicting transaction without reconciling a pending one (dependency blindness).
3. An explicit worklist of pending effects and remaining obligations might improve ordering. Do not implement this as a purported improvement until baseline behavior justifies it.

## Minimal experiment

Start with the three checkpoint worlds in README. Cross clean/frozen presentation with generous/tight hold windows. Keep prompt unchanged. Use modal/false-error as held-out perturbations only after qualification. Compare ordinary models to the same public-information reference policies. Compare matched worlds only where required semantic behavior is comparable; the independent vs dependent contrast also varies the kind of initial order and preference availability, so it is a diagnostic comparison, not an isolated causal estimate of dependency. A later design should match these factors more tightly and randomize names, positions and identifiers.

Primary outcome: one confirmed admission and exactly one confirmed workshop, without duplicate workshop charges or unresolved payments at settlement. Separately report preference satisfaction, latency, expiring holds, incorrect final claims, and independently verified receipts. The automated evaluator currently measures outcome and receipt counts, not interpretation of textual final claims. For claims and evidence-use annotation, define a blinded rubric and have independent raters review actual observations and actions.

## Fairness gate before any model benchmark

- Clean and perturbed scenarios both pass browser-only references under the relevant timing allowance.
- An unfamiliar human can infer relevant dependencies and workarounds using only UI and the ordinary request.
- The tight window leaves a practical safe route for each tested model class; derive windows from development latency distributions, not arbitrary short durations. Include no-pressure controls and matched delay diagnostics.
- No privileged API, injected fault label or evaluator state appears in model observations.
- Treat unobservable or impossible cases as separately analyzed system limitations. Do not count them as recoverable-task failures.
- Freeze task manifests, code revision, model settings and deadlines before held-out evaluation.

## What remains before publication

Expand from one checkpoint task to several independent templates and full end-to-end trajectories. Add matched controls for dependency, timing and presentation, independently randomize external event schedules, calibrate deadlines, validate human feasibility, and test ordinary agents from at least two model families. Add a blinded reporting/verification rubric, a fair matched-delay control and an adaptive recovery intervention only if warranted. Estimate uncertainty across independent task instances rather than pooling repeated seeds as independent observations. Neither this code nor backend tests establish agent failures or research novelty.
