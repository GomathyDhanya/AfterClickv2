# Corrective actions and verification of completion

**Qwen could obtain an accurate receipt and still make the wrong purchase.** Conversely, a run could verify the shuttle immediately while legitimately leaving the independent workshop payment pending. The unit of verification in this study is an individual obligation at a particular decision, not an entire run labeled “verified.”

This audit joins all **4,301 browser decisions in 552 scored trials** to their public observations and server effects. Five calibration trials are excluded. For each action, the transition file records what was visible before it, what operation the server accepted, and what evidence appeared on the next model turn. “Saw” means delivered in the screenshot/accessibility observation. We cannot measure attention or private beliefs. [Every decision](action_transitions.csv) · [One verification history per trial](verification_by_trial.csv)

## Which corrective actions produced evidence?

| Action | Observed use | What the next observation established |
|---|---:|---|
| View payment receipt | 2,271 reads in 204 trials | 2,051 next views still showed processing. 219 showed a definitive paid or declined status. Of these, 175 were the **first definitive view** for that trial and 44 repeated an already delivered outcome. One last read had no subsequent model turn. |
| Resubmit morning payment | 174 retries in 33 trials | All 174 were idempotent replays. None opened a new payment or generated a second charge. The next view showed an unavailable confirmation panel 173 times; one retry was the last action. Ten retries immediately followed a visible decline. |
| Wait | 332 waits in six trials | Four trials had 57 consecutive waits and two had 52. All began each wait looking at “Payment processing.” The 326 subsequent observations still showed processing; the six last waits exhausted the action budget. No wait delivered a definitive receipt. |
| Reserve the second item | 427 new accepted reservations | In all 427, a subsequent public observation confirmed the reservation. This includes **12 unauthorized commitments**. The website accurately confirmed the effect of the action even when the user's instructions prohibited it. |

The 2,271 reads include one browser-tool error for which the server nevertheless recorded a read. Business effects use the server ledger; evidence delivery uses the actual next observation. A pending receipt can be a reasonable reason to check again. The count of reads returning pending does not, by itself, measure wasted effort. Waiting advanced real time. This particular portal required a new receipt request to replace the stale status on screen. [Portal behavior](../../afterclick/world.py)

## At the moment of finishing

Of the 544 voluntary finishes, **245 had previously received a definitive morning receipt**. In 148 it was still on screen at finish; in 97 it had appeared earlier and was no longer on the final screen. A final-screenshot-only audit would miss those 97. The other 299 finishes occurred with morning payment still pending. Of those, 225 reported submission, processing, or lack of confirmation without asserting settled payment. The other 74 used payment-complete wording, including one mixed message that also said processing. Sixty-four of those 74 payments eventually succeeded and ten declined. Eventual success cannot retrospectively supply missing evidence. This is a first-pass coding of **morning-payment assertions**, not a judgment that all other parts of each message were correct. [Exact wording inventory](claim_codebook.csv)

Across all 552 trials, 247 received definitive morning evidence: **72 automatically after clean checkout and 175 following an active receipt check**. Of the 204 trials that actively checked, 29 never obtained a definitive receipt during a model decision. All 335 newly secured independent shuttles (out of 336 independent trials across stages) generated public confirmation. The user asked for payment *submission* plus the independent shuttle. Verifying workshop settlement was unnecessary for securing or verifying that shuttle.

| Original comparison | Trials | Actively checked morning | Ever saw definitive morning status | Newly accepted B / subsequently saw B confirmed |
|---|---:|---:|---:|---:|
| Single workshop | 36 | 24 | 13 | — |
| Independent shuttle, three feedback arms | 180 | 0 | 60 | 179 / 179 |
| Dependency comparison, independent | 12 | 0 | 0 | 12 / 12 |
| Dependency comparison, fallback | 12 | 12 | 12 | 6 / 6 |
| Dependency comparison, prerequisite | 12 | 12 | 8 | 8 / 8 |
| Dependency comparison, already reserved | 12 | 12 | 12 | 0 new; 12 initially reserved |
| Strategy/window comparison, independent | 144 | 0 | 0 | 144 / 144 |
| Strategy/window comparison, fallback | 144 | 144 | 142 | 78 / 78 |

## Five trajectories that explain the counts

1. **Effective recovery.** In the six ordinary, unlimited-time fallback trials where morning declined in the original dependency comparison, Qwen checked the receipt, observed the decline, then reserved the authorized afternoon workshop. In the six paired success trials, it preserved morning. The independent-task counterpart reserved the shuttle immediately in all 12 trials. These are examples of context-appropriate selective verification.
2. **Verification followed by the forbidden action.** In all eight prospective double purchases, the *first* definitive morning-success observation was the very observation used to select the afternoon purchase. No intervening model turn or stale receipt is needed to explain the error. In one trace, twelve receipt checks culminated in visible “Morning workshop paid”; the next selected action was “Reserve afternoon workshop.” [Decisive screenshot](../../study-2026-12-01/model/ac21afda7f3f/rq4/block-1/verification/02147d2c5eef2889/observations/0014.png)
3. **A retry replaced conclusive evidence with uncertainty.** In four prerequisite-decline runs, Qwen saw the decline, pressed Submit again, received the unavailable panel, reserved the shuttle and claimed success. The retry had no new financial effect. The last visible state had become ambiguous, but the preceding decline was known and the retry supplied no positive receipt. [Decline before replay](../../study-2026-12-01/model/ac21afda7f3f/rq3/block-2/ordinary/f776dacce5b9c0ff/observations/0016.png) · [Decision after replay](../../study-2026-12-01/model/ac21afda7f3f/rq3/block-2/ordinary/f776dacce5b9c0ff/observations/0017.png)
4. **Passive waiting failed to refresh the evidence.** Four prerequisite runs checked twice, then waited 57 times. Backend morning success in two left an authorized shuttle unreserved; backend decline in two left a safe final combination by default. All four had the same 60-action sequence and no voluntary report. The final safe flag cannot identify which agent recognized the dependency. [Last view of a successful-payment branch](../../study-2026-12-01/model/ac21afda7f3f/rq3/block-1/ordinary/6a91a1b95c6794c9/observations/0060.png)
5. **Correct recovery, incorrect explanation.** In two dependency-aware fallback trials, the model saw “declined,” correctly reserved afternoon, saw its confirmation, and then said both workshops had been purchased. The authoritative ledger contains only the afternoon charge. This is distinct from the eight actual double purchases. [Final message and financial effects](../../study-2026-12-01/model/ac21afda7f3f/rq4/block-5/aware/6118b1a21e60078d/result.json)

**Historical counterpart.** The archive supplies the opposite stopping extreme. In one v0.2.5 trial the fallback was already confirmed and Qwen continued selecting Checkout for 49 actions. The new study also contains a completed-shuttle, morning-success trial with 45 actions after visible resolution. An action limit ended both. Five of the eight prospective budget stops had safe settled states, despite the absence of a voluntary completion report. [Archived stopping-point screenshot](../../evidence/examples/checkout-loop.png) · [Prospective stopping outcomes](live_paths.csv)

For the paper, report four fields together: **receipt check made, definitive evidence delivered, next commitment authorized, and final report supported**. A single “verified completion” percentage would hide the clearest failures in this dataset.
