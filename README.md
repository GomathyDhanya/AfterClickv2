# AfterClick

AfterClick studies how browser agents execute and recover from multi-stage
transactions in Northstar, a controlled web application.

## Canonical Qwen3.8-27B baseline

[Download the merged 640-episode CSV](dataset/afterclick-qwen38-640.csv).

The mechanistic interpretability branch uses one 640-episode behavioral
dataset with 20 tasks and 32 configurations per task. The five binary factors
are request guidance, thinking mode, browser friction, deadline tightness, and
deadline visibility. The backend evaluator records 268 safe completions
(41.875%) across the 640 episodes.

After a tool-argument parsing correction, all 32 configurations were rerun
for each of A02, B03, M02, and M03. The 128 v7 reruns replace the original
episodes for those four tasks. The other 512 episodes come from v6. Each
factorial cell appears once, and all matched configurations within a task
share the same harness version. The pinned manifest records each episode's
version.

| Start here | Contents |
| --- | --- |
| [Pinned Hugging Face release](https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/tree/064b16ab13d71ecd012383fa3dae5b5c0df2f921) | The complete 640-episode archive, decision export, and provenance manifest |
| [Dataset and reproduction guide](AfterClick/results/qwen38-corrected/DATASET.md) | Rebuild the combined behavioral tables from the pinned export |
| [Behavioral report](AfterClick/results/qwen38-corrected/REPORT.md) | Paired results and trajectory examples |
| [Mechanistic follow-up](AfterClick/results/qwen38-corrected/mechanistic-followup-v1/README.md) | Offline diagnostics using the combined baseline |
| [Live recovery follow-up](AfterClick/results/qwen38-corrected/followup-v2/README.md) | Selected-state browser continuations |
| [Held-out verify-or-proceed experiment](AfterClick/results/qwen38-corrected/followup-v2/VERIFY_PROCEED.md) | Matched checkout states, activation controls, and browser outcomes |

For a new collection, see the [Tinker quickstart](AfterClick/README.md)
and [harness notes](AfterClick/REBASELINE.md).

## Historical Qwen3.5-27B V1 baseline

How often does a browser agent turn a user request into a safe, completed transaction? Qwen3.5-27B operated Northstar across 20 multistage tasks. Each task had 16 combinations of request guidance, reasoning mode, browser friction and deadline, with one run per combination. The backend recorded safe completion in 4 of 320 runs. One interrupted infrastructure attempt is archived separately.

**Read the [study poster](poster/AfterClick.pdf), edit the [PowerPoint](poster/AfterClick.pptx), or start with the [input dataset](dataset/README.md).**

