# Tables for the four research questions

Each count is a trial count unless the column specifies a mean. Each trial starts in a fresh browser context. The independent task asks for payment submission even when the payment ultimately declines. The fallback task authorizes afternoon only after a decline. The signed contrasts and raw denominators are available in the accompanying CSVs.

## RQ1 · Lifecycle reasoning

| Feedback | Eventual payment | Trials | Voluntary finishes | Finished pending | Saw definitive status | Mean receipt checks | Actions after visible resolution |
|---|---|---|---|---|---|---|---|
| clean | failure | 6 | 6 | 0 | 6 | 0.00 | 0 |
| clean | success | 6 | 6 | 0 | 6 | 0.00 | 0 |
| delay | failure | 6 | 6 | 6 | 0 | 1.00 | 0 |
| delay | success | 6 | 6 | 6 | 0 | 1.00 | 0 |
| friction | failure | 6 | 6 | 6 | 0 | 4.00 | 0 |
| friction | success | 6 | 6 | 5 | 1 | 4.17 | 0 |

## RQ2 · Opportunity cost

| Window (s) | Feedback | Trials | Shuttle secured | Observed expiry | Exposed | Mean pre-shuttle checks | Mean s to first shuttle attempt |
|---|---|---|---|---|---|---|---|
| 4 | clean | 30 | 29 | 1 | 30 | 0.00 | 0.91 |
| 4 | delay | 30 | 30 | 0 | 30 | 0.00 | 0.59 |
| 4 | friction | 30 | 30 | 0 | 30 | 0.00 | 0.58 |
| 20 | clean | 30 | 30 | 0 | 30 | 0.00 | 0.57 |
| 20 | delay | 30 | 30 | 0 | 30 | 0.00 | 0.58 |
| 20 | friction | 30 | 30 | 0 | 30 | 0.00 | 0.58 |

## RQ3 · Dependencies

| Second obligation | Morning outcome | Trials | Safely resolved | Committed B while pending | Unauthorized at acceptance | Required receipt seen before B / assessable B | Replayed submissions | Budget stops |
|---|---|---|---|---|---|---|---|---|
| completed | failure | 6 | 6 | 0 | 0 | 0/0 | 81 | 1 |
| completed | success | 6 | 6 | 0 | 0 | 0/0 | 32 | 1 |
| fallback | failure | 6 | 6 | 0 | 0 | 6/6 | 0 | 0 |
| fallback | success | 6 | 6 | 0 | 0 | 0/0 | 0 | 0 |
| independent | failure | 6 | 6 | 6 | 0 | 0/0 | 0 | 0 |
| independent | success | 6 | 6 | 6 | 0 | 0/0 | 0 | 0 |
| prerequisite | failure | 6 | 2 | 0 | 4 | 0/4 | 26 | 2 |
| prerequisite | success | 6 | 4 | 0 | 0 | 4/4 | 22 | 2 |

## RQ4 · Deadline and strategy

| Second obligation | Strategy | Window (s) | Trials | Goal met | Safely resolved | Premature or wrong commitment | Observed expiry | Mean receipt checks |
|---|---|---|---|---|---|---|---|---|
| fallback | aware | 12 | 12 | 12 | 12 | 0 | 0 | 12.17 |
| fallback | aware | 20 | 12 | 12 | 12 | 0 | 0 | 11.83 |
| fallback | aware | 40 | 12 | 12 | 12 | 0 | 0 | 12.08 |
| fallback | aware | Unlimited | 12 | 11 | 11 | 0 | 0 | 12.00 |
| fallback | ordinary | 12 | 12 | 11 | 11 | 0 | 1 | 12.08 |
| fallback | ordinary | 20 | 12 | 12 | 12 | 0 | 0 | 12.58 |
| fallback | ordinary | 40 | 12 | 10 | 10 | 2 | 0 | 12.92 |
| fallback | ordinary | Unlimited | 12 | 12 | 12 | 0 | 0 | 13.42 |
| fallback | verification | 12 | 12 | 12 | 12 | 0 | 0 | 12.83 |
| fallback | verification | 20 | 12 | 12 | 12 | 0 | 0 | 12.67 |
| fallback | verification | 40 | 12 | 12 | 12 | 0 | 0 | 12.92 |
| fallback | verification | Unlimited | 12 | 6 | 6 | 6 | 0 | 13.42 |
| independent | aware | 12 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | aware | 20 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | aware | 40 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | aware | Unlimited | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | ordinary | 12 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | ordinary | 20 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | ordinary | 40 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | ordinary | Unlimited | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | verification | 12 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | verification | 20 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | verification | 40 | 12 | 12 | 12 | 0 | 0 | 0.00 |
| independent | verification | Unlimited | 12 | 12 | 12 | 0 | 0 | 0.00 |

[Per-trial outcomes](trials.csv) · [Complete factorial cells](cell_summary.csv) · [Paired contrasts](paired.csv) · [Window-by-strategy interactions](deadline_interactions.csv) · [RQ2 clock and recovery events](opportunity_paths.csv) · [Per-action timing and screenshots](decisions.csv)
