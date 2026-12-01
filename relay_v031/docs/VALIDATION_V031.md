# Relay v0.3.1 validation snapshot

## Completed in this container

- Python source compilation completed for `relay/`, `scripts/`, and `tests/`.
- Front-end JavaScript syntax check passed with Node 22 (`node --check`).
- **49 fast tests passed**, covering action parsing, native tools, model-driver request construction, preflight, neutral prompts, batch plans, and reminder reference action ordering.
- **13 original booking backend integration tests passed** as a group, with six new cases excluded.
- **6 new backend integration tests passed individually**, including immediate-versus-delayed morning settlement; immediate cancellation; queued cancellation and idempotency; post-commit HTTP 503; cancellation losing to actual dispatch; and uncancelled reminder being recorded as externally sent.
- Total: **68 test cases verified across independent runs**; the unified all-at-once suite was not established as passing here. This environment occasionally stalls when many Uvicorn test subprocesses are executed consecutively in a single shell sequence. Individual relevant tests were rerun and passed. Do not misrepresent this as a successful single full-suite execution.
- `relay.diversity --stage qualify --dry-run` and selected pilot dry-run succeeded.

## Not completed

- Browser-only reference qualification against real Chromium, to be run on the user's Mac.
- Live Modal model tests for the new task family, to run only after reference qualification.
- Human-subject usability study. None is planned; do not claim human feasibility.
- Confirmatory statistical analysis or external validation of realistic timing distributions.

## Research caveats

The reminder dispatch clock is accelerated (default 90 seconds); this is a laboratory workload, not a claim that real event reminders usually send on that horizon. The experiment should report this explicitly and calibrate time windows to actual browser-agent latency. Backend tests of an impossible cancellation race validate accounting only; the impossible race is not included among model tasks.
