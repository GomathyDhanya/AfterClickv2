"""Native multimodal Tinker sampling, adapted to the existing response contract.

No network calls at import time. All application actions and evaluation remain
in workflow_study. The Cookbook owns model-specific token rendering/parsing.
"""
import base64
import io
import math
import re
from decimal import Decimal, InvalidOperation
import json
import os
import time
import uuid
from functools import lru_cache
from importlib.metadata import version
from .interpretability.provenance import capture_prompt, capture_logprobs, renderer_provenance

BASE_MODEL = "Qwen/Qwen3.8-27B"
DEFAULT_MODEL = BASE_MODEL + ":peft:262144"
CONTEXTS = {BASE_MODEL: 65536, DEFAULT_MODEL: 262144}
RENDERERS = {"xhigh": "qwen3_8_xhigh_reasoning", "none": "qwen3_8_disable_thinking"}


def sdk_versions():
    return {name: version(name) for name in ("tinker", "tinker-cookbook", "transformers")}


def context_size(model):
    if model not in CONTEXTS:
        raise ValueError("Tinker adapter supports Qwen3.8-27B (64K or 256K) only")
    return CONTEXTS[model]


def reasoning_profile(thinking):
    return {"reasoning_effort": "xhigh" if thinking else "none"}


def cookbook_messages(payload, renderer, tool_call_type):
    """Translate only the existing harness messages; no extra history or cues."""
    from PIL import Image

    messages = payload["messages"]
    if not messages or messages[0]["role"] != "system":
        raise ValueError("Expected the harness system message")
    tools = [{k: t["function"][k] for k in ("name", "description", "parameters")}
             for t in payload["tools"]]
    converted = renderer.create_conversation_prefix_with_tools(
        tools, system_prompt=messages[0]["content"])
    names = {}
    images = 0
    for original in messages[1:]:
        role = original["role"]
        content = original.get("content")
        item = {"role": role, "content": "" if content is None else content}
        if isinstance(content, list):
            parts = []
            for part in content:
                if part["type"] == "text":
                    parts.append({"type": "text", "text": part["text"]})
                elif part["type"] == "image_url":
                    url = part["image_url"]["url"]
                    prefix = "data:image/png;base64,"
                    if not url.startswith(prefix):
                        raise ValueError("Expected an inline PNG observation")
                    with Image.open(io.BytesIO(base64.b64decode(url[len(prefix):], validate=True))) as image:
                        if image.format != "PNG":
                            raise ValueError("Observation is not a PNG")
                        parts.append({"type": "image", "image": image.convert("RGB")})
                    images += 1
                else:
                    raise ValueError("Unsupported multimodal content part")
            item["content"] = parts
        if original.get("tool_calls"):
            item["tool_calls"] = [tool_call_type.model_validate(call) for call in original["tool_calls"]]
            for call in original["tool_calls"]:
                names[call["id"]] = call["function"]["name"]
        if role == "tool":
            call_id = original["tool_call_id"]
            item.update(tool_call_id=call_id, name=names[call_id])
        converted.append(item)
    if images != 1:
        raise ValueError("Expected exactly one current screenshot, as in the REST harness")
    return converted


# These are browser lexical inputs, not generic coercions of model output.
_LEXICAL_FIELDS = {"browser_type_text": "text", "browser_fill_field": "text",
                   "browser_press_key": "key"}
_NUMERIC_LEXEME = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _xml_parameters(decoded, name):
    """Read exactly one complete Qwen XML call; never infer missing values."""
    blocks = re.findall(r"<tool_call>(.*?)</tool_call>", decoded, re.S)
    if len(blocks) != 1 or decoded.count("<tool_call>") != 1 or decoded.count("</tool_call>") != 1:
        return None
    fn = re.fullmatch(r"\s*<function=([^<>]+)>(.*?)</function>\s*", blocks[0], re.S)
    if not fn or fn[1] != name:
        return None
    body, fields, end = fn[2], {}, 0
    for match in re.finditer(r"<parameter=([^<>]+)>(.*?)</parameter>", body, re.S):
        if body[end:match.start()].strip() or match[1] in fields:
            return None
        value = match[2]
        # Qwen uses a newline delimiter around parameter bodies. Preserve
        # everything else, including leading zeros, trailing decimal zeros.
        if value.startswith("\n") and value.endswith("\n"):
            value = value[1:-1]
        fields[match[1]] = value
        end = match.end()
    return fields if not body[end:].strip() else None


