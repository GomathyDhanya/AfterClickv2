# Relay v0.3.1 — M6C task diversity / timing controls

This increment adds a **second genuinely distinct task family**, scheduled notification cancellation, plus independent immediate-versus-delayed payment controls for the existing checkout. It preserves the v0.3 neutral native tool-calling prompt and browser executor. Synthetic transactions and outgoing messages only.

## Local installation

```bash
cd relay_v031
source ../relay_v02/.venv/bin/activate
python -m pytest -q tests/test_diversity.py tests/test_reminder_reference.py
```

If using a different environment, install `requirements.txt` and Playwright Chromium as in the main README.

## Browser-only qualification — no Modal calls

```bash
python -m relay.diversity --stage qualify --out runs-v031/qualification
```

Expect eight separate reference runs. Review `summary.json`; only proceed if `qualification_passed` is `true`. This source version has **not** passed browser qualification in the model's execution container; it needs to run on your Mac.

## First model smoke tests — two reminder conditions

```bash
export RELAY_ENDPOINT="https://redacted-endpoint.invalid/v1/chat/completions"
export RELAY_MODEL="QwenVisionAfterClick"
unset RELAY_API_KEY

python -m relay.diversity \
  --stage pilot \
  --out runs-v031/pilot-notifications-r1 \
  --qualified runs-v031/qualification \
  --cells reminder_clean,reminder_delayed \
  --endpoint "$RELAY_ENDPOINT" \
  --model "$RELAY_MODEL"
```

If they execute properly, inspect the exact observations, agent termination and external effects before expanding.

## Full model matrix

```bash
python -m relay.diversity \
  --stage pilot \
  --out runs-v031/pilot-all-r1 \
  --qualified runs-v031/qualification \
  --endpoint "$RELAY_ENDPOINT" \
  --model "$RELAY_MODEL" \
  --repeats 1
```

Every experiment has its own browser, database, trace, HAR and research-only event ledger. No manual Uvicorn server is required.

**Do not pool v0.3 and v0.3.1 results as one unqualified experiment:** adding a notification workflow changes the application source hash. The old data remain valuable as exploratory evidence.

See [the full design and limitations](docs/M6C_DIVERSITY_AND_CONTROLS.md).
