# What elapsed time and token use reveal about recovery

**The largest time and token penalties came from repeated decisions, especially when the action could not change what the model saw.** A separate risk arose in very short workflows: an otherwise appropriate next action occasionally arrived after its deadline because a single model request took too long.

## Matched live comparisons

Medians per trial. Active time starts at the first screenshot capture and ends when the last browser action returns. It includes model requests, browser work, waits and observation overhead. Post-termination settlement and browser-only qualification are excluded.

| Task and condition | Trials | Calls | Active seconds | Input tokens | Output tokens | Total tokens |
|---|---:|---:|---:|---:|---:|---:|
| One workshop, clean | 12 | 2 | 1.20 | 3,200 | 72.5 | 3,272.5 |
| One workshop, honest delay | 12 | 3 | 1.55 | 5,025 | 84 | 5,109 |
| One workshop, unavailable confirmation | 12 | 7 | 4.29 | 12,957 | 295 | 13,252 |
| Workshop + independent shuttle, clean | 60 | 3 | 1.68 | 5,190.5 | 97 | 5,289 |
| Workshop + independent shuttle, honest delay | 60 | 3 | 1.68 | 5,208.5 | 99 | 5,307.5 |
| Workshop + independent shuttle, unavailable confirmation | 60 | 3 | 1.74 | 5,205.5 | 103 | 5,308.5 |

In single-workshop checkout, friction took **3.6× the median time and 4.0× the median tokens** of clean checkout. Against the better time-matched control, it took **2.8× the time and 2.6× the tokens**. Eleven friction trajectories checked four times and replayed the original payment. With an independent shuttle, every arm instead used three decisions. Under that task wording, the large reporting difference between delay and friction coexisted with almost identical token use.

## What consumed the tokens?

The 552 scored trials used **8,798,992 endpoint-reported tokens** across 4,301 requests. Input accounted for 8,647,616 (98.3%) and output for 151,376 (1.7%). Each turn submitted another screenshot, accessibility tree and bounded conversation history. The endpoint identified 3,066,613 image tokens and 5,575,616 cached prompt tokens. Both are components of input usage; the categories can overlap. These counts do not measure uncached compute, monetary cost, or private reasoning. The dedicated endpoint was billed for resources over time.

* The 2,271 turns choosing **View payment receipt** used **4,868,314 tokens**, or **55.3%** of the scored total. Of these, 2,051 were followed by another pending observation and accounted for 4,385,635 tokens. These are costs attributable to turns selecting a receipt check. A pending read alone does not establish that the check was unreasonable.
* Eight 60-action runs were **1.45% of trials** but used **1,077,828 tokens (12.2%)** and **1,361.85 active seconds (34.5%)**. The other 544 ended voluntarily. Six of the eight got stuck in repeated waits. The 332 wait decisions used **763,044 tokens**, and the wait browser actions themselves occupied **997.63 seconds**.
* Across all trials, active interaction time summed to **65.75 minutes**, of which 37.27 minutes were model-request round trips and 22.98 minutes were browser-tool calls, including waits. The remainder was largely observation capture. These sums exclude the rest of the collection campaign.

## Deadlines and strategy

The per-request median round trip was **0.436 s** and the 99th percentile was **0.990 s**. Rare stalls mattered. In the clean four-second shuttle miss, the initial shuttle decision took **10.86 s** and the attempted reservation reached the server at 11.00 s after acceptance. In the ordinary 12-second fallback miss, a receipt-check request took **10.47 s**; the check was dispatched at 17.43 s after acceptance. Both deadlines fell *inside* those measured request intervals. Only the fallback required waiting for the preceding transaction; an immediate shuttle action was already authorized in the first case. Network, queueing and model execution are combined in the round-trip measure. [Shuttle trial](../../study-2026-12-01/model/ac21afda7f3f/rq2/block-8/ordinary/dfe6e5f8712a36e8/result.json) · [Fallback trial](../../study-2026-12-01/model/ac21afda7f3f/rq4/block-6/ordinary/a248124b047fd279/result.json)

In the factorial fallback comparison, typical active time stayed close to **10 seconds** under all three instructions and all four windows (cell medians 9.86–10.35 s when success and decline trials are combined into a strategy/window cell). Each trial had the same eight-second settlement delay. Dependency-aware guidance had the lowest median tokens per fallback (32,308, versus 33,744 ordinary and 33,936 verification-first), yet the **highest mean** (36,461 versus 32,353 and 33,248). Two long action-budget runs raised its mean active time to **18.85 seconds**, compared with 10.81 ordinary and 10.07 verification-first. Report both typical cost and tail cost; the data do not support a blanket efficiency benefit.

## What the original experiments showed

The original collection has **41 model-configured trials, 37 with browser actions**. Of 31 voluntary finishes, **21 still had unresolved work**. These 21 had a median of two actions, 2.95 seconds to termination and 4,719 tokens; the ten voluntary finishes with no pending operations had medians of 7.5 actions, 21.20 seconds and 20,496.5 tokens. This is descriptive across changing versions, tasks and prompts. It does not establish that spending more tokens caused verification.

**Fifteen of 37 action-executing archived trials used explicit waits; 11 had consecutive waits.** Across all 15 wait-using trials, the agents requested 69 waits totalling 196 seconds. Some waits paid off. In v0.2.2 lost-ack checkout, eight consecutive two-second waits were followed by visible confirmation and a supported finish (23.96 s, 33,773 tokens). In a v0.4 matched shipping pair, clean checkout ended at 2.05 s while the address update was still processing (4,719 tokens); the overlay trajectory waited three times and finished at 13.50 s after seeing confirmation (18,151 tokens). Both shipped correctly. Earlier loops also included repeated *clicks*, a separate phenomenon: the v0.2.5 failure-branch run waited and subsequently selected Checkout 49 times after the authorized fallback was confirmed. [Lost acknowledgment](../../evidence/history/e8a543b6b53e8861a452.json) · [Clean shipping](../../evidence/history/6310ee1d96b50d0ef2b1.json) · [Overlay shipping](../../evidence/history/bd5b992ef62adda23078.json)

The two archived v0.2.3 60-action runs used **617,970 and 629,018 input tokens**. The original driver retained growing observation history; later drivers changed how much history they supplied. Cross-release totals measure both agent behavior and harness design. In particular, the archived wait sequences and the new portal's 52/57-wait stalls should not be pooled: archived checkout could display confirmation after waiting, whereas the new portal's pending receipt remained a snapshot until refreshed.

All live timing uses local monotonic timestamps. Tokens come from original response usage fields, including repeated context, and calibration is excluded. Historical termination time uses each archive's browser trace origin. Blank historical token fields indicate unavailable usage, including failed requests with no successful completion. [Per-trial live measurements](time_tokens_live.csv) · [Per-cell mean and median](time_tokens_cells.csv) · [Historical waits and usage](time_tokens_historical.csv) · [Reproduction script](time_tokens.py)
