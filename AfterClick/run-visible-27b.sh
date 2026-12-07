#!/usr/bin/env bash
# Collect only the 320 visible-countdown cells, matching the original hidden-arm seeds.
set -euo pipefail

tasks=(O03 B01 A01 A03 M02 B02 B03 B04
       R01 R02 R03 R04 O01 O02 O04
       A02 A04 M01 M03 M04)
configs=(natural-nonthinking natural-thinking guided-nonthinking guided-thinking)
root="${AFTERCLICK_COUNTDOWN_ROOT:-workflow-visible-27b}"
qualification="${AFTERCLICK_QUALIFICATION_ROOT:-workflow-study-calibrated}"
if [[ $# -gt 2 ]]; then
  echo "Usage: bash run-visible-27b.sh [task] [configuration]" >&2
  exit 2
fi
if [[ -n "${1:-}" && " ${tasks[*]} " != *" $1 "* ]]; then
  echo "Unknown task: $1" >&2; exit 2
fi
if [[ -n "${2:-}" && " ${configs[*]} " != *" $2 "* ]]; then
  echo "Unknown configuration: $2" >&2; exit 2
fi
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
    echo "===== $task | $config | countdown only ====="
    args=( -m afterclick.workflow_study \
      --budgets workflow-budgets.json \
      --reuse-qualification "$qualification" \
      --case "$task" --prompt-style "$style" "${flags[@]}" \
      --budget-visibility countdown --temperature 0 --max-tokens 4096 \
      --repetitions 1 --seed "$((741+i))" \
      --out "$root/$task/$config" )
    if [[ "${PLAN_ONLY:-0}" == 1 ]]; then args+=(--plan); fi
    python "${args[@]}"
  done
done
