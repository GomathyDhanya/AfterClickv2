#!/usr/bin/env bash
# V1 baseline: fresh paired hidden/countdown experiment (640 model episodes).
# Usage: bash run-rebaseline-640-27b.sh [task] [configuration]
# PLAN_ONLY=1 prints the randomized plans without starting Chromium or an endpoint.
set -euo pipefail
cd "$(dirname "$0")"

tasks=(O03 B01 A01 A03 M02 B02 B03 B04
       R01 R02 R03 R04 O01 O02 O04
       A02 A04 M01 M03 M04)
configs=(natural-nonthinking natural-thinking guided-nonthinking guided-thinking)
root="${AFTERCLICK_REBASELINE_ROOT:-workflow-lexical-v7-rest-640}"
if [[ $# -gt 2 ]]; then
  echo "Usage: bash run-rebaseline-640-27b.sh [task] [configuration]" >&2; exit 2
fi
if [[ -n "${1:-}" && " ${tasks[*]} " != *" $1 "* ]]; then
  echo "Unknown task: $1" >&2; exit 2
fi
if [[ -n "${2:-}" && " ${configs[*]} " != *" $2 "* ]]; then
  echo "Unknown configuration: $2" >&2; exit 2
fi
extra=()
if [[ "${PLAN_ONLY:-0}" == 1 ]]; then
  extra+=(--plan)
else
  if [[ "${RELAY_BACKEND:-rest}" != tinker ]]; then
    : "${RELAY_ENDPOINT:?Set RELAY_ENDPOINT to the model chat completions URL}"
  fi
  : "${RELAY_MODEL:?Set RELAY_MODEL to the deployed model name}"
  if [[ -n "${AFTERCLICK_REBASELINE_QUALIFICATION:-}" ]]; then
    extra+=(--reuse-qualification "$AFTERCLICK_REBASELINE_QUALIFICATION")
    echo "Using qualification from the same hardened source; historical certificates are rejected."
  else
    echo "Fresh qualification required for the hardened simulator; old certificates are not reused."
  fi
fi
# Do not write into any published evidence or historical run directory.
python - "$root" <<'PY'
import os,sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
base = Path.cwd().resolve()
protected = [base / p for p in (
    "evidence-27b", "videos-27b", "support-27b", "countdown-package",
    "workflow-final-27b", "workflow-visible-27b", "workflow-countdown-27b",
    "workflow-study-calibrated", "workflow-baseline-v1-640",
    "workflow-rebaseline-640", "workflow-rebaseline-qualification",
    "workflow-rebaseline-task-guided-640", "workflow-rebaseline-tinker-qwen38-640",
    "workflow-rebaseline-tinker-qualification",
    "workflow-mechanistic-corrected-tinker-qwen38-640", "workflow-mechanistic-corrected-rest-640", "workflow-mechanistic-corrected-qualification",
    "workflow-mechanistic-calibrated-tinker-qwen38-640", "workflow-mechanistic-calibrated-rest-640", "workflow-mechanistic-calibrated-qualification",
    "workflow-mechanistic-tinker-qwen38-640", "workflow-mechanistic-rest-640", "workflow-mechanistic-qualification", "workflow-rebaseline-procedural-640", "workflow-rebaseline-task-guided-qualification",
)]
if os.getenv("AFTERCLICK_REBASELINE_QUALIFICATION"):
    protected.append(Path(os.environ["AFTERCLICK_REBASELINE_QUALIFICATION"]).resolve())
if any(root == p or p in root.parents or root in p.parents for p in protected):
    raise SystemExit(f"Refusing to write into historical evidence: {root}")
PY

if [[ "${PLAN_ONLY:-0}" != 1 ]]; then
  python -m afterclick.workflow_audit --turn-seconds 5.5
fi

for i in "${!tasks[@]}"; do
  task="${tasks[$i]}"
  if [[ -n "${1:-}" && "$task" != "$1" ]]; then continue; fi
  for offset in 0 1 2 3; do
    config="${configs[$(((i+offset)%4))]}"
    if [[ -n "${2:-}" && "$config" != "$2" ]]; then continue; fi
    style="${config%-*}"
    mode="${config#*-}"
    if [[ "$mode" == thinking ]]; then flags=(--thinking)
    else flags=(--reasoning-effort none); fi
    echo "===== $task | $config | hidden + countdown ====="
    python -m afterclick.workflow_study \
      --budgets workflow-budgets.json \
      --case "$task" --prompt-style "$style" "${flags[@]}" \
      --budget-visibility both --temperature 0 --max-tokens 4096 \
      --repetitions 1 --seed "$((741+i))" \
      --out "$root/$task/$config" "${extra[@]}"
  done
done


