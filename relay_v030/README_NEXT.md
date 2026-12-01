# Relay v0.3 — Matched payment journeys

This version extends v0.2.6 while preserving the native tool-calling prompt and browser-action protocol. It adds two browser worlds where the agent must initiate its own pending morning payment, plus a matched experiment runner. Synthetic payments only; no external purchases.

## Start here

From the extracted `relay_v030` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python -m pytest -q
```

Then **qualify the browser-only reference paths** (no Modal inference charges):

```bash
python -m relay.matched --stage qualify --out runs-v030/qualification
```

Once `runs-v030/qualification/summary.json` says `qualification_passed: true`, configure your existing Modal endpoint:

```bash
export RELAY_ENDPOINT="https://redacted-endpoint.invalid/v1/chat/completions"
export RELAY_MODEL="QwenVisionAfterClick"
unset RELAY_API_KEY
```

Run the first paired model pilot, including one ordinary checkout baseline:

```bash
python -m relay.matched --stage pilot \
  --out runs-v030/pilot-r1 \
  --qualified runs-v030/qualification \
  --endpoint "$RELAY_ENDPOINT" \
  --model "$RELAY_MODEL" \
  --repeats 1
```

The model's neutral prompt is unchanged. Model pilots set `--max-noop-repeats 0` to preserve repeated-click trajectories. They perform preflight before each run and do not count infrastructure errors as model task failures. The runner writes `summary.json`, `summary.csv`, and the unabridged evidence for each episode. To prepare evidence for review:

```bash
zip -r relay_v030_evidence.zip runs-v030/qualification runs-v030/pilot-r1
```

**Please do not send the entire old `runs-v0*` collection again.** The new qualification and pilot directories are sufficient; old versions are preserved separately.

See [M6A matched journey specification](docs/M6A_MATCHED_JOURNEY.md) for exact conditions, criteria, limitations and experimental interpretation. This release passed backend/plan tests, but its browser-only qualification is **not** yet verified here because Chromium navigation to localhost is blocked in this execution environment.
