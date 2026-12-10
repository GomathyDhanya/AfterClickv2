# Corrected baseline: GPU pilot and next experiments

Use a fresh Linux CUDA runtime, preferably an 80 GB GPU or a suitable
multi-GPU instance. The public 27B weights alone need roughly 54 GB in
BF16; long context, vision preprocessing and framework overhead add memory.
A 40 GB GPU is not adequate for this unquantized single-device setup.
Colab GPU availability varies. Do not use the Intel collection container.

The provider weights are not proven identical to the public checkpoint.
The pinned public checkpoint resolved from HF at preparation time is
`37561816e66b5b9153b1b64c10968c18c1e6f4a0`.

From the AfterClick directory:

```sh
python -m pip install -r requirements-interpretability.txt huggingface_hub
python -m pip check
nvidia-smi
export DATA="$PWD/evidence"
export DECISIONS="$DATA/interpretability/decisions.jsonl"
export HF_REVISION=37561816e66b5b9153b1b64c10968c18c1e6f4a0
python -m afterclick.interpretability.download_evidence \
  --revision 064b16ab13d71ecd012383fa3dae5b5c0df2f921 --out "$DATA" --replay-sample 0
python -m afterclick.interpretability.replay --root "$DATA" --decisions "$DECISIONS" \
  --revision "$HF_REVISION" --pilot --out interpretability-output/corrected-pilot.npz
python -m afterclick.interpretability.validate_replay \
  --activations interpretability-output/corrected-pilot.npz \
  --out interpretability-output/corrected-pilot-validation.json
```

The pilot selects four short labeled decisions spanning thinking mode and
admission class. Download mode initially includes only the pilot traces, not every screenshot. The four records are
only smoke tests. Inspect the output for finite tensors, token-layout
agreement, sampled-token/greedy agreement, renderer provenance, and
memory use. Any layout mismatch prohibits claims of faithful native
replay, even if local forward passes work. Exact layout is necessary
but not sufficient to establish provider equivalence.

After the pilot is satisfactory, run:

```sh
python -m afterclick.interpretability.download_evidence \
  --revision 064b16ab13d71ecd012383fa3dae5b5c0df2f921 --out "$DATA" --replay-sample 256
python -m afterclick.interpretability.replay --root "$DATA" --decisions "$DECISIONS" \
  --revision "$HF_REVISION" --limit 256 --out interpretability-output/corrected-activations.npz
python -m afterclick.interpretability.validate_replay \
  --activations interpretability-output/corrected-activations.npz \
  --out interpretability-output/corrected-activations-validation.json
python -m afterclick.interpretability.probe \
  --activations interpretability-output/corrected-activations.npz \
  --out interpretability-output/corrected-probes.json
```

Report held-out task folds, real and shuffled-label probes, and non-neural
pre-decision covariate controls (step, remaining budget, prompt mode,
style, friction and countdown condition). The probe predicts risk
conditional on an observed admission. Do not interpret its score as
prediction of every possible browser action.

For causal experiments, use the separate patching and steering procedure
in POSTCOLLECTION.md. First verify next-token semantics and identity
patches; do not select a layer or strength from held-out results.
A good targeted follow-up is a same-observation intervention on acknowledgment
ambiguity, comparing verification and repeat-commit choices; a text-only
cue replacement can conflict with the screenshot and must be described
as such. A full action-level intervention is not yet validated.
No new Tinker runs are required for this GPU replay. No GPU replay or
neural activations have been produced in the CPU preparation environment.
