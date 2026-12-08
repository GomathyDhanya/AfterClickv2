#!/usr/bin/env bash
# Native Qwen3.8-27B Tinker baseline; same 640 planned cells as the REST run.
set -euo pipefail
cd "$(dirname "$0")"
export RELAY_BACKEND=tinker
export RELAY_MODEL="${TINKER_MODEL:-Qwen/Qwen3.8-27B:peft:262144}"
export RELAY_ENDPOINT=tinker-sdk
unset RELAY_THINKING_OPTIONS RELAY_NONTHINKING_OPTIONS RELAY_API_KEY
export RELAY_SERVING_STACK="Tinker native SamplingClient"
export RELAY_PRECISION="provider-managed/unknown"
export RELAY_MODEL_REVISION="${TINKER_MODEL_REVISION:-provider-managed/unknown}"
export AFTERCLICK_REBASELINE_ROOT="${AFTERCLICK_REBASELINE_ROOT:-workflow-mechanistic-calibrated-tinker-qwen38-640}"
if [[ "${PLAN_ONLY:-0}" != 1 ]]; then
  : "${TINKER_API_KEY:?Set TINKER_API_KEY in your environment}"
fi
exec bash run-rebaseline-640-27b.sh "$@"
