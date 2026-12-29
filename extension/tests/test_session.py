import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import slices
if __package__:
    from . import test_review
else:
    import test_review


class SessionBudget(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        self.thread = "11111111-1111-1111-1111-111111111111"
        self.log = Path("sessions/2026/12/29") / f"rollout-example-{self.thread}.jsonl"
        self.log.parent.mkdir(parents=True)
        os.environ.update(CODEX_HOME=str(Path.cwd()), CODEX_THREAD_ID=self.thread)
        self.record("turn_context", model="active", effort="medium")
        self.record("event_msg", type="token_count", info={
            "model_context_window": 32768, "last_token_usage": {"total_tokens": 1100},
            "total_token_usage": {"total_tokens": 999999}})

    def record(self, kind, **payload):
        with self.log.open("a") as out:
            print(json.dumps(dict(type=kind, payload=payload)), file=out)

    def test_codex_observed_window_and_usage(self):
        result = json.loads(self.invoke("--budget", "--explain"))
        self.assertEqual(result["model"], "active")
        self.assertEqual(result["reasoning_effort"], "medium")
        self.assertEqual(result["effective_ctx"], 32768)
        self.assertEqual(result["available_ctx"], 32768 - 4096 - 1100)
        self.assertEqual(result["slice_budget"], 983)
        self.assertEqual(result["tokenizer"], "utf8-bytes-estimate")
        self.assertIsNone(result["server_slot_ctx"])
        menu = json.loads(self.invoke("--review"))
        self.assertIn("Return a book", self.invoke("--page", 1, "--review-id", menu["review_id"]))
        self.invoke("--task", "resume")
        slices.endpoint.assert_not_called()

    def test_no_stale_model_or_fallback(self):
        self.record("turn_context", model="other")
        self.invoke("--budget", reject=True)
        os.environ["CODEX_THREAD_ID"] = "../../*"
        self.invoke("--review", reject=True)
        slices.endpoint.assert_not_called()

    def test_context_pressure_and_reserve(self):
        del os.environ["CODEX_THREAD_ID"]
        with patch.dict(os.environ, SPEC_SLICES_CONTEXT=json.dumps(
                dict(model="new", harness="external", window=65536, used=9000, output=4000, reserve=7500))):
            result = json.loads(self.invoke("--budget", "--window", 20000, "--reserve", 1))
            self.assertEqual(result["available_ctx"], 3500)
            self.assertEqual(result["harness_reserve"], 7500)
            self.invoke("--budget", "--window", 17000, reject=True)
            self.invoke("--budget", "--model", "wrong", reject=True)
            self.assertEqual(json.loads(self.invoke("--schedule"))["mode"], "serial")
        slices.endpoint.assert_not_called()

    def test_remote_pi(self):
        with patch.dict(os.environ, SPEC_SLICES_PI=json.dumps(
                dict(model="cloud", window=8192, output=1024, used=10, url=""))):
            result = json.loads(self.invoke("--budget"))
            self.assertEqual(result["available_ctx"], 8192 - 3072 - 10)
            self.assertEqual(result["harness"], "Pi session")
        slices.endpoint.assert_not_called()

    def test_invalid_host_context(self):
        del os.environ["CODEX_THREAD_ID"]
        for data in ([], {}, dict(model="x", window=True), dict(model="x", window=32768, used=-1),
                     dict(model="x", window=8192, url="https://example.org")):
            with patch.dict(os.environ, SPEC_SLICES_CONTEXT=json.dumps(data)):
                self.invoke("--review", reject=True)
        slices.endpoint.assert_not_called()

    def test_live_session_wins_over_endpoint(self):
        self.assertEqual(json.loads(self.invoke("--budget", "--url", "http://localhost:8080"))["effective_ctx"], 32768)
        slices.endpoint.assert_not_called()

    def test_host_selected_local_model_is_checked(self):
        del os.environ["CODEX_THREAD_ID"]
        profile = dict(model="fixture", window=32768, used=30, tokenizer_url="http://localhost:9000/v1")
        with patch.dict(os.environ, SPEC_SLICES_CONTEXT=json.dumps(profile)):
            result = json.loads(self.invoke("--budget", "--url", "http://localhost:8080"))
            self.assertEqual(result["effective_ctx"], 8192)
            self.assertEqual(slices.endpoint.call_args.args, ("http://localhost:9000", "fixture"))

    def test_host_switch_and_review_invalidation(self):
        del os.environ["CODEX_THREAD_ID"]
        path = Path.cwd() / "active.json"
        os.environ["SPEC_SLICES_CONTEXT_FILE"] = str(path)
        path.write_text(json.dumps(dict(model="claude-example", window=32000, used=1300)))
        menu = json.loads(self.invoke("--review", "--keep-originals"))
        self.assertEqual(menu["model"], "claude-example")
        path.write_text(json.dumps(dict(model="gemini-example", window=64000, used=500)))
        budget = json.loads(self.invoke("--budget"))
        self.assertEqual((budget["model"], budget["used_tokens"]), ("gemini-example", 500))
        self.invoke("--page", 1, "--review-id", menu["review_id"], reject=True)
        slices.endpoint.assert_not_called()

    def test_no_implicit_server(self):
        with patch.dict(os.environ, {}, clear=True):
            self.invoke("--budget", reject=True)
            result = json.loads(self.invoke("--budget", "--model", "arbitrary", "--window", 8192))
            self.assertEqual(result["model"], "arbitrary")
            self.assertIsNone(result["available_ctx"])
        slices.endpoint.assert_not_called()

    def test_changed_measurement_stops_publication(self):
        original = self.tasks.read_bytes()
        with patch("scripts.session.codex", side_effect=[
                dict(model="a", window=32768, used=100),
                dict(model="b", window=32768, used=200)]):
            self.invoke("--review", reject=True)
        self.assertEqual(self.tasks.read_bytes(), original)

    def test_nested_harness_uses_innermost_selection(self):
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(dict(model="stale", window=8000))
        pi = dict(model="selected-local", window=16384, output=1000, url="", parentCodex=self.thread)
        os.environ["SPEC_SLICES_PI"] = json.dumps(pi)
        self.assertEqual(json.loads(self.invoke("--budget"))["model"], "selected-local")
        os.environ["SPEC_SLICES_PI"] = json.dumps(dict(pi, parentCodex=None))
        self.assertEqual(json.loads(self.invoke("--budget"))["model"], "active")
        slices.endpoint.assert_not_called()

    def test_mixed_usage_cannot_understate_occupancy(self):
        os.environ["SPEC_SLICES_USED"] = "0"
        self.assertEqual(json.loads(self.invoke("--budget"))["used_tokens"], 1100)
        self.assertEqual(json.loads(self.invoke("--budget", "--used", 1200))["used_tokens"], 1200)
        os.environ["SPEC_SLICES_PI"] = json.dumps(
            dict(model="busy", window=16384, used=16000, output=512, url=""))
        self.invoke("--budget", "--used", 0, reject=True)
        slices.endpoint.assert_not_called()
