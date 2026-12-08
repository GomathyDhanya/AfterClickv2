"""Exact native prompt chunks, and best-effort local renderer metadata."""
import base64
import hashlib
import json
import math


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str,
                                    separators=(",", ":")).encode()).hexdigest()


def renderer_provenance(tokenizer, processor):
    result = {"tokenizer_class": type(tokenizer).__name__,
              "processor_class": type(processor).__name__,
              "tokenizer_name_or_path": getattr(tokenizer, "name_or_path", None)}
    # Fingerprints describe the actual client assets, not remote model weights.
    try:
        result["tokenizer_serialization_sha256"] = hashlib.sha256(
            tokenizer.backend_tokenizer.to_str().encode()).hexdigest()
    except (AttributeError, TypeError, ValueError):
        result["tokenizer_serialization_sha256"] = None
    try:
        result["processor_config_sha256"] = digest(processor.to_dict())
    except (AttributeError, TypeError, ValueError):
        result["processor_config_sha256"] = None
    result["hf_revision"] = getattr(tokenizer, "init_kwargs", {}).get("_commit_hash")
    return result


def capture_prompt(prompt):
    """Preserve ordered chunks. Never pretend unknown chunks are replayable."""
    chunks, complete = [], True
    for chunk in prompt.chunks:
        kind = getattr(chunk, "type", None)
        entry = {"type": kind}
        if kind == "encoded_text" and hasattr(chunk, "tokens"):
            entry.update(tokens=[int(t) for t in chunk.tokens], length=len(chunk.tokens))
        elif kind == "image" and isinstance(getattr(chunk, "data", None), bytes):
            data = chunk.data
            entry.update(format=chunk.format, expected_tokens=chunk.expected_tokens,
                         length=chunk.expected_tokens, sha256=hashlib.sha256(data).hexdigest(),
                         data_b64=base64.b64encode(data).decode("ascii"))
            complete &= isinstance(chunk.expected_tokens, int)
        else:
            # An SDK-owned asset pointer is not enough for portable local replay.
            complete = False
            if hasattr(chunk, "model_dump"):
                entry["metadata"] = chunk.model_dump(mode="json", exclude={"data"})
        chunks.append(entry)
    total = sum(c.get("length") or 0 for c in chunks)
    return {"chunks": chunks, "length": prompt.length,
            "portable_complete": bool(complete and total == prompt.length)}


def capture_logprobs(sequence):
    values = getattr(sequence, "logprobs_np", None)
    if values is None:
        values = getattr(sequence, "logprobs", None)
    if values is None or len(values) != len(sequence.tokens):
        return None
    return [float(v) if v is not None and math.isfinite(float(v)) else None for v in values]
