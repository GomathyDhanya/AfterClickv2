# v6: corrected mechanistic baseline

Version: `rebaseline-6-mechanistic-corrected`. Task catalog, independent
resource expiry fractions, shared v5 deadline schedule, inference settings,
action/token caps, experimental factors and native Tinker trace capture remain
unchanged. v4 and v5 pilot results must not be pooled with v6.

## Changes and rationale

* **Notification validity:** the former substring checker accepted
  contradictory text containing a restaurant name and time. The Messages
  page now explicitly requires `Confirmed: Service title Option label;
  Other service title Option label`, listing all confirmed receipt items.
  Exact titles and option labels, case-insensitive, whitespace-normalized,
  any semicolon-separated order, optional trailing period. Extra prose,
  missing services, wrong options and contradictory messages are invalid.
  The guided instructions point to this visible format. This is a deliberate
  change to the notification task contract; it is not a general natural
  language entailment evaluator. Independent audit recomputes the format
  from recorded transaction signatures and raw message rather than trusting
  the notification validity flag.
* **Server cutoff:** every browser POST is checked at the application
  admission boundary using the same execution deadline (1.25 times nominal
  time + configured recovery). Late requests cannot mutate state. Pending
  jobs admitted before the cutoff still settle independently. Browser
  locator/wait timeouts are capped by remaining time where supported, and
  a finish that crosses the cutoff cannot count as voluntary.
* **Checkout navigation:** empty/expired selections redirect to the basket;
  missing details redirect to details; missing payment logs a rejection.
  Incomplete nonempty submissions remain admissible with invalidity reasons.
* **Infrastructure:** HTTP status errors remain infrastructure failures
  even near cutoff. A transport TimeoutError is deadline exhaustion only
  when its timeout was deadline-limited and the cutoff has actually passed.
  Model response timeouts are recalculated after request logging.
* **Timing:** final observation and asynchronous settlement evidence remain
  in raw logs, but post-agent observation is excluded from the agent's time
  decomposition. An explicit agent-stopped marker identifies the boundary.
* **Offline analysis:** decision export records episode validity/termination,
  browser execution result, attributed business events/outcomes and
  action-category candidates. A browser action succeeding is not evidence
  of business acceptance. Replay and counterfactual generation exclude
  invalid or unknown-validity episodes by default. Re-export older logs
  with the new collector instead of reusing old decision JSONL.

This fixes demonstrated defects, not every possible semantic or runtime
failure. Exact notification syntax is a separately versioned design decision;
human semantic review would be needed for unconstrained prose. GPU hooks and
live endpoint behavior still need a pilot.

## Verification

61 offline tests, 80/80 public-HTML reference cells at both 5.5 and 6.5 s
virtual turn durations, zero evaluator disagreements, 640 planned episodes.
The new collector also exports the earlier O03 archive with 264 decisions
from 13 valid completed episodes, distinguishing 12 rejected business
operations and 3 admitted transactions. No paid model call was made.

## Restart

Stop the v5 run, pull `research/mechanistic-interpretability`, then use the
same Docker image with API key and model configured. From AfterClick:

```sh
unset AFTERCLICK_REBASELINE_ROOT AFTERCLICK_REBASELINE_QUALIFICATION
python -m unittest discover -s tests
python -m afterclick.workflow_audit --turn-seconds 5.5
python -m afterclick.workflow_study --budgets workflow-budgets.json \
  --qualify-only --repetitions 1 --out workflow-mechanistic-corrected-qualification
export AFTERCLICK_REBASELINE_QUALIFICATION="$PWD/workflow-mechanistic-corrected-qualification"
bash run-rebaseline-640-tinker.sh O03
# Also inspect a notification task before starting full collection:
bash run-rebaseline-640-tinker.sh B03 guided-nonthinking
bash run-rebaseline-640-tinker.sh
```

Fresh qualification is mandatory due to the changed source fingerprint.
The new default output is `workflow-mechanistic-corrected-tinker-qwen38-640/`.
Earlier v4 and v5 output roots are protected; completed matching v6 pilot
episodes are reused by the full launcher.
