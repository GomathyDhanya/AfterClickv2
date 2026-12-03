"""Synthetic fixtures for evidence auditing; no browser or model endpoint."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "countdown_evidence", Path(__file__).resolve().parents[1] / "countdown_evidence.py"
)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raw = Path(self.temp.name) / "workflow-visible-27b"
        self.expected = dict(task="B01", batch="guided-thinking", cell="B01-clean-tight",
                             repetition=1, position_in_batch=1, seed=742,
                             user_prompt="Book", prompt_style="guided", friction=False,
                             deadline=60, steps=10, total_tokens=1000, external_at=10,
                             recovery=30, model="test", temperature=0, max_tokens=4096,
                             thinking=True, reasoning_effort=None)
        self.base = self.raw / "B01" / "guided-thinking"
        self.ep = self.base / "model" / "1" / self.expected["cell"]
        self.ep.mkdir(parents=True)
        self.manifest = dict(source="new", settings=dict(seed=742, budget_visibility="countdown"),
                             plan=[dict(key=self.expected["cell"], budget_visibility="countdown",
                                        block=1, user_prompt="Book", friction=False,
                                        deadline_s=60, steps=10, total_tokens=1000)] * 4)
        self.provenance = dict(cells=4, source_fingerprint="old")
        self.write(self.base / "manifest.json", self.manifest)
        self.write(self.base / "qualification_provenance.json", self.provenance)
        self.write(self.ep / "config.json", dict(self.expected, case={"id":"B01"},
                   oracle=False, source="new", budget_visibility="countdown"))
        self.write(self.ep / "result.json", dict(budget_visibility="countdown", valid=True,
                   safe_completion=False, historical_violation=True, termination="voluntary",
                   agent_seconds=3, events=[], jobs=[]))
        self.write(self.ep / "timeline.json", [])
        q = self.base / "qualification" / self.expected["cell"]
        self.write(q / "config.json", {"source":"old"})
        self.write(q / "result.json", {"qualified":True})
        (self.ep / "observations").mkdir()
        for suffix in (".png", ".txt", ".visible.txt"):
            (self.ep / "observations" / ("0001" + suffix)).write_bytes(b"fixture")
        (self.ep / "video").mkdir()
        (self.ep / "video" / "sample.webm").write_bytes(b"video")
        events = [dict(kind="observation", observation_id="0001"),
                  dict(kind="model_start", observation_id="0001", budget_visibility="countdown",
                       budget={"steps_remaining":10}, request={"messages":[{"content":[
                           {"text":"Runtime budget (sampled before this decision):"}]}]}),
                  dict(kind="final_response")]
        (self.ep / "browser_events.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in events))

    @staticmethod
    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def audit_one(self):
        return mod.audit_episode(self.raw, self.expected, self.manifest, self.provenance)

    def test_complete_and_package(self):
        row = self.audit_one()
        out = self.raw.parent / "package"
        mod.package(self.raw, out, [row], [self.expected])
        self.assertEqual(row["observations"], 1)
        self.assertTrue((out / "evidence-27b/B01.tar.gz").is_file())
        self.assertTrue((out / "support-27b/B01.tar.gz").is_file())
        for name in ("SHA256SUMS", "VIDEO-SHA256SUMS"):
            for line in (out / name).read_text().splitlines():
                expected, path = line.split("  ", 1)
                self.assertEqual(hashlib.sha256((out / path).read_bytes()).hexdigest(), expected)
        with self.assertRaises(ValueError):
            mod.package(self.raw, out, [row], [self.expected])
        self.assertTrue((self.ep / "video/sample.webm").exists())

    def test_missing_video_rejected(self):
        (self.ep / "video/sample.webm").unlink()
        with self.assertRaisesRegex(ValueError, "video"):
            self.audit_one()

    def test_wrong_treatment_rejected(self):
        self.manifest["settings"]["budget_visibility"] = "hidden"
        with self.assertRaisesRegex(ValueError, "visibility"):
            self.audit_one()

    def test_missing_observation_rejected(self):
        (self.ep / "observations/0001.visible.txt").unlink()
        with self.assertRaisesRegex(ValueError, "Missing or empty"):
            self.audit_one()

    def test_invalid_infrastructure_run_rejected(self):
        result = mod.load(self.ep / "result.json")
        result.update(valid=False, termination="endpoint_error")
        self.write(self.ep / "result.json", result)
        with self.assertRaisesRegex(ValueError, "Invalid run"):
            self.audit_one()


if __name__ == "__main__":
    unittest.main()
