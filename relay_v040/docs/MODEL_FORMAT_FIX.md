# Model action protocol fix (v0.2.1)

## Evidence and diagnosis

In `qwenvision-clean-v3`, the first Modal completion returned HTTP 200 but
`message.content` was `{"action":"click","x":247,497}`.
This is invalid JSON: the `y` field name is missing. The model driver stopped
before executing any browser action. This is not a navigation failure.

## Changes

- Defaults to Chat Completions `response_format: json_schema` with a browser action schema.
- Sets `max_tokens=1024`, `reasoning_effort=none`.
- Validates action-specific required fields, types and unexpected fields.
- Records `model_format_error`, `model_http_error`, `model_transport_error`
  distinctly. No silent correction or back-end leakage.
- Adds `--action-format` with `json_schema` (default), `json_object`,
  `prompt_only` as an *explicit* compatibility option.
- Adds `--model-max-tokens` (default 1024).
- Includes unit tests for the malformed historical response.

## Structured outputs vs tool calling

Relay's current browser controller uses **structured outputs only**. It does **not**
pass a `tools` array, because its Playwright executor consumes an action JSON
object from `choices[0].message.content`. In a tool-calling architecture, the
agent would instead parse `choices[0].message.tool_calls`, validate the
function name and arguments, and explicitly dispatch to Playwright. Mixing
`response_format` and `tools` is unnecessary for this fix and can change how
SGLang responds. The example with `get_weather` is not a browser action schema.

## Caution

The endpoint's exact deployed SGLang version has not been tested with
`response_format=json_schema` yet. If it rejects the schema with HTTP 400/422,
use `--action-format json_object` for a diagnostic run and inspect logs.
Do not silently mix output modes in formal comparisons; document the selected
mode and recalibrate budgets. A valid schema does not guarantee a wise action.

## Re-run on your Mac

```sh
python -m pytest -q
python -m relay.experiment \
  --run runs-v02/qwenvision-clean-v4 \
  --scenario fresh --fault clean \
  --hold 180 --settle 18 \
  --max-seconds 240 --max-steps 60 \
  --policy model --action-format json_schema \
  --endpoint "$RELAY_ENDPOINT" --model "$RELAY_MODEL"
```

Requalify the browser references before any formal experiment because the
code/source hash changed. Keep v3 and other historical evidence unchanged.

The JSON schema is deliberately permissive about action-dependent optional fields for serving-engine compatibility; local validation enforces the required fields. `strict=true` is explicit, while SGLang JSON-schema constrained generation is requested.

## Low-cost first-action probe (no browser actions)

From the v0.2.1 project directory, with your Modal environment variables set:

```sh
python -m scripts.probe_model_action \
  --from-run /path/to/runs-v02/qwenvision-clean-v3 \
  --endpoint "$RELAY_ENDPOINT" --model "$RELAY_MODEL"
```

The probe sends the previously captured first multimodal observation and verifies
that a syntactically and semantically valid browser action is returned. It does
not execute the action or modify any reservation. If the endpoint does not
support the JSON schema mode, try `--action-format json_object` and use
that same explicit option for any exploratory episode.


## v0.2.2 correction (live evidence from Modal)

The v0.2.1 live strict-schema probe generated a syntactically valid click with
seven non-null irrelevant fields and correctly raised `BrowserActionError` on
`dy`. The flat schema was insufficient: its nullable properties did not
enforce `null` for unused fields. The new protocol wraps one of six strict
action-specific JSON objects in `command` using nested `anyOf`, removing
conditional optional fields. The parser retains strict validation, and the
probe updates the source run's older system prompt before replaying it.
Live SGLang support for nested `anyOf` must be verified by a new probe; local
unit tests do not demonstrate live constrained generation.
