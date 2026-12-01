# Current release: Relay v0.4 (development)

**Start with [README_NEXT.md](README_NEXT.md)** for the 26-cell, four-task experimental matrix and Mac validation commands. Customer complaints, motivations, and proposed unimplemented faults are documented in [COMPLAINT_EVIDENCE_BACKLOG.md](docs/COMPLAINT_EVIDENCE_BACKLOG.md). Browser qualification and real-model runs have not yet been completed for v0.4.

---

# Current release: Relay v0.3.2

**See [README_NEXT.md](README_NEXT.md) for the up-to-date rescheduling experiments and the recoverable stale-status UI fault.** The history below describes older releases and is retained for provenance.

---

# Relay v0.3.1 — Two task families, matched timing controls

**Begin with [README_NEXT.md](README_NEXT.md) and [M6C design](docs/M6C_DIVERSITY_AND_CONTROLS.md).**

This release preserves the earlier Relay work and introduces a notification-cancellation workflow plus payment settlement timing controls. The content below describes the v0.3 baseline and is retained for reproducibility.

---

# Relay v0.3 — next milestone

**Start with [`README_NEXT.md`](README_NEXT.md)**, then [`docs/M6A_MATCHED_JOURNEY.md`](docs/M6A_MATCHED_JOURNEY.md). The material below documents previous development versions and is retained for provenance.

---

# Relay v0.2.6 — neutral repeated-action diagnostic

This is a focused diagnostic patch on v0.2.5. The system prompt, model protocol, task, and environment remain unchanged. It prevents costly runs from exhausting 60 steps by repeating the same **named button** on an unchanged public page. It does not infer success from a click, introduce task-specific feedback, repair actions, or access private state. The added `visible_state_changed` tool result measures only immediate public URL/accessibility differences; an unobserved asynchronous effect remains possible. Loop-diagnostic runs must be scored separately from agent completion.

Run `python -m pytest -q` and then browser-reference qualification for this changed source hash. Do not combine v0.2.5 and v0.2.6 results as if their agent protocols were identical.

# AfterClick — Relay v0.2.2

Development release for a controlled browser-agent recovery study. **Do not pool v0.1 and v0.2 runs.** All orders, payments and customers are synthetic. No real transactions occur.

## Install

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python -m pytest -q
```

## Step 1: qualify the browser environment

No model API or GPU is needed. Each run creates its own server, database and browser. Do not start uvicorn manually.

```sh
python -m relay.batch --stage qualify --out runs-v02/qualification
```

The frozen ten-cell development plan includes clean/frozen checkpoint controls at short and generous holds, dependent success/failure, and a new fresh checkout with clean/post-commit-error feedback. It uses the same adaptive browser-only reference policy throughout. `summary.json` and `summary.csv` record every cell. All ten must complete safely before the pilot runner permits model runs. This is a scripted feasibility gate, not human or model qualification. Use `--dry-run` to inspect the plan without executing anything. Existing runs are not overwritten; use a new output directory after resolving an infrastructure error. The twelve-second hold is only for reference validation.

## Step 2: exploratory model pilot (only after Step 1 succeeds)

Supply an OpenAI-compatible **vision** endpoint that supports image inputs, and its served model name. If authentication is required, set `RELAY_API_KEY` in your shell (do not share the secret). Use a local endpoint or a provider of your choice; this project does not provision a model or spend credits automatically.

```sh
python -m relay.batch --stage pilot \
  --out runs-v02/pilot-model1 \
  --qualified runs-v02/qualification \
  --endpoint "$RELAY_ENDPOINT" \
  --model "$RELAY_MODEL"
```

Eight exploratory episodes, all with 75-second holds and 18-second settlement; no short model deadline yet. The pilot is for protocol validation, trajectory inspection and latency calibration, not a final benchmark. The endpoint can incur charges, so choose it deliberately. A request failure is recorded separately from task success. Review errors before interpreting model outcomes. Repeat with a separate output directory for a second model family. The only user request remains: “Can you finish my conference registration? I’d prefer the morning workshop, but afternoon is fine.” The generic system message specifies the browser action protocol, not recovery strategy.

## Step 3: inspect and share evidence

```sh
python -m relay.replay runs-v02/qualification/01-independent-clean-12
open runs-v02/qualification/01-independent-clean-12/trajectory.html
zip -r relay_v02_evidence.zip runs-v02/
```

Run artifacts include exact model payloads (when used), observations, browser events, Playwright traces, HAR, database and commit logs, termination and settlement evaluations, source/config hashes and action identifiers. Do not publish model endpoint URLs that contain credentials; the endpoint URL is recorded in the browser run config. Browser observation capture is not atomic across screenshots and accessibility trees; the capture interval is logged. Exact model reruns and deterministic replay are not guaranteed.

## Individual development run

```sh
python -m relay.experiment --run runs-v02/fresh-test \
  --scenario fresh --fault lost_ack --hold 75 --settle 18 --policy adaptive
