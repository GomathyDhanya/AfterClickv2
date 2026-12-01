# AfterClick v2

AfterClick studies how a browser agent verifies uncertain actions, responds to web friction, and handles bookings with deadlines or prerequisites. The experiments use a synthetic conference portal.

| Material | Location |
|---|---|
| Portal, browser harness and experiment runner | [AfterClick/](AfterClick/README.md) |
| Controlled study with 552 scored runs | [Results](AfterClick/study-2026-12-01/RESULTS.md), [trial manifest](AfterClick/study-2026-12-01/trial_manifest.csv), [decision log index](AfterClick/study-2026-12-01/decisions.csv) |
| Original releases and 84 archived runs | [Longitudinal report](AfterClick/LONGITUDINAL.md), [historical trial index](AfterClick/evidence/history/index.csv), [archive parts](AfterClick/evidence/archive-parts/manifest.json) |
| Forensic analysis and cost by action | [Failure forensics](AfterClick/analysis/three_questions/FAILURE_FORENSICS.md), [time and tokens](AfterClick/analysis/three_questions/TIME_AND_TOKENS.md), [combined audit](AfterClick/analysis/three_questions/RQ1_RQ2_AUDIT.md) |
| Selected clean-versus-perturbed cases | [Paired casebook](AfterClick/analysis/three_questions/PAIRED_CASE_STUDY.md) |

The archived denominator includes 41 model-configured trials and 43 browser references. The controlled dataset also preserves five unscored calibration trials and the reference qualification runs. Each controlled trial keeps browser screenshots and accessibility text alongside its action trace and result.

## Restore original run evidence

The original evidence archive is stored in numbered parts. The utility checks each part and the combined archive before writing the reconstructed file. The optional flag also restores the original run directories used by the paired casebook and prompt audit.

```sh
python3 scripts/restore_original_evidence.py --expand-runs
```

The public copy masks deployment URLs, deployment identifiers and local home paths. Historical platform metadata and fixed collection settings are retained for interpretation. Use the current runner with a separately configured endpoint for new live trials.

## Run verification

From the repository root, install the dependencies and run the offline protocol and browser tests.

```sh
cd AfterClick
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/verify_dec01.py study-2026-12-01
```
