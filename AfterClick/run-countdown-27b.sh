#!/usr/bin/env bash
# Collect paired hidden/countdown cells in a separate, resumable study root.
set -euo pipefail

tasks=(O03 B01 A01 A03 M02 B02 B03 B04
       R01 R02 R03 R04 O01 O02 O04
       A02 A04 M01 M03 M04)
configs=(natural-nonthinking natural-thinking guided-nonthinking guided-thinking)
root="${AFTERCLICK_COUNTDOWN_ROOT:-workflow-countdown-27b}"
qualification="${AFTERCLICK_QUALIFICATION_ROOT:-workflow-study-calibrated}"
extra=()
if [[ "${PLAN_ONLY:-0}" == 1 ]]; then extra+=(--plan); fi
cd "$(dirname "$0")"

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
      --reuse-qualification "$qualification" \
      --case "$task" --prompt-style "$style" "${flags[@]}" \
      --budget-visibility both --temperature 0 --max-tokens 4096 \
      --repetitions 1 --seed "$((741+i+100*offset))" \
      --out "$root/$task/$config" "${extra[@]}"
  done
done
