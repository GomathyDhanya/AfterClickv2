"""Native multimodal Tinker sampling, adapted to the existing response contract.

No network calls at import time. All application actions and evaluation remain
in workflow_study. The Cookbook owns model-specific token rendering/parsing.
"""
import base64
import io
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


def normalize_response(model, renderer_name, parsed, clean, sequence, prompt_tokens):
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
        # correlation; no action names/arguments are repaired or coerced here.
        entry["id"] = entry.get("id") or "call_" + uuid.uuid4().hex
        calls.append(entry)
    malformed = parsed.get("unparsed_tool_calls") or []
    finish = ("length" if sequence.stop_reason == "length" else
              "malformed" if sequence.stop_reason != "stop" or not clean or malformed else
              "tool_calls" if calls else "stop")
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
                   "unparsed_tool_calls": [item.model_dump() for item in malformed]},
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
        response = normalize_response(self.model, RENDERERS[effort], parsed, clean, seq, prompt_tokens)
        response["tinker"]["rendered_input"] = capture_prompt(prompt)
        response["tinker"]["sampled_logprobs"] = capture_logprobs(seq)
        response["tinker"]["renderer_provenance"] = getattr(self, "provenance", None)
        if parse_error:
            response["tinker"]["parse_error"] = parse_error
        return response


@lru_cache(maxsize=1)
def get_backend(model):
    return TinkerBackend(model)