**V1 baseline:** the [deadline visibility follow-up](#deadline-visibility-evidence) adds 320 countdown-visible episodes matched to the 320 historical hidden episodes (640 archived model episodes in total). The two historical cohorts were collected separately; use a fresh paired run for a controlled comparison if the serving stack has changed.

| Directory | Contents |
| --- | --- |
| [dataset](dataset/) | Exact requests, simulator cases and per-episode assignments. No model outputs. |
| [AfterClick/afterclick](AfterClick/afterclick/) | Frozen application, browser tools, workflow runner, calibration code and evaluator |
| [AfterClick](AfterClick/) | Collection shell script, frozen budgets, requirements and offline backend tests |
| [AfterClick/evidence-27b](AfterClick/evidence-27b/) | One lossless archive per task, each with 16 final model episodes, batch manifests and qualification provenance |
| [AfterClick/videos-27b](AfterClick/videos-27b/) | 320 original browser recordings, grouped by task and condition. WebM is already compressed. |
| [AfterClick/support-27b](AfterClick/support-27b/) | Canonical qualification recordings, calibration source records, tool checks and the interrupted O02 attempt |
| [analysis](analysis/) | Offline analysis programs, episode and action ledgers, condition comparisons and verification tables |
| [poster](poster/) | Editable 36 × 24 inch PowerPoint, print PDF and source |
| [tools](tools/) | Check, restore and export the study data |

### Inspect the evidence

Use a full Git clone to retain the historical runner required by the qualification fingerprint. All archives are standard Git files. To inspect one task without unpacking it, run `tar -tzf AfterClick/evidence-27b/B02.tar.gz` from the repository root. The archives retain original PNG, video, JSON and text bytes. The 80 scripted qualification cells are stored once across 20 support archives. The restore tool links each canonical file into its original batch locations, so treat the expanded evidence as read-only.

From the repository root, using Python 3.11+:

```sh
(cd AfterClick && shasum -a 256 -c SHA256SUMS VIDEO-SHA256SUMS)
python3 tools/restore.py
python3 tools/restore.py --verify-only
python3 tools/export_inputs.py
(cd AfterClick && python3 -m unittest discover -s tests -p test_workflow.py)
```

The restore checks each archive before writing and checks existing files for equality. Allow several GB for expanded evidence. To restore outside the checkout, pass `--dest /path/to/empty-directory`. The offline analysis expects evidence under `AfterClick/` alongside the frozen source and budgets.

### Deadline visibility evidence

The two cohorts use the same task, configuration, repetition and cell layout. Each task archive retains the model episode configs, results, timing, browser traces and observations. Each video directory mirrors its cohort's episode paths. Countdown configs and input rows also record `budget_visibility`.

| Cohort | Episodes | Evidence | Original recordings | Episode inputs |
| --- | ---: | --- | --- | --- |
| Historical hidden | 320 | [Task archives](AfterClick/evidence-27b/) and [support](AfterClick/support-27b/) | [WebM](AfterClick/videos-27b/) | [JSONL](dataset/episodes.jsonl) |
| Countdown visible | 320 | [Task archives](AfterClick/countdown-package/evidence-27b/) and [support](AfterClick/countdown-package/support-27b/) | [WebM](AfterClick/countdown-package/videos-27b/) | [JSONL](AfterClick/countdown-package/episodes.jsonl) |

Run these commands from the repository root to verify the countdown package and inspect a task archive:

```sh
(cd AfterClick/countdown-package && shasum -a 256 -c SHA256SUMS VIDEO-SHA256SUMS)
tar -tzf AfterClick/countdown-package/evidence-27b/B02.tar.gz
```

The countdown [episode inventory](AfterClick/countdown-package/episodes.csv) records outcomes and trace counts. Join cohorts by `task`, `batch`, `repetition` and `cell` in the input JSONL files. The hidden arm comes from the earlier collection, so account for possible serving drift when comparing outcomes. See the [deadline visibility protocol](AfterClick/DEADLINE_COUNTDOWN.md) for collection and validation details.

### Run the full V1 baseline (640 model episodes)

Use the canonical launcher from the repository root after installing the frozen runner dependencies and Chromium. This runs 20 tasks × 2 prompt styles × 2 reasoning modes × 2 browser conditions × 2 deadline pressures × 2 visibility conditions. Within each task/configuration batch, the eight cells (including both visibility arms) are randomized together with the original per-task seed. No memory or adapters are used.

```sh
cd AfterClick
python -m pip install -r requirements.txt
python -m playwright install chromium

# Inspect all 640 planned cells without model calls or a GPU.
PLAN_ONLY=1 bash run-baseline-640-27b.sh

# Set your deployed model URL and model alias (same actual checkpoint,
# revision, precision and serving configuration as all comparison arms).
export RELAY_ENDPOINT='https://YOUR-ENDPOINT/v1/chat/completions'
export RELAY_MODEL='Qwen27AfterClick'

# Optional pilot: eight matched runs.
bash run-baseline-640-27b.sh B01 guided-thinking

# Full 640-cell baseline. Same root resumes already complete valid cells.
bash run-baseline-640-27b.sh
```

Set `AFTERCLICK_BASELINE_ROOT` to a fresh output path for a new collection (default `workflow-baseline-v1-640`). If the restored calibrated qualification directory exists, the launcher reuses it after validation; otherwise scripted qualification runs before each batch. Override its path with `AFTERCLICK_QUALIFICATION_ROOT`. Keep raw outputs separate from the immutable archived evidence. On infrastructure failure inspect the preserved attempt before retrying; the runner refuses mismatched manifests or partial episodes.

The historical README identifies Qwen3.5-27B; the observed endpoint alias alone does not establish the precise model checkpoint. Verify the actual serving revision and precision for a new V1–V4 comparison. The archived 640 episodes are an observational baseline, not a newly randomized paired collection. The new launcher supports a fresh randomized paired baseline without modifying or recapturing those archived results.

The older `run-27b.sh`, `run-visible-27b.sh` and `run-countdown-27b.sh` remain for historical reproduction. Current offline analysis scripts still target the original 320 hidden episodes; use both archived episode manifests/inventories for the 640-cohort analysis.

### Reproduce the historical analysis

Use Python with NumPy, Matplotlib and Pillow. From the repository root:

```sh
python3 analysis/scripts/run.py AfterClick --out ../AfterClick-analysis-rebuilt
```

The pipeline reads stored model requests, observations, browser events and backend results. It writes tables, charts, a linked report and a screenshot casebook to the separate output directory. Start with `analysis/trajectories.csv` (one record per final episode), `analysis/actions.csv` (observation and decision ledger), and `analysis/conditions.csv` (condition summaries). This pipeline analyzes the 320 final episodes from the historical hidden-deadline cohort. The support archive includes selected predecessor records used in calibration and the provenance audit.

The original launcher is `AfterClick/run-27b.sh`. Collection used an external model endpoint. Analysis and restoration work offline. The archived source, recorded model settings and evidence support analysis of the collected deployment. Model weights and the hosted serving environment are external dependencies.

### Poster source

`poster/layout.py` builds the PDF from the analysis tables with ReportLab and macOS Arial fonts. With python-pptx also installed, `python3 poster/powerpoint.py` builds the editable slide from the same layout. All chart marks and text are native PowerPoint elements.

Earlier Relay versions and exploratory studies remain accessible through the Git history preceding the cleanup.
