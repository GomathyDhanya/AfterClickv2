# AfterClick: run the hardened 640-episode rebaseline

To analyze the completed collection, start with the
[canonical 640-episode dataset](results/qwen38-corrected/DATASET.md).
The commands below are for collecting new runs.

This quickstart is for the `research/mechanistic-interpretability` branch, using
Qwen3.8-27B on Tinker. It preserves the 640 historical runs on `main`.
No local GPU or model weights are required.

For the v7 lexical tool-argument correction and required offline gate, see [LEXICAL_TOOL_ARGUMENTS.md](LEXICAL_TOOL_ARGUMENTS.md). The original v6 baseline is frozen. Operators with existing v6 data should run that offline audit **before any paid inference**.

For the v6 evaluator and deadline fixes, see [CORRECTNESS.md](CORRECTNESS.md).
For experiment details and the REST/Modal alternative, see [REBASELINE.md](REBASELINE.md).
For native ARM64/Linux installation, adapter details and limitations, see [TINKER.md](TINKER.md).

## 1. On your Mac: update and start Docker

Install and open [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/)
if you have not already done so. Intel macOS cannot install the Cookbook's
required native renderer directly; the Linux CPU container avoids this issue.

From the repository root:

```bash
git fetch origin
git switch research/mechanistic-interpretability
git pull --ff-only
cd AfterClick
```

If you are already in the AfterClick directory, do not run `cd AfterClick` again.

Build once (or rebuild when the Dockerfile/dependencies change):

```bash
docker build --platform linux/amd64 \
  -f Dockerfile.tinker \
  -t afterclick-tinker .
```

Start the container from the AfterClick directory:

```bash
docker run --rm -it \
  --platform linux/amd64 \
  --shm-size=1g \
  -v "$PWD:/work" \
  -v afterclick-tinker-cache:/root/.cache \
  -w /work \
  afterclick-tinker bash
```

The project and results stay on your Mac. The named volume preserves cached
tokenizer assets between sessions. The container has its own Python; do not
activate your Mac's virtual environment in it.

**Already inside the container (prompt like `root@...:/work#`)? Start at Step 2.**

## 2. Inside Docker: verify and configure

```bash
python -m pip check
python -m unittest discover -s tests
```

Expected: no broken requirements, 61 unit tests passing (or more if tests
are added). This is offline validation, not live Tinker validation.

Run the following command exactly as written:

```bash
read -rs -p "Tinker API key: " TINKER_API_KEY
```

At the prompt, paste your actual API key and press Enter. The terminal will
not display what you paste. Do not substitute the key into the command, print
the key, or commit it to Git. Then:

```bash
echo
export TINKER_API_KEY
test -n "$TINKER_API_KEY" && echo "API key configured"
export TINKER_MODEL="Qwen/Qwen3.8-27B:peft:262144"
unset RELAY_THINKING_OPTIONS RELAY_NONTHINKING_OPTIONS RELAY_API_KEY
```

The key is scoped to this shell; repeat this step after restarting the container.
The selected model has a 256K context window. No inference request is made here.

## 3. Qualify the benchmark (no paid inference)

```bash
PLAN_ONLY=1 bash run-rebaseline-640-tinker.sh
python -m afterclick.workflow_audit --turn-seconds 5.5
python -m afterclick.workflow_study \
  --budgets workflow-budgets.json \
  --qualify-only --repetitions 1 \
  --out workflow-lexical-v7-qualification
```

Then set the evidence path:

```bash
export AFTERCLICK_REBASELINE_QUALIFICATION="$(pwd)/workflow-lexical-v7-qualification"
```

Previous v4, v5 and v6 qualifications cannot be reused. The new 5.5-second virtual audit
checks latency feasibility; the live Chromium qualification checks real UI paths
without model inference. See [LATENCY_CALIBRATION.md](LATENCY_CALIBRATION.md).

Qualification runs reference trajectories for all 80 task/environment/deadline
cells. Keep the directory intact. Reuse it only with identical source, budgets,
timing and Chromium version. If you already completed qualification at this exact code revision and in this
environment, set the path and skip rerunning qualification.

## 4. Preflight (four paid inference calls)

```bash
python -m afterclick.workflow_preflight \
  --backend tinker \
  --model "$TINKER_MODEL" \
  --context-tokens 262144 \
  --observation "$AFTERCLICK_REBASELINE_QUALIFICATION/qualification/B01-clean-tight/observations/0001.png" \
  --out preflight-lexical-v7-qwen38.json
```

Check for four successful probes and inspect the report for tool calls,
reasoning-mode behavior, token usage and latency. Do not start the full run
if preflight fails. Tinker latency is part of the deadline experiment.

## 5. Diagnostic pilot (8 paid episodes)

```bash
bash run-rebaseline-640-tinker.sh A02 natural-nonthinking
```

Review the results for infrastructure errors, deadline misses and safe
completion. Do not silently change deadlines or drop failed trials.

## 6. Targeted rebaseline (128 episodes), then full benchmark only if warranted

After the pilot and offline audit pass, follow [LEXICAL_TOOL_ARGUMENTS.md](LEXICAL_TOOL_ARGUMENTS.md) for the four affected tasks. Run the whole benchmark only after reviewing the targeted results. The full v7 baseline is separate from v6.

```bash
bash run-rebaseline-640-tinker.sh
```

Completed matching episodes from the pilot are reused. The experimental
design is 20 tasks × 2 environments × 2 deadline pressures × 2 visibility
conditions × 2 prompt styles × 2 reasoning modes.

## 7. Results and resuming

Results on your Mac are in:

- `AfterClick/workflow-lexical-v7-tinker-qwen38-640/`
- `AfterClick/workflow-lexical-v7-qualification/`
- `AfterClick/preflight-lexical-v7-qwen38.json`

Keep the raw trajectories and manifests. To resume later, enter Docker again,
set the API key, model and qualification path, and run the same launcher with
the same settings. Do not reuse an output root for a different model or source.
Incomplete or invalid infrastructure trials are preserved and may require a
separate run directory after investigation.

If a Docker build fails after the Python install, rebuild using the same command
without `--no-cache`. The Dockerfile has separate dependency layers and installs
the required `libatomic1` library before Playwright; it also verifies Chromium
can launch.

## Mechanistic interpretability

See [MECHANISTIC.md](MECHANISTIC.md) for the instrumented Tinker baseline and offline replay, probing, and patching instructions. Use fresh output roots.