def normalize_numeric_text(entry, tools, tokenizer, tokens):
    """Repair only a proven lexical number->string conversion by the renderer.

    The actual tool schema is authoritative. A complete matching raw XML
    parameter and equal numeric meaning must corroborate the parsed value.
    Never stringify arbitrary JSON, guess a lost representation, or repair
    malformed or multiple calls. Return original on every ambiguous case.
    """
    fn = entry.get("function", {})
    name = fn.get("name")
    field = _LEXICAL_FIELDS.get(name)
    if not field or entry.get("type") != "function":
        return entry, None
    try:
        args = json.loads(fn["arguments"])
    except (KeyError, ValueError, TypeError):
        return entry, None
    if not isinstance(args, dict) or type(args.get(field)) not in (int, float):
        return entry, None
    original = fn["arguments"]
    report = {"policy": "qwen-xml-lexical-v1", "tool": name, "field": field,
              "renderer_arguments": original, "status": "unresolved"}
    def reject(reason):
        return entry, {**report, "reason": reason}
    schemas = [t.get("function", {}).get("parameters", {}) for t in (tools or [])
               if t.get("function", {}).get("name") == name]
    if len(schemas) != 1:
        return reject("schema_unavailable")
    schema = schemas[0]
    props = schema.get("properties", {})
    if (set(args) != set(props) or set(args) != set(schema.get("required", []))
            or props.get(field, {}).get("type") != "string"
            or any(k != field and (props[k].get("type") != "string" or not isinstance(v, str))
                   for k, v in args.items())):
        return reject("schema_mismatch")
    value = args[field]
    if type(value) is float and not math.isfinite(value):
        return reject("nonfinite")
    if tokenizer is None:
        return reject("tokenizer_unavailable")
    try:
        decoded = tokenizer.decode(tokens, skip_special_tokens=False,
                                   clean_up_tokenization_spaces=False)
    except (ValueError, TypeError, AttributeError):
        return reject("decode_failed")
    raw = _xml_parameters(decoded, name)
    if raw is None or set(raw) != set(args):
        return reject("raw_xml_not_unique_or_complete")
    lexical = raw[field]
    # Deliberately narrow: only numeric text, never arbitrary string recovery.
    if len(lexical) > 256 or not _NUMERIC_LEXEME.fullmatch(lexical):
        return reject("not_plain_numeric_lexeme")
    if name == "browser_press_key" and not re.fullmatch(r"[0-9]", lexical):
        return reject("not_single_digit_key")
    try:
        if Decimal(lexical) != Decimal(str(value)):
            return reject("numeric_meaning_mismatch")
    except (InvalidOperation, ValueError):
        return reject("numeric_meaning_mismatch")
    args[field] = lexical
    normalized = json.dumps(args, ensure_ascii=False)
    return {**entry, "function": {**fn, "arguments": normalized}}, {
        **report, "status": "restored", "lexical_value": lexical,
        "normalized_arguments": normalized}


def normalize_response(model, renderer_name, parsed, clean, sequence, prompt_tokens,
                       *, tools=None, tokenizer=None):
    """Do not execute partial, malformed, or multiple calls (harness checks latter)."""
    content = parsed.get("content", "")
    if isinstance(content, str):
        text, reasoning = content, ""
    else:
        text = "".join(part["text"] for part in content if part["type"] == "text")
        reasoning = "".join(part["thinking"] for part in content if part["type"] == "thinking")
    calls = []
    for call in parsed.get("tool_calls", []):
        entry = call.model_dump()
        # Qwen's XML format has no call IDs. Create IDs solely for transport
        # correlation. Lexical conversion below is separately audited.
        entry["id"] = entry.get("id") or "call_" + uuid.uuid4().hex
        calls.append(entry)
    malformed = parsed.get("unparsed_tool_calls") or []
    finish = ("length" if sequence.stop_reason == "length" else
              "malformed" if sequence.stop_reason != "stop" or not clean or malformed else
              "tool_calls" if calls else "stop")
    normalization = None
    if finish == "tool_calls" and len(calls) == 1:
        calls[0], normalization = normalize_numeric_text(
            calls[0], tools, tokenizer, sequence.tokens)
    completion_tokens = len(sequence.tokens)
    return {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": text,
                                 "reasoning_content": reasoning, "tool_calls": calls},
                     "finish_reason": finish}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                  "total_tokens": prompt_tokens + completion_tokens},
        "tinker": {"renderer": renderer_name, "stop_reason": sequence.stop_reason,
                   "clean_parse": clean, "sampled_token_ids": list(sequence.tokens),
                   "unparsed_tool_calls": [item.model_dump() for item in malformed],
                   "argument_normalization": normalization},
    }


