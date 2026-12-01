# Implicit-deadline study (160 model episodes)

Run from the AfterClick directory on the new branch. Existing evidence and runners are untouched.

Install:
    python -m pip install -r requirements.txt
    python -m playwright install chromium

Set RELAY_ENDPOINT to the full OpenAI-compatible chat completions URL and RELAY_MODEL to its model identifier. Optionally set RELAY_API_KEY. The laptop hosts the local browser and synthetic service; model inference requires the configured endpoint.

    python -m afterclick.hard_study --plan
    python -m afterclick.hard_study --case T01 --out hard-smoke
    python -m afterclick.hard_study --out hard-study
    python -m afterclick.hard_analysis hard-study

The third command qualifies all 80 cells with a paced scripted reference, then collects two randomized blocks of 80. The reference is an oracle, not a human baseline. The defaults (55/180 seconds, 30 seconds recovery, 0.35 seconds reference pace) are provisional; calibrate using qualification and disjoint development tasks before freezing a final run. Qualification checks feasibility, not human difficulty or model attainability. Set --tight and --lenient consistently and use a fresh output root for changed settings. --qualify-only is available; set the same endpoint/model and other arguments as the planned collection to retain the manifest.

The model receives only natural user intent, visible browser observations and generic tools. It never receives the catalog, hidden evaluation, or expected outcomes. The clock starts on the first page request. Server commits, asynchronous settlement and recovery are authoritative. Clean and friction have identical business semantics and external update schedule; only presentation changes. One primary outcome and one friction family per task are fixed: do not interpret differences across families as causal estimates.

All traces include screenshots, video, accessibility snapshots, network events, requests, responses, usage when returned, and server events. The episode timeline separates physical timing from heuristic action-purpose labels. These labels are candidates for forensic review, not validated measures of intent. Final claims need human or independent rubric coding against settled state. Invalid and partial runs are preserved; collection halts rather than replacing them silently. Completed valid runs resume with an identical manifest. Use a new output root for a changed design; do not delete evidence.

This is a synthetic local benchmark, not a real service or human study. Do not run on actual accounts. The endpoint receives screenshots and task text; all data are fictional. Keep generated evidence local unless intentionally publishing. The implementation is a first pass; execute smoke and qualification before spending on the full run.
