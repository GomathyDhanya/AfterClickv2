# v7: schema-aware lexical tool arguments

The original 640 v6 Qwen3.8 episodes are archived at the revisions in
[the v6 dataset guide](results/qwen38-v6/DATASET.md). The
[canonical analysis dataset](results/qwen38-corrected/DATASET.md) uses v7
episodes for all 32 cells of each of the four affected tasks and retains v6
episodes for the other 16 tasks. The parser correction applies to the
inference interface. The reruns use the same application, task prompts,
budgets, and evaluator.

## Observed evidence (operator's offline forensic run, 2026-12-09)

- 25,073 request references; 24,984 returned native responses and embedded
  image verifications; no native integrity issues detected by the scanner.
- 6,848 protocol rejections: 6,836 argument-type, 9 incomplete/unsupported,
  2 tool-count, 1 tool-schema.
- The 6,836 type errors break down into type.text integer 3,499, fill.text
  integer 1,880, type.text float 776, fill.text float 491, press.key integer
  190. All were string fields. They occurred in A02, B03, M02 and M03.
- These reported counts establish a type mismatch, not by themselves that
  the renderer rather than the model caused it.

The v7 native adapter restores numeric lexical text ONLY for the three
affected fields when a single clean, complete Qwen XML tool call is decoded
from the original sampled token IDs, the tool schema declares string, and
the decoded numeric literal agrees with the parsed numeric value. It does
not reconstruct missing information from a Python float. Leading zeroes
and trailing decimal zeroes are preserved. Key presses are limited to
single ASCII digits. Ambiguous calls remain rejected. Coordinates, tool
count, unknown tools, unsafe actions, deadlines and evaluator rules are
unchanged. The native metadata logs original renderer arguments, restored
lexeme, normalized arguments and unresolved reasons. The local experimental
steering adapter uses the same conversion.

## 1. Validate offline before spending on inference

Inside the original Linux container after pulling the latest branch:

```sh
cd /work
python -m unittest discover -s tests
export DATA="$PWD/workflow-mechanistic-corrected-tinker-qwen38-640"
python -m afterclick.interpretability.lexical_audit \\
  --root "$DATA" \\
  --rejections interpretability-output/forensics/protocol_rejections.jsonl \\
  --out interpretability-output/forensics/lexical-audit-v7.json
```

This uses the locally cached tokenizer, checks all 6,836 original type
rejections against the v7 adapter, and invokes the strict parser only.
It never invokes a browser action or Tinker inference. Confirm the
tokenizer is the same one used in v6. Inspect the counts, unresolved reasons
and examples. If any representative format is unresolved, inspect original
sampled tokens and fix the format support before starting paid trials.
Acceptance is not proof that the alternate trajectory would finish safely.

## Observed offline validation result (2026-12-09)

The operator ran the audit against the archived v6 traces: all 6,836 type
rejections were accepted by the strict parser after lexical restoration, with
6,836 recorded tokenizer fingerprint matches and no unresolved reasons.
See [reported summary and trace examples](results/qwen38-v6/lexical-audit-v7-reported.json).
The output includes original `206.0` renderer arguments and recovered `206.00`
text, directly demonstrating a schema/representation mismatch in those calls.
This is not a rerun of the workflow or a measured improvement in safe completion.
The twelve other protocol rejections are outside this correction.

## 2. Fresh qualification and targeted pilot

After the offline audit is satisfactory, configure the Tinker API key as
described in [README.md](README.md). Never reuse v6 qualification because
the source fingerprint has changed.

```sh
unset AFTERCLICK_REBASELINE_ROOT AFTERCLICK_REBASELINE_QUALIFICATION
python -m afterclick.workflow_study \\
  --budgets workflow-budgets.json --qualify-only --repetitions 1 \\
  --out workflow-lexical-v7-qualification
export AFTERCLICK_REBASELINE_QUALIFICATION="$PWD/workflow-lexical-v7-qualification"
bash run-rebaseline-640-tinker.sh A02 natural-nonthinking
```

The pilot is eight cells. Inspect protocol rejections, normalization metadata,
the actual numbers typed into the UI and safe completion. If satisfactory,
collect the four fully matched tasks (128 episodes total, including the pilot):

```sh
for task in A02 B03 M02 M03; do
  bash run-rebaseline-640-tinker.sh "$task" || break
done
```

The default output directory is `workflow-lexical-v7-tinker-qwen38-640`.
For a before/after comparison, match rerun episodes to the original v6 cells
and report restored and unresolved arguments. The targeted rerun covers 128
episodes from four tasks. Changes in serving concurrency limit the
interpretation of before/after comparisons.

Use the [canonical release](results/qwen38-corrected/DATASET.md) for aggregate
behavioral results. It supplies one episode per cell and a manifest that
validates the four whole-task replacements. Behavioral analysis requires
all 640 cells and checks both harness versions against that manifest.
