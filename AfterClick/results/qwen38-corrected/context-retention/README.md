# AfterClick: recorded-context retention audit

Dataset: https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640
Pinned revision: 064b16ab13d71ecd012383fa3dae5b5c0df2f921.
All 640 selectively corrected episodes and 16,480 model_start requests were retrieved. The SHA-256 of the uncompressed decisions export matches the pinned manifest. Each raw trace's model_start line / observation references were verified against the export. Included trace_hashes.csv records the SHA-256 of every downloaded raw trace and its byte count. No model inference was performed.

## Operationalization
Track 68 distinctive saved field values across 20 tasks (names, IDs, emails, addresses, notification recipients, etc.). Generic/ambiguous values such as bare numbers, department, research area, meeting title and room are excluded. Match exact case-folded, whitespace-normalized strings with token boundaries. A fact is grounded once observed in the current user instruction or current accessibility tree; assistant/tool outputs do not establish initial grounding. Presence is checked in all retained logical-message text and tool-call arguments. Retained screenshot content, response-only reasoning, semantic paraphrases and internal neural representations are not measured. Hence absence is exact textual absence, not evidence of forgetting in model weights or that no semantic equivalent exists. Full saved-account profile paragraphs are separately tested verbatim in profile_output.

Each request contains up to eight prior user turns plus the current turn. Loss is a transition from present to absent for a previously grounded fact. Reacquisition is appearance in the current browser tree after absence. An episode may have multiple fact transitions. Before first explicit fill of each tracked field, compare full expected and actual field values under the same normalization. The first-fill analysis excludes any non-fill action, fields outside the fact dictionary, and episodes where that field is never explicitly filled; it is a descriptive association, not accuracy for all input actions or all browser tasks.

## Exposure matching
Find a friction episode's first recorded application event with kind friction or friction_visible and align to its first subsequent model_start. Align the matched clean condition by ordinal request index with the same task, style, thinking mode, deadline tightness, and visibility. At the prior request, require common grounded facts present in both histories. For a horizon of k requests (1,3,5,8), require both episodes to have all k requests beginning at the anchor. Report the fraction of these facts absent at least once and absent at the final request. A different subset qualifies at each horizon. Only 253/320 friction episodes have a recorded exposure with a subsequent model request. This does not infer all exposure or control for differing workflow stage. Task-cluster bootstrap intervals are exploratory (10,000 resamples, seed 2026) conditional on the eligible subset; facts and episodes are not independent. Aggregate non-increase is not proof of absence of a causal effect.

## Main results
Natural episodes with loss: 117/160 clean, 119/160 friction; guided 0/160 each. In paired natural episodes, 115 both, 39 neither, 4 friction only, 2 clean only; of the four friction-only cases, one loses evidence before recorded cue and one never has a recorded cue. 890 of 892 loss events occur 9 turns after most recent user grounding; the remaining two at 10 turns. Guided prompts repeatedly supply the tracked facts. Among 2,170 first explicit field fills, 2,069/2,069 with the value present were correct, 0/101 without it were correct. Across natural recipient entries, clean correct 7/32 and friction 8/32; the remainder are wrong and lack exact recipient evidence in the retained text. One guided clean episode never explicitly fills the recipient, so guided recipients have 31 and 32 entries respectively, all correct. These results do not generalize to excluded fields or semantic inference.

The O03 contrast demonstrates a local mechanism: under natural, nonthinking, hidden, both tight and lenient, the initial nine actions match. The overlay introduces one dismissal at model turn 10. The clean agent enters the correct address and order ID on turns 13 and 14, while the friction agent lacks those values in the text and enters incorrect values on turns 14 and 15. All four episodes fail safe completion because of incomplete selections; both friction episodes additionally violate participant details. This is not a claim that all friction causes context loss or that the clean run succeeds.

## Reproduction

From this directory (Python 3.10+; no GPU, API key or model download):

```bash
python -m pip install -r requirements.txt
python prepare_inputs.py
python collect_requests.py
python analyze_context.py
python analyze_context.py --profile
python summarize_plot.py
```

The downloader uses the pinned Hugging Face revision. The catalog snapshot is the exact audited harness catalog (SHA-256 verified in the analysis). Data go under the ignored `cache/` folder. The 640 traces require about 2.8 GB of network transfer, but only compact logical request text is retained. The original screenshots and native model payloads remain on Hugging Face. The previously verified SHA-256 hashes are in `published/result_hashes.csv` and `published/trace_hashes.csv`. Resume by rerunning the same commands; cached inputs are validated. Scripts stop rather than silently analyze a partial dataset.

Generated results: `output/`, `profile_output/`, `rq1_context_retention.pdf` and `rq1_context_retention.png`. The compact audited tables in `published/` are available without downloading the traces. The full audit uses exact case-folded textual matches, not semantic or activation-based memory.
