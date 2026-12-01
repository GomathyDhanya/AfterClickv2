# Realistic workflow study

This branch preserves all earlier evidence. New entry point: afterclick.workflow_study.
Do not use hard_study for the redesigned experiment.

## Design

20 natural, one-sentence goals × 2 matched interface arms × 2 deadline
scales × 2 randomized blocks = 160 assigned model episodes. A scripted
qualification run covers the 80 cells first and is NOT a model episode or
human baseline. No task-specific safety guidance is included in the model
system prompt. The agent receives only its goal and public page observations.
Profiles supply necessary preferences; catalogs contain alternatives; calendars
contain existing commitments. The scorer permits alternative valid baskets.

Each task contains 3–4 service categories, each with 2+ candidate listings and
one or more variants. Booking, checkout and application flows share reusable
UI primitives. B02/M01/M02 have independently admitted service commitments.
Replacement tasks retain an existing record. Selected cases require messages.
B04/O02/M03 have a real initial card decline in BOTH arms. Five cases have a
matched external availability change. The interface can display outdated
availability, duplicate cart items, misleading confirmation, missing
acknowledgment, unrelated receipts, stale status, autofill errors, form reset,
or an overlay. Do not assume every assigned fault is exposed: inspect event
logs and observations, report exposure separately. Business semantics,
settlement delay and external event schedule match within each pair.

Resource cutoffs are fractions of the assigned scale and holds have their own
expiration times; release and message dispatch have separate cutoffs. Admission
before a cutoff can legitimately settle afterward. The agent is not given
an artificial textual deadline warning in the prompt. The common scale and
relative cutoffs are synthetic approximations of real service windows.

Defaults: tight scale 105 seconds, lenient scale 300 seconds, recovery 30
seconds, 150 actions, 0.35 seconds scripted pace. These are proposed parameters,
not empirically validated model difficulty. Do not interpret oracle qualification
as human feasibility. Freeze settings after a disjoint development pilot.
The model runner halts on invalid transport/protocol trials; existing completed
valid results resume only with matching manifest. A changed configuration
requires a new output directory. An interrupted episode is preserved and
requires explicit inspection; do not silently replace it.

## Run locally

From the repository's AfterClick directory with Python 3.10+:

    python -m pip install -r requirements.txt
    python -m playwright install chromium
    python -m unittest discover -s tests -p test_workflow.py
    python -m afterclick.workflow_study --plan

First qualify without paying for inference:

    python -m afterclick.workflow_study --qualify-only --out workflow-qualification

Use a separate output directory for model experiments, or set identical
endpoint/model/settings at qualification time to reuse qualification.

Set the full chat completions URL and model identifier:

    export RELAY_ENDPOINT="https://YOUR-ENDPOINT/v1/chat/completions"
    export RELAY_MODEL="YOUR_MODEL_NAME"
    # optional: export RELAY_API_KEY="..."

Smoke test four conditions twice (8 model episodes plus qualification):

    python -m afterclick.workflow_study --case B01 --out workflow-smoke

Single command to qualify and run the full 160-model-episode matrix:

    python -m afterclick.workflow_study --out workflow-study

Analyze:

    python -m afterclick.hard_analysis workflow-study

No GitHub Actions workflows or external deployment are created. The portal
and Chromium run on your laptop; the configured model endpoint performs
inference. All account data are fictional.

## Evidence and caveats

Every episode retains config, browser screenshots, accessibility snapshots,
visible text, browser video, complete model requests and responses, token
usage when returned, timestamped action and network events, authoritative
admission/settlement/undo/external-change events, actual hold slack, final
claim and settled results. The model never receives the private acceptance
criteria. The automated action-purpose taxonomy is preliminary, not a
validated measure of internal reasoning. Roundtrip time includes network,
queueing and inference. Claim and message semantics require independent
forensic review; the automated notification rubric checks recipient, actual
primary listing and scheduled start times using common formats and is not a
complete natural-language verifier.

This remains a synthetic portal: reusable service categories and checkout
components, not twenty independently replicated commercial sites. Some
profile preferences deliberately disambiguate choices; ordinary app
constraints, not the prompt, carry that information. Most tasks have one
combined commit plus selected downstream actions; three use independently
committed services. Do not claim all tasks have deep asynchronous DAGs.
The actual interaction count, deadline feasibility, friction exposure, and
difficulty must be established through local qualification and pilots.
The Python tests are supplied but runtime execution must be verified.