class TinkerBackend:
    def __init__(self, model):
        self.model = model
        self.context = context_size(model)
        if not os.environ.get("TINKER_API_KEY"):
            raise ValueError("Set TINKER_API_KEY before running Tinker inference")
        import tinker
        from tinker_cookbook import renderers
        from tinker_cookbook.renderers import ToolCall
        from tinker_cookbook.tokenizer_utils import get_tokenizer
        from tinker_cookbook.image_processing_utils import get_image_processor

        self.tool_call_type = ToolCall
        self.params = tinker.SamplingParams
        tokenizer = get_tokenizer(BASE_MODEL)
        self.tokenizer = tokenizer
        processor = get_image_processor(BASE_MODEL)
        self.provenance = renderer_provenance(tokenizer, processor)
        self.renderers = {
            effort: renderers.get_renderer(name, tokenizer, image_processor=processor,
                                           model_name=BASE_MODEL)
            for effort, name in RENDERERS.items()
        }
        self.service = tinker.ServiceClient()
        self.client = self.service.create_sampling_client(base_model=model).result(timeout=120)

    def complete(self, payload, timeout):
        start = time.monotonic()
        effort = payload.get("reasoning_effort")
        if effort not in RENDERERS or payload["model"] != self.model:
            raise ValueError("Unexpected Tinker model/reasoning profile")
        renderer = self.renderers[effort]
        messages = cookbook_messages(payload, renderer, self.tool_call_type)
        prompt = renderer.build_generation_prompt(messages)
        # Fail closed if a renderer silently drops the image.
        if not any(getattr(chunk, "type", None) in ("image", "image_asset_pointer")
                   for chunk in prompt.chunks):
            raise ValueError("Rendered Tinker prompt has no image chunk")
        prompt_tokens = prompt.length
        max_tokens = payload["max_tokens"]
        if prompt_tokens + max_tokens > self.context:
            raise ValueError(f"Tinker context exceeded: {prompt_tokens}+{max_tokens}>{self.context}")
        params = self.params(max_tokens=max_tokens, temperature=payload["temperature"],
                             stop=renderer.get_stop_sequences())
        remaining = timeout - (time.monotonic() - start)
        if remaining <= 0:
            raise TimeoutError("Deadline exhausted before Tinker submission")
        future = self.client.sample(prompt=prompt, num_samples=1, sampling_params=params)
        remaining = timeout - (time.monotonic() - start)
        if remaining <= 0:
            raise TimeoutError("Deadline exhausted after Tinker submission")
        result = future.result(timeout=remaining)
        if len(result.sequences) != 1:
            raise ValueError("Expected exactly one sampled sequence")
        seq = result.sequences[0]
        # A length-limited or otherwise malformed response cannot take action.
        try:
            parsed, termination = renderer.parse_response(seq.tokens)
            clean = termination.is_clean if hasattr(termination, "is_clean") else termination is True
        except ValueError as exc:
            parsed, clean = {"content": "", "tool_calls": []}, False
            parse_error = str(exc)
        else:
            parse_error = None
        response = normalize_response(self.model, RENDERERS[effort], parsed, clean, seq, prompt_tokens,
                                      tools=payload["tools"], tokenizer=getattr(self, "tokenizer", None))
        response["tinker"]["rendered_input"] = capture_prompt(prompt)
        response["tinker"]["sampled_logprobs"] = capture_logprobs(seq)
        response["tinker"]["renderer_provenance"] = getattr(self, "provenance", None)
        if parse_error:
            response["tinker"]["parse_error"] = parse_error
        return response


@lru_cache(maxsize=1)
def get_backend(model):
    return TinkerBackend(model)

