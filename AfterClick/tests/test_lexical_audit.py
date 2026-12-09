import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from afterclick.interpretability.lexical_audit import audit


class LexicalAuditTests(unittest.TestCase):
    def test_audit_acceptance_and_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace = root / "browser_events.jsonl"
            refs = root / "rejections.jsonl"
            rows = []
            with trace.open("w") as f:
                for idx in range(1, 3):
                    call = {"id": "one", "type": "function", "function":
                            {"name": "browser_type_text", "arguments": '{"text":206}'}}
                    raw = {"choices": [{"finish_reason": "tool_calls",
                           "message": {"tool_calls": [call]}}],
                           "tinker": {"clean_parse": True, "stop_reason": "stop",
                                      "sampled_token_ids": [idx]}}
                    f.write(json.dumps({"kind": "model_end", "observation_id": str(idx),
                                        "response": raw}) + "\n")
                    rows.append({"episode": "A02/test", "trace": trace.name,
                                 "response_line": idx, "observation_id": str(idx),
                                 "error_category": "argument_type"})
            refs.write_text("".join(json.dumps(r)+"\n" for r in rows))
            tok = Mock()
            tok.decode.side_effect = [
                "<tool_call><function=browser_type_text><parameter=text>0206</parameter></function></tool_call>",
                "<tool_call><function=browser_type_text><parameter=text>207</parameter></function></tool_call>"]
            result = audit(root, refs, tok)
            self.assertEqual(result["counts"]["checked"], 2)
            self.assertEqual(result["counts"]["strict_parser_accepts"], 1)
            self.assertEqual(result["counts"]["still_rejected"], 1)
            self.assertEqual(result["unresolved_reasons"], {"numeric_meaning_mismatch": 1})