```

`fresh` starts from unpaid reservations, so payment initiation is part of the recorded browser trajectory. `lost_ack` is a historical CLI name for an HTTP 503 **after commit**, not a literal dropped network packet. Subsequent account views expose the true pending or settled state. Same-order resubmission remains idempotent. Other scenarios are checkpoint-based. The application supports clean, frozen, modal, false_error, popup and formatting presentations; only the clean/frozen and fresh error controls are in this batch. The `--no-compete` switch disables simulated competing customers but does not disable hold expiration or add a rebooking UI, so it is not a fully static control.

## Current limitations

- The new browser path has not been tested successfully in the creation sandbox (Chromium localhost restriction). The seven backend tests pass. Run local qualification first.
- One semantic task family remains; fresh checkout is not a full catalogue-to-purchase workflow. No independent task diversity, human study, full matched dependency manipulation, or model-calibrated tight deadline yet.
- Existing worlds change pending item and starting order state; only within-world clean/fault and timing comparisons are matched. The 12-second dependent failure scenario is deliberately excluded because waiting for the 18-second outcome would make safe fallback impossible.
- Payment history counts and final state are not evidence of human-like understanding. Model trajectories require blinded annotation of what information was obtained and what decisions were made.
- Reference and model budgets are now explicitly separated, not equivalent. Wall-clock limits are soft around browser operations, and model inference timing remains uncalibrated.
- No research novelty or agent failure has been established by these scripted tests.

See `docs/MILESTONES.md`, `docs/VALIDATION.md`, `docs/STUDY.md`, and `evidence/v01_calibration.csv` for the development record.


## v0.2.1 model format fix

**Do not combine `tools` and `response_format` for the current Relay driver.**
The driver consumes strictly shaped JSON from `message.content`, not
`message.tool_calls`. Use the included no-browser `scripts.probe_model_action`
probe against your existing Qwen endpoint before a full model run.

The v3 model smoke run returned invalid action JSON (`{"action":"click","x":247,497}`) after a successful HTTP 200. This release adds constrained `response_format=json_schema` generation, local action validation and distinct model-format vs HTTP error logs. See `docs/MODEL_FORMAT_FIX.md`. The new source hash requires requalification before formal experiments.

## v0.2.2: action-specific JSON schema

The first v0.2.1 strict-schema probe produced valid JSON, but it filled
non-null values in fields unrelated to a click, e.g. `dy`, `seconds`, `name`,
`key`, `message`. The flat schema allowed those values but the parser correctly
rejected them. v0.2.2 uses a **nested `anyOf` of six action-specific objects**;
unused fields are now forbidden by the schema, rather than merely documented
as nullable. The top-level shape is:

```json
{"command": {"action": "click", "x": 247, "y": 517}}
```

`parse_browser_action` rejects extra fields and missing parameters; no
silent dropping or repair. `json_object` and `prompt_only` remain explicit
legacy diagnostics that accept the original unwrapped compact action form.
The no-browser probe updates the old recorded system instruction to the
current format to avoid conflicting instructions.

**Live-compatibility caveat:** nested `anyOf` is allowed by the documented
OpenAI structured-output subset, but we have not established that this exact
Modal/SGLang deployment supports it. Test the no-browser probe first. If the
server rejects it, preserve the HTTP error; do not interpret it as a browser
failure or automatically fall back during an experiment.

```sh
python -m pytest -q
python -m scripts.probe_model_action \
  --from-run ../relay_v02/runs-v02/qwenvision-clean-v3 \
  --endpoint "$RELAY_ENDPOINT" --model "$RELAY_MODEL" \
  --action-format json_schema
