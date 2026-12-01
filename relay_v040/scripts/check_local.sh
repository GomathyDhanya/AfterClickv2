#!/usr/bin/env bash
set -euo pipefail
# Isolate integrations so each batch does not accumulate long-lived Uvicorn
# subprocesses. Each case still uses a real HTTP server and fresh SQLite DB.
python -m pytest -q \
  tests/test_actions.py tests/test_diversity.py tests/test_inference_health.py \
  tests/test_interaction_guard.py tests/test_matched.py tests/test_neutral_prompt.py \
  tests/test_tool_driver.py tests/test_tool_protocol.py tests/test_reminder_reference.py
for case in \
  test_immediate_vs_delayed_morning_payment_control \
  test_reminder_cancel_clean \
  test_reminder_delayed_cancellation_and_idempotency \
  test_reminder_error_occurs_after_committed_request \
  test_reminder_can_send_if_cancellation_processing_outlasts_dispatch \
  test_reminder_untouched_dispatch_creates_external_effect; do
  python -m pytest -q "tests/test_transactions.py::$case"
done
python -m pytest -q tests/test_transactions.py -k 'not reminder and not immediate_vs_delayed'
