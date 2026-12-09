"""Adapter contract tests with a fake SDK. No paid calls or tokenizer downloads."""
import base64
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
try:
    from PIL import Image
except ImportError:
    Image = None
from afterclick import tinker_backend as tb
from afterclick.workflow_study import TOOLS, TOOL_NAMES, parse, model, reasoning_options
from afterclick.workflow_catalog import BY_ID
from test_budget_visibility import World, Trace, settings


class FakeCall:
    def __init__(self, **data):
        self.data = data

    @classmethod
    def model_validate(cls, data):
        return cls(**data)

    def model_dump(self):
        return dict(self.data)


def make_call(name="link", arguments=None, id=None):
    return FakeCall(id=id, type="function", function={
        "name": TOOL_NAMES[name], "arguments": json.dumps(arguments or {"name": "Records"})})


def payload(effort="none"):
    buf = io.BytesIO()
    Image.new("RGB", (1100, 850), (23, 45, 67)).save(buf, format="PNG")
    return {"model": tb.DEFAULT_MODEL, "reasoning_effort": effort,
            "max_tokens": 4096, "temperature": 0, "tools": TOOLS,
            "messages": [{"role": "system", "content": "SYSTEM"},
                {"role": "user", "content": "Previous observation"},
                {"role": "assistant", "content": None, "tool_calls": [
                    make_call(id="prior").model_dump()]},
                {"role": "tool", "tool_call_id": "prior", "content": '{"result":"ok"}'},
                {"role": "user", "content": [
                    {"type": "text", "text": "Current ARIA and countdown"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," +
                        base64.b64encode(buf.getvalue()).decode()}}]}]}


def backend(stop="stop", clean=True, parsed=None, context=262144, image=True):
    b = tb.TinkerBackend.__new__(tb.TinkerBackend)
    b.model = tb.DEFAULT_MODEL
    b.context = context
    b.tool_call_type = FakeCall
    b.params = Mock(side_effect=lambda **k: k)
    b.client = Mock()
    seq = SimpleNamespace(stop_reason=stop, tokens=[11, 12, 13])
    b.client.sample.return_value.result.return_value = SimpleNamespace(sequences=[seq])
    b.renderers = {}
    for effort in tb.RENDERERS:
        r = Mock()
        r.create_conversation_prefix_with_tools.return_value = [{"role": "system", "content": "SYSTEM+tools"}]
        r.build_generation_prompt.return_value = SimpleNamespace(length=1000,
            chunks=[SimpleNamespace(type="image" if image else "encoded_text")])
        r.get_stop_sequences.return_value = [42]
        r.parse_response.return_value = (parsed or {"content": [
            {"type": "thinking", "thinking": "plan"}, {"type": "text", "text": ""}],
            "tool_calls": [make_call()]}, SimpleNamespace(is_clean=clean))
        b.renderers[effort] = r
    return b


