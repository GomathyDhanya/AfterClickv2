# Rebaseline on Tinker: Qwen3.8-27B

This branch supports **native** Tinker SamplingClient inference (not Tinker's
OpenAI-compatible HTTP API, which does not accept Qwen screenshots). Install
on a local CPU machine; the Chromium simulator still runs locally. Tinker
hosts the weights; only tokenizer and image-processing assets are downloaded.
The historical main branch and one-tool-per-turn evaluator are unchanged.
See [LEXICAL_TOOL_ARGUMENTS.md](LEXICAL_TOOL_ARGUMENTS.md) for the v7 schema-aware lexical correction and prerequisite offline audit. v6 evidence remains frozen.
The v6 mechanism branch retains the shared latency-calibrated budgets and
corrects evaluator and cutoff errors; see [CORRECTNESS.md](CORRECTNESS.md).

## 1. Install and configure

### Platform check (especially Intel Macs)

The native SDK is available for macOS x86-64, but the Cookbook's required
`tml-renderers` package currently has Linux x86-64, Linux ARM64 and macOS
ARM64 wheels, not macOS x86-64. Changing Python versions or loosening the
Cookbook bound does not fix this. On macOS, check the actual hardware and
Python architecture:

```sh
uname -m
sysctl -n hw.optional.arm64 2>/dev/null || true
python -c 'import platform; print(platform.machine())'
```

If the hardware is Apple Silicon but Python reports x86_64, use a native
ARM64 Python 3.12 environment (not a Rosetta terminal). If the Mac is Intel,
use the Linux container below; do not force-install missing dependencies.

### Native installation (supported platforms)

From the repository root:

```sh
git switch research/mechanistic-interpretability
git pull --ff-only
cd AfterClick
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-tinker.txt
python -m playwright install chromium
python -m unittest discover -s tests
```

### Intel macOS: Linux CPU container

Install and start Docker Desktop (or a compatible Linux Docker engine).
From the repository root, after pulling the branch:

```sh
cd AfterClick
docker build --platform linux/amd64 -f Dockerfile.tinker -t afterclick-tinker .
docker run --rm -it --platform linux/amd64 --shm-size=1g \
  -v "$PWD:/work" \
  -v afterclick-tinker-cache:/root/.cache \
  -w /work afterclick-tinker bash
```

Run all the remaining commands in the container shell, including browser
qualification, preflight, pilot and full collection. The host-mounted project
keeps results on your Mac when the container exits. The named cache volume
retains downloaded tokenizer and processor assets. The image contains CPU
PyTorch, not CUDA or local model weights. Use the same container for
qualification and model runs: the Chromium version and host platform affect
timing, so do not reuse certificates from a different browser environment.
Container build/download and SDK preflight must be validated locally;
the container does not change any experiment deadlines.

### API configuration (both platforms)

For the complete copy-and-paste Docker quickstart, see [README.md](README.md).

Python 3.11+ is required by the Cookbook; Python 3.12 is recommended. Obtain
a key from your Tinker account. In the shell, set it without putting it into
a script or committing it (bash example):

```sh
read -rs -p 'Tinker API key: ' TINKER_API_KEY; echo
export TINKER_API_KEY
unset RELAY_THINKING_OPTIONS RELAY_NONTHINKING_OPTIONS RELAY_API_KEY
export TINKER_MODEL='Qwen/Qwen3.8-27B:peft:262144'
```

Run the `read` command exactly as written. Paste the actual key only at the
hidden terminal prompt, then press Enter. Verify it is set without printing it:
`test -n "$TINKER_API_KEY" && echo "API key configured"`.

This selects the 256K context model, with the same published sampling rates
as the 64K version. Exact SDK/Cookbook/Transformers versions are recorded in
collection manifests. Record `pip freeze` alongside your results if desired.
Do not change packages or model settings while resuming a collection.

## 2. Plan and qualify without paying for inference

