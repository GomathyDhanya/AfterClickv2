# Neutral agent protocol (v0.2.5 exploratory development)

## Scientific motivation

The previous version's instructions included an example coordinate action that
matched a subsequent repeated noninteractive click. The earlier dependent
runs cannot independently establish a failure of payment-dependency reasoning.
No fixed coordinate or task-specific recovery example is present in either
model system prompt in this version.

The user's only task objective remains:

> Can you finish my conference registration? I’d prefer the morning workshop, but afternoon is fine.

The model receives that request, its own prior browser-tool results, the
current screenshot and current accessibility snapshot. It never sees the
private payment evaluator or simulated settlement schedule.

## Two *alternative* output protocols

**Native function calling:** `--action-format tool_calls`

- The request supplies six browser functions using `tools`, each with a strict
  parameters object and no example actions.
- It supplies `tool_choice: auto` and **does not supply `response_format`**.
- The model's next tool call is taken from `choices[0].message.tool_calls`.
  A plain assistant message can also terminate the task.
- Exactly one browser tool call is accepted per decision. Arguments are
  parsed and locally validated against the function's action type.
- The actual assistant tool call and tool result (with matching tool-call ID)
  are retained for up to three complete prior exchanges.
- The tool result records whether Playwright executed the action; the next
  screenshot provides the new observable website state. Successful tool
  execution does **not** assert transaction or task success.

**Constrained response:** `--action-format json_schema` (existing tested path)

- The request supplies `response_format: json_schema` and **does not supply
  `tools`**.
- The model returns a one-action JSON object in message.content.
- The same browser executor receives validated actions.

The current SGLang ecosystem has open compatibility reports for combining
function calling and a separate constrained `response_format` in the same
request. This project intentionally does not send both simultaneously.

## Neutrality controls

- No preselected coordinates, named payment buttons, or suggested site route.
- No step-by-step advice about retries, reservations, idempotency, recovery,
  deadlines, or specific faults.
- Model input is restricted to user task and public browser observations.
- Tool names/descriptions define capabilities, not *which* action to choose.
- Same system prompt, tool inventory and protocol across clean/fault scenarios.
- Reference policies do **not** share the model's prompt and are not model
  baselines.
- Native tool calling and JSON schema generation are distinct agent-interface
  conditions, not interchangeable repetitions of one frozen treatment.
- The repeated-noop detector is a diagnostic termination and is not hidden
  behavioral guidance to the model.

## What has and hasn't been tested

- Local function definitions, action validation, synthetic tool-call
  responses, and previous project backend tests can be tested without Modal.
- Acceptance of native function tool calls by *this user's deployed Qwen
  server* has **not** been verified. The server must be configured to parse
  Qwen tool calls. Run the no-browser probe before a real episode.
- No user-facing application or evaluator semantics were modified here.
- This change alters the model interface and system prompt, so requalify and
  create new pilot runs; do not pool older model trajectories as matched runs.

## No-effect probe

```sh
export RELAY_ENDPOINT="https://redacted-endpoint.invalid/v1/chat/completions"
export RELAY_MODEL="QwenVisionAfterClick"
unset RELAY_API_KEY

python -m scripts.probe_model_action \
  --from-run ../relay_v02/runs-v02/qwenvision-clean-v3 \
  --endpoint "$RELAY_ENDPOINT" \
  --model "$RELAY_MODEL" \
  --action-format tool_calls
```

Look for exactly one `message.tool_calls` entry and a `VALIDATED ACTION`. A
plain assistant message may also be returned because `tool_choice` is auto.
That is a final answer, not a proof of tool calling. If the server returns an
HTTP 400/422 or malformed tool-call data, retain the error and keep using the
already-tested `json_schema` mode until tool parsing is configured.

## Model smoke (only after probe passes)

```sh
python -m relay.experiment \
  --run runs-v025/qwenvision-dependent-success-tools-01 \
  --scenario dependent_success --fault clean \
  --hold 180 --settle 18 \
  --max-seconds 240 --max-steps 60 \
  --model-max-tokens 1024 --policy model \
  --action-format tool_calls \
  --endpoint "$RELAY_ENDPOINT" --model "$RELAY_MODEL"
```

Please preserve existing runs under their original version directories.
