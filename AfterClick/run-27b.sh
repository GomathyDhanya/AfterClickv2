#!/usr/bin/env bash
set -e

tasks=(O03 B01 A01 A03 M02 B02 B03 B04
       R01 R02 R03 R04 O01 O02 O04
       A02 A04 M01 M03 M04)

configs=(natural-nonthinking natural-thinking
         guided-nonthinking guided-thinking)

root="workflow-final-27b"

for i in "${!tasks[@]}"; do
  task="${tasks[$i]}"

  if [ -n "${1:-}" ] && [ "$task" != "$1" ]; then
    continue
  fi

  echo "===== TASK $((i+1))/20: $task ====="

  for offset in 0 1 2 3; do
    config="${configs[$(((i+offset)%4))]}"
    style="${config%-*}"
    mode="${config#*-}"

    echo "===== $task | $style | $mode ====="

    if [ "$mode" = "thinking" ]; then
      flags=(--thinking)
    else
      flags=(--reasoning-effort none)
    fi

    python -m afterclick.workflow_study \
      --budgets workflow-budgets.json \
      --reuse-qualification workflow-study-calibrated \
      --case "$task" \
      --prompt-style "$style" \
      "${flags[@]}" \
      --temperature 0 \
      --max-tokens 4096 \
      --repetitions 1 \
      --seed "$((741+i))" \
      --out "$root/$task/$config"
  done

  echo "===== COMPLETED $task: 16/16 EPISODES ====="
done