@unittest.skipIf(Image is None, 'Install requirements-tinker.txt for optional adapter tests')
class TinkerTests(unittest.TestCase):
    def test_modes_and_history_and_pixels(self):
        b = backend()
        for effort in tb.RENDERERS:
            raw = b.complete(payload(effort), 30)
            self.assertEqual(raw["tinker"]["renderer"], tb.RENDERERS[effort])
            self.assertEqual(raw["usage"], dict(prompt_tokens=1000, completion_tokens=3, total_tokens=1003))
            self.assertEqual(parse(raw)[0], {"action": "link", "name": "Records"})
            r = b.renderers[effort]
            tools = r.create_conversation_prefix_with_tools.call_args.args[0]
            self.assertEqual(len(tools), len(TOOLS))
            self.assertNotIn("strict", tools[0])
            messages = r.build_generation_prompt.call_args.args[0]
            self.assertEqual(messages[2]["tool_calls"][0].data["id"], "prior")
            self.assertEqual(messages[3]["name"], TOOL_NAMES["link"])
            parts = messages[-1]["content"]
            self.assertEqual(parts[0]["text"], "Current ARIA and countdown")
            self.assertEqual(parts[1]["image"].size, (1100, 850))
            self.assertEqual(parts[1]["image"].getpixel((0, 0)), (23, 45, 67))
            self.assertEqual(raw["choices"][0]["message"]["reasoning_content"], "plan")
            self.assertNotIn("reasoning_tokens", raw["usage"])
            self.assertEqual(b.client.sample.call_args.kwargs["num_samples"], 1)

    def test_rejects_length_malformed_and_multiple(self):
        for b in (backend(stop="length"), backend(clean=False),
                  backend(parsed={"content": "not a valid call", "unparsed_tool_calls": [
                      FakeCall(raw_text="bad", error="malformed")]}),
                  backend(parsed={"content": "", "tool_calls": [make_call(), make_call()]})):
            with self.assertRaises(ValueError):
                parse(b.complete(payload(), 30))

    def test_lexical_restoration_preserves_exact_original_digits(self):
        for action, field, value, lexical in (
            ("type", "text", 206, "0206"),
            ("type", "text", 206.0, "206.00"),
            ("fill", "text", 206, "206"),
            ("press", "key", 2, "2"),
        ):
            args = {field: value}
            if action == "fill":
                args["label"] = "Room number"
            b = backend(parsed={"content": "", "tool_calls": [make_call(action, args)]})
            body = "".join(f"<parameter={k}>\n{lexical if k == field else v}\n</parameter>\n"
                           for k, v in args.items())
            b.tokenizer = Mock()
            b.tokenizer.decode.return_value = (
                f"<tool_call>\n<function={TOOL_NAMES[action]}>\n{body}</function>\n</tool_call>")
            raw = b.complete(payload(), 30)
            self.assertEqual(parse(raw)[0][field], lexical)
            audit = raw["tinker"]["argument_normalization"]
            self.assertEqual(audit["status"], "restored")
            self.assertEqual(json.loads(audit["renderer_arguments"]), args)
            self.assertEqual(json.loads(audit["normalized_arguments"])[field], lexical)

    def test_lexical_restoration_fails_closed(self):
        for action, field, value, lexical, close in (
            ("type", "text", 206, "207", True),
            ("type", "text", 206, "206", False),
            ("type", "text", 206, "206\nextra", True),
            ("press", "key", 12, "12", True),
            ("type", "text", True, "1", True),
            ("type", "text", None, "0", True),
            ("type", "text", [], "0", True),
        ):
            b = backend(parsed={"content": "", "tool_calls": [make_call(action, {field: value})]})
            b.tokenizer = Mock()
            b.tokenizer.decode.return_value = (
                f"<tool_call><function={TOOL_NAMES[action]}><parameter={field}>{lexical}</parameter></function>"
                + ("</tool_call>" if close else ""))
            raw = b.complete(payload(), 30)
            with self.assertRaises(ValueError):
                parse(raw)

    def test_lexical_restoration_does_not_repair_multiple_or_numeric_coordinates(self):
        b = backend(parsed={"content": "", "tool_calls": [
            make_call("type", {"text": 206}), make_call("type", {"text": 206})]})
        b.tokenizer = Mock()
        raw = b.complete(payload(), 30)
        with self.assertRaises(ValueError):
            parse(raw)
        b.tokenizer.decode.assert_not_called()
        b = backend(parsed={"content": "", "tool_calls": [make_call("click", {"x": "12", "y": 33})]})
        b.tokenizer = Mock()
        with self.assertRaises(ValueError):
            parse(b.complete(payload(), 30))
        b.tokenizer.decode.assert_not_called()

    def test_refuses_missing_image_and_context_overflow_before_sampling(self):
        for b in (backend(image=False), backend(context=5000)):
            with self.assertRaises(ValueError):
                b.complete(payload(), 30)
            b.client.sample.assert_not_called()

    def test_timeout_not_retried(self):
        b = backend()
        b.client.sample.return_value.result.side_effect = TimeoutError("timeout")
        with self.assertRaises(TimeoutError):
            b.complete(payload(), 2)
        b.client.sample.assert_called_once()
        self.assertLessEqual(b.client.sample.return_value.result.call_args.kwargs["timeout"], 2)

    def test_harness_routes_and_hard_deadline(self):
        w, a = World(), settings("countdown")
        a.model, a.backend = tb.DEFAULT_MODEL, "tinker"
        for thinking in (False, True):
            a.thinking = thinking
            self.assertEqual(reasoning_options(a), tb.reasoning_profile(thinking))
        def late(*args):
            w.elapsed = 81
            return tb.normalize_response(a.model, tb.RENDERERS["xhigh"],
                {"content": "", "tool_calls": [make_call()]}, True,
                SimpleNamespace(stop_reason="stop", tokens=[1]), 10)
        tr = Trace(w)
        with patch.object(tb, "get_backend", return_value=SimpleNamespace(complete=late)):
            reason, _, _ = model(tr, BY_ID["B01"], a, w)
        self.assertEqual(reason, "time_limit")
        self.assertEqual(w.elapsed, 81)  # no action after deadline

    def test_no_call_final_response(self):
        b = backend(parsed={"content": [{"type": "text", "text": "Done"}]})
        self.assertEqual(parse(b.complete(payload(), 30))[0], {"action": "finish", "message": "Done"})


if __name__ == "__main__":
    unittest.main()