```sh
PLAN_ONLY=1 bash run-rebaseline-640-tinker.sh
python -m afterclick.workflow_audit --turn-seconds 5.5
python -m afterclick.workflow_study \
  --budgets workflow-budgets.json --qualify-only --repetitions 1 \
  --out workflow-lexical-v7-qualification
export AFTERCLICK_REBASELINE_QUALIFICATION="$(pwd)/workflow-lexical-v7-qualification"
```

The plan enumerates 640 episodes. Qualification runs reference browser
trajectories for all 80 task/friction/deadline combinations, not the model.
The source fingerprint has changed; the previous v4/v5 qualification
certificates cannot be reused. These new certificates can be reused for all
native Tinker and REST modes from this source.

## 3. Four paid preflight requests

```sh
python -m afterclick.workflow_preflight --backend tinker \
  --model "$TINKER_MODEL" --context-tokens 262144 \
  --observation "$AFTERCLICK_REBASELINE_QUALIFICATION/qualification/B01-clean-tight/observations/0001.png" \
  --out preflight-lexical-v7-qwen38.json
```

The four calls probe both reasoning modes and zero/eight retained turns.
They check a real PNG, image presence in the SDK prompt, one exact named tool
call, token accounting, context length, and elapsed time. Non-thinking must
not emit reasoning; thinking probes record whether reasoning was observed.
The selected renderer is logged, but successful preflight alone does not
establish model quality or that the screenshot was actually used in the
decision. A preflight error must be investigated before collection.

## 4. Pilot and run all 640 episodes

```sh
# One task, all 32 factorial cells.
bash run-rebaseline-640-tinker.sh B01

# Same output root/settings: skips completed matching trials.
bash run-rebaseline-640-tinker.sh
```

Default output: `workflow-lexical-v7-tinker-qwen38-640`. The original REST
launcher is still supported. Do not reuse a model-run root for a different
model, SDK version, reasoning policy, or source. Invalid and partial episodes
are preserved; inspect the error and use a separate root if necessary rather
than silently replacing trial evidence.

## Native adapter details and limitations

- Thinking: `qwen3_8_xhigh_reasoning` (Qwen default); non-thinking:
  `qwen3_8_disable_thinking`. The rendering policy is versioned and logged.
- Qwen's renderer inserts tool declarations and translates XML tool calls
  into the exact existing response envelope. The existing strict action
  parser validates every call. Malformed or length-truncated responses cannot
  execute any browser operation. Tool-call IDs are generated if Qwen's
  native format lacks an ID.
- Current user text and screenshot, prior eight text/action/result cycles,
  and hidden/countdown rules remain as before. Sampled reasoning is logged
  separately and is not replayed into history, consistent with REST history.
  Qwen3.8's default renderer consequently sees empty historical think blocks.
- SDK ModelInput.length (including image context tokens) and sampled token
  length populate usage and the cumulative token-budget gate. This is model
  context accounting, not an invoice; exact billed cached or reasoning-token
  breakdowns are not available from these counts. Sampled token IDs are logged.
- Client creation/tokenizer loading occur before agent deadlines. Native
  prompt rendering and remote sampling count against the existing wall clock.
  Tinker is throughput-oriented; queue delays can make the tight cells
  impractical. Do not silently change deadlines for Tinker. Inspect pilot
  request latencies and failure categories, and if needed separately version
  a common calibration for both providers.
- A timed-out sampling future is not retried by the harness or used to execute
  a late action. The remote job may still complete and be billed, so recorded
  episode usage may undercount cost on timeouts. Do not repeatedly re-submit
  timed-out requests.
- Provider checkpoint revision and precision are not assumed. If the operator
  has verified checkpoint metadata, set TINKER_MODEL_REVISION; otherwise
  provenance records provider-managed/unknown. The adapter currently supports
  base Qwen3.8-27B 64K and 256K model IDs only, not custom sampler checkpoints.

Native SDK and model references:
- https://tinker-docs.thinkingmachines.ai/tinker/quickstart/
- https://tinker-docs.thinkingmachines.ai/cookbook/api-reference/renderers/get_renderer/
- https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/
