"""Synthetic host snapshots. Never contact a provider or start an agent."""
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


class WorkerTelemetry(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / "state")
        self.tasks.write_text("- [ ] T132 [US34] src/a.go\n- [ ] T068 [US34] src/b.go\n"
                              "- [ ] T075 [US23] src/c.go\n- [ ] T076 [US24] src/d.go\n")
        self.tasks.with_name("task-order.json").write_text('{"version":1,"mode":"pull"}')
        self.host = dict(model="selected", window=32768, used=1100)

    def plan(self, host, *args, command="--pull"):
        with patch.dict(os.environ, SPEC_SLICES_CONTEXT=json.dumps(host)):
            return json.loads(self.invoke(command, *args))

    def test_remote_capacity_and_explicit_ceilings(self):
        for name in ("Claude", "Gemini"):
            for count in (0, 1, 2, 3, 4, 10):
                with self.subTest(harness=name, count=count):
                    host = dict(self.host, harness=name, isolated_workers=count)
                    plan = self.plan(host)
                    self.assertEqual(plan["workers"], min(count, 4))
                    self.assertEqual(plan["telemetry"]["isolated_workers"], count)
                    self.assertEqual(plan, self.plan(host, command="--schedule"))
                    if count == 3:
                        self.assertEqual({a["task"] for a in plan["assignments"]}, {"T132", "T068", "T075"})
        self.assertEqual(self.plan(host, "--agent-workers", 0)["workers"], 0)
        self.assertEqual(self.plan(host, "--agent-workers", 2)["workers"], 2)
        self.assertEqual(self.plan(dict(host, infrastructure_workers=1))["workers"], 1)
        self.assertEqual(self.plan(dict(host, occupied_workers=8))["workers"], 2)
        self.assertEqual(self.plan(dict(host, available_workers=0))["workers"], 0)
        slices.endpoint.assert_not_called()

    def test_native_codex_and_pi_preserve_model_usage_and_context(self):
        extra = dict(isolated_workers=4, available_workers=3, occupied_workers=1, reserve=5200)
        with patch.dict(os.environ, CODEX_THREAD_ID="fixture"), patch("scripts.session.codex",
                return_value=dict(self.host, harness="Codex", effort="high")):
            plan = self.plan(extra)
            self.assertEqual(plan["model"], "selected")
            self.assertEqual(plan["budget"]["reasoning_effort"], "high")
            self.assertEqual(plan["workers"], 3)
            self.assertEqual(plan["budget"]["reserve_budget"], 5200)
            self.assertEqual(plan["budget"]["used_tokens"], 1100)
            self.assertEqual(self.plan(dict(extra, model="inherited"))["workers"], 0)
            self.assertEqual(self.plan(dict(extra, available_workers=0))["workers"], 0)
            pi = dict(self.host, url="", model="active-pi", reserve=6000, isolated_workers=3)
            with patch.dict(os.environ, SPEC_SLICES_PI=json.dumps(pi)):
                plan = self.plan(extra)
                self.assertEqual(plan["model"], "active-pi")
                self.assertEqual(plan["budget"]["reserve_budget"], 6000)
                self.assertEqual(plan["workers"], 2)
                self.assertEqual(self.plan(dict(extra, available_workers=0))["workers"], 0)
        slices.endpoint.assert_not_called()

    def test_local_pi_constrained_by_both_harness_and_server(self):
        pi = dict(self.host, model="fixture", url="http://localhost:9000/v1", output=1024)
        slots = [dict(is_processing=False, n_ctx=8192) for _ in range(4)]
        data = slots, dict(processing=0, deferred=0), dict(cpu=8, available_mib=16384, gpu_free_mib=2048)
        with patch.dict(os.environ, SPEC_SLICES_PI=json.dumps(pi)), patch("scripts.resources.collect", return_value=data):
            self.assertEqual(self.plan(dict(isolated_workers=8))["workers"], 4)
            self.assertEqual(self.plan(dict(isolated_workers=1))["workers"], 1)
            self.assertEqual(self.plan(dict(available_workers=0), "--isolated-runtime")["workers"], 0)
            slots.pop()
            self.assertEqual(self.plan(dict(isolated_workers=8))["workers"], 3)

    def test_missing_capacity_or_insufficient_budget_cannot_reserve(self):
        for host in (self.host, dict(self.host, used=None, isolated_workers=4),
                     dict(self.host, used=32000, isolated_workers=4), dict(available_workers=3)):
            plan = self.plan(host, "--worker-id", "idle")
            self.assertEqual(plan["workers"], 0)
            self.assertTrue(plan["reasons"])
            self.assertNotIn("reservation", plan)
        with patch.dict(os.environ, {}, clear=True):
            plan = json.loads(self.invoke("--schedule"))
            self.assertEqual(plan["workers"], 0)
            self.assertIn("No active model context", str(plan["reasons"]))
        self.assertFalse(Path("state").exists())
        slices.endpoint.assert_not_called()

    def test_explicit_host_parameters_can_receive_worker_counts(self):
        plan = self.plan(dict(available_workers=2), "--model", "host", "--window", 32000, "--used", 100)
        self.assertEqual((plan["model"], plan["workers"]), ("host", 2))
        with patch.dict(os.environ, SPEC_SLICES_CONTEXT_FILE=str(Path.cwd() / "missing.json")):
            plan = json.loads(self.invoke("--pull"))
            self.assertEqual(plan["workers"], 0)
            self.assertIn("SPEC_SLICES_CONTEXT_FILE", str(plan["reasons"]))
        slices.endpoint.assert_not_called()

    def test_revalidate_native_supplement_before_claim(self):
        pi = json.dumps(dict(self.host, url=""))
        with patch.dict(os.environ, SPEC_SLICES_PI=pi, SPEC_SLICES_CONTEXT_FILE="/fixture"), \
                patch("scripts.session.snapshot", side_effect=[dict(available_workers=3), dict(available_workers=0)]):
            self.invoke("--pull", "--worker-id", "alpha", reject=True)
        self.assertFalse(Path("state").exists())

    def test_claim_rechecks_selected_endpoint_and_worker_headroom(self):
        slots = [dict(is_processing=False, n_ctx=8192) for _ in range(4)]
        metrics = dict(processing=0, deferred=0)
        hardware = dict(cpu=8, available_mib=16384, gpu_free_mib=2048)
        samples = [(slots, metrics, hardware), (slots, dict(metrics, deferred=1), hardware)]
        with patch("scripts.resources.collect", side_effect=samples):
            self.invoke("--pull", "--isolated-runtime", "--worker-id", "alpha", "--used", 100, reject=True)
        self.assertFalse(Path("state").exists())

    def test_validated_capacity_values(self):
        for field in ("isolated_workers", "available_workers", "occupied_workers", "infrastructure_workers"):
            for bad in (True, -1, 0.5, "2"):
                with self.subTest(field=field, value=bad), patch.dict(os.environ,
                        SPEC_SLICES_CONTEXT=json.dumps(self.host | {field: bad})):
                    self.invoke("--pull", reject=True)