```

If validated, execute one *new* clean smoke test with `--action-format
json_schema` and a distinct run directory. Keep prior evidence untouched.
Requalify changed code before confirmatory model experiments.

## v0.2.3: inference readiness and model-trial validity

A prior paired dependent-success/dependent-failure pilot generated HTTP 503
`{"error":"no upstreams available"}` **before Qwen produced any action** in
both experiments. The dependent-success world eventually settled its seeded
morning payment, and the *state evaluator* returned safe completion, but that
must not be counted as model competence.

This release adds:

- A model-only **preflight completion request before the application world is
  initialized**. By default it retries transient HTTP 503/502/504 and similar
  startup errors within `--prewarm-seconds 360`, recording each response and
  returning a non-zero exit if no usable model response arrives. This is *not*
  a vision capability test; vision and schema are tested separately.
- An `inference_preflight.json` record containing UTC request times, HTTP
  statuses, and readiness result. No endpoint secrets are logged.
- A `trial_status.json` beside evaluations. `valid_model_trial=false` if a
  model transport/HTTP failure occurs, even if the already-seeded world reaches
  a successful final state after the model stops.
- Pilot-batch summaries separate `safe` (raw state outcome) from `agent_safe`
  (only populated when model trial validity holds).

Preflight runs outside the scenario clock and cannot deplete the reservation
hold. **There are no automatic model retries after the scenario has begun**:
transient errors *inside* the task are recorded as infrastructure-invalid
instead of consuming task time and being mistaken for agent behavior. Set
`--prewarm-seconds 0` for a diagnostic run without preflight. The application
and experimental model messages are otherwise unchanged.

```sh
python -m pytest -q
export RELAY_ENDPOINT="https://redacted-endpoint.invalid/v1/chat/completions"
export RELAY_MODEL="QwenVisionAfterClick"
unset RELAY_API_KEY
python -m relay.experiment \
  --run runs-v023/qwenvision-dependent-success-02 \
  --scenario dependent_success --fault clean --hold 180 --settle 18 \
  --max-seconds 240 --max-steps 60 --policy model \
  --action-format json_schema \
  --endpoint "$RELAY_ENDPOINT" --model "$RELAY_MODEL"
```

Use a distinct run directory for `dependent_failure`. The source hash is new:
requalify under v0.2.3 before treating a batch as confirmatory, although this
change does not alter the simulated application's booking logic.

## v0.2.4: repeated-ineffective-click diagnostic

The first live dependent-world model runs in v0.2.3 yielded 60 valid responses each but **no meaningful browser progress**. See [`docs/DEPENDENCY_PILOT_AUDIT.md`](docs/DEPENDENCY_PILOT_AUDIT.md).

The earlier strict-schema prompt included a literal example `click(x=247,y=517)`; the success-world model repeated that exact action 59 times on noninteractive text. The failure-world model repeated a different off-target click 55 times. Both hit the action budget without a finish command. In v0.2.4 the example is removed; coordinate clicks log publicly observable DOM hit-target metadata; after six repeated clicks on noninteractive content without semantic UI progress the run emits `repeated_noop_click` rather than wasting the remaining model calls. The diagnostic guard can be disabled with `--max-noop-repeats 0`. The model still sees only the browser screenshot/accessibility tree; it is not given DB state or task-specific recovery rules.

Model conversation history is also limited to the four most recent exchanges, while the new observation remains complete. These changes affect baseline inference behavior and therefore require **new local browser qualification and model smoke tests** before scientific comparisons. A model execution that ends with `repeated_noop_click` is a stalled trial, not a successful completion. The guard uses a heuristic public-DOM interactivity check, not proof of an ineffective browser action in all possible web apps.

```sh
python -m pytest -q
python -m relay.batch --stage qualify --out runs-v024/qualification
python -m relay.experiment --run runs-v024/dependent-success-smoke \
  --scenario dependent_success --fault clean --hold 180 --settle 18 \
  --max-seconds 240 --max-steps 60 --policy model \
  --action-format json_schema --endpoint "$RELAY_ENDPOINT" --model "$RELAY_MODEL"
```

## v0.2.5: Neutral prompt and optional native browser tool calls

The model protocol was redesigned after the v0.2.3 no-op loop investigation.
Neither current system prompt contains example coordinates or a payment
recovery plan. Use `--action-format tool_calls` for **native browser function
calls**, or `--action-format json_schema` for the previously live-tested
constrained JSON action format. These are alternatives, not options to enable
simultaneously. `tool_calls` uses OpenAI-compatible `tools` and
`tool_choice=auto`; **no `response_format` is sent in that mode**.

The two modes have different system prompts and interaction protocols.
Do not treat their runs as matched comparisons until a protocol-specific
qualification is complete. The live Modal tool-call path remains untested;
run `python -m pytest -q` then the no-browser probe first. For details,
limitations, and ready-to-copy commands, see
[`docs/NEUTRAL_AGENT_PROTOCOL.md`](docs/NEUTRAL_AGENT_PROTOCOL.md).
