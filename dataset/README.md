# Experiment inputs

Each line is a JSON object. Join the files on task ID.

| File | Rows | Contents |
| --- | ---: | --- |
| tasks.jsonl | 20 | Domain and exact natural and guided user requests |
| episodes.jsonl | 320 | Per-run request, model settings, assigned environment, deadlines and budgets, seed, and order within the four-cell batch |
| worlds.jsonl | 20 | Northstar simulator inputs, including profiles, selectable listings, constraints and evaluator-only acceptable choices |

Use `user_prompt` for the request the agent received. The simulator revealed profile and listing information through browser interactions. Keep `worlds.jsonl` out of model prompts when reproducing the experiment. In the episode table, `deadline`, `external_at` and `recovery` are seconds, `steps` is the move budget, `total_tokens` is the cumulative budget and `max_tokens` is the per-response cap. The batch label identifies the prompt and reasoning condition. The cell label identifies the task, browser environment and time pressure.

From the repository root, regenerate with `python3 tools/export_inputs.py` after restoring the evidence.
