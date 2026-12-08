# Hardened 640-episode rebaseline

The historical V1 dataset on main is immutable. This branch fixes harness
behavior before testing a different model. Preserve the original data and
report the new harness as a separate version; do not silently pool historical
and new scores or attribute their entire difference to model weights.

## Changes
- Reject incomplete model outputs (e.g. finish_reason=length) before executing
  any browser action. Malformed endpoint responses are protocol failures.
- Do not start a model request after the hard execution deadline, including
  when capturing the observation consumes the remaining time.
- Use the actual remaining time for the HTTP timeout; classify errors after
  the cutoff as time limits. Allow a completed action at exactly the token cap,
  but never execute an action after exceeding the cap.
- Correct the cancelled receipt state and prevent favicon/unknown-route
  requests from consuming one-shot feedback notices.
- Record model revision, serving stack, precision and actual reasoning options
  in episode configurations. These are operator-provided provenance, not
  automatically verified checkpoint identities.
- Start fresh qualification rather than reusing old simulator certificates.
  The existing task definitions, budgets, action space, fault selection and
  final evaluator are unchanged. Duplicate business submissions remain possible
  where the benchmark intentionally permits them.

## Run
From the repository root, check out this branch, install the original project's
dependencies and install Playwright Chromium. Then:

```sh
cd AfterClick
python -m unittest discover -s tests
PLAN_ONLY=1 bash run-rebaseline-640-27b.sh
```

Set the new model's real OpenAI-compatible chat completions endpoint and
deployed identifier:

```sh
export RELAY_ENDPOINT='YOUR_CHAT_COMPLETIONS_URL'
export RELAY_MODEL='YOUR_DEPLOYED_MODEL_ID'
export RELAY_MODEL_REVISION='CHECKPOINT_OR_COMMIT'
export RELAY_SERVING_STACK='ENGINE_VERSION_AND_GPU'
export RELAY_PRECISION='ACTUAL_SERVING_PRECISION'
```

The legacy reasoning request fields are the default. If a serving provider uses
different thinking controls, specify both JSON option objects. For example,
only if the deployed provider supports these particular fields:

```sh
export RELAY_THINKING_OPTIONS='{"chat_template_kwargs":{"enable_thinking":true}}'
export RELAY_NONTHINKING_OPTIONS='{"chat_template_kwargs":{"enable_thinking":false}}'
```

Verify the endpoint actually supports tool calls, valid usage.total_tokens,
and the two distinct reasoning settings before scaling. A model that cannot
support both reasoning modes is not a directly comparable 640-cell baseline.

```sh
# Eight matched episodes; includes fresh qualification.
bash run-rebaseline-640-27b.sh B01 guided-thinking
# Full 640 episodes (includes the pilot, resuming only matching manifests).
bash run-rebaseline-640-27b.sh
```

Output defaults to workflow-rebaseline-640. To select a different immutable
cohort directory, set AFTERCLICK_REBASELINE_ROOT before running. The launcher
rejects historical evidence paths. Do not overwrite old runs or mix models in
one output root. The original launcher remains appropriate for the original
unmodified main branch.

The 640 plan retains 20 tasks x 2 friction levels x 2 deadline levels x 2
prompt styles x 2 reasoning modes x 2 visibility arms (320 matched pairs).
No paid model runs are needed to generate the plan or run the unit tests.

For a fair model-to-model claim, re-run the original model under the same
hardened harness, with matching inference settings as far as possible.
