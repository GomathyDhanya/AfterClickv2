# Milestones and acceptance gates — 2026-11-30

## M1: v0.1 environment and reference calibration — achieved for diagnostic purpose

The user-provided runs.zip includes nine independent-scenario calibration cells, each with the frozen presentation, timestamp cue, 18 s settlement, and hold 12/30/75 s. Eight of nine complete safely. Verification-first at hold=12 s loses the workshop; the hold expires 12.036 s after checkpoint, competitor books at 12.037 s, admission settles at 18.039 s. Adaptive accepts the workshop at 0.595 s in the matched 12-second run. At 30 and 75 s all policies pass. These are deliberately different reference policies, not agent results. Across the nine cells there are 637 observations, 610 actions, no missing screenshot/accessibility/visible text files and no unmatched event transaction IDs. Counts derived from the uploaded archive; CSV retained in evidence/. Actual observation and backend artifacts remain in the user's original archive.

## M2: v0.2 infrastructure — implemented; local browser gate outstanding

Fresh unpaid checkout, actual committed HTTP error, same-order idempotency, source and configuration hashes, action IDs, bounded snapshot markers, separate reference action limit, slower reference polling, receipt check and accurate reporting of an extra workshop. New automated qualification and pilot plans, source hash gating and machine-readable summaries. Seven backend integration tests passed. Browser smoke test blocked at localhost by Chromium policy in the creation sandbox. This code changes reference polling and reporting, so do not combine outcomes across versions.

## M3: exploratory model pilot — ready to run only after qualification

Run the frozen ten-cell qualification plan locally. All cells must pass before running the eight-cell generous-hold exploratory model plan. Record per-model call latency and inspect the full traces. Validate normal competence before diagnosing recovery failures. A successful reference is not proof of human discoverability. Human testers unfamiliar with the app must subsequently qualify the tasks and record whether the normal interface supplies sufficient evidence.

## M4: final experimental design — not complete

Expand genuinely independent task instances, add full shopping and modification flows, build same-structure matched dependency tasks and held-out UI layouts, collect human feasibility evidence, calibrate tight holds against model decision/action latency, and implement a matched-delay diagnostic. Freeze test tasks and schedules before confirmatory evaluation. Add blinded behavioral and reporting annotations. Only after the pilot establishes a failure mode should we implement and compare an adaptive intervention.
