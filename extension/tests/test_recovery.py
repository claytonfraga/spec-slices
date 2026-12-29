"""Replay the T045.3/T045.4 budget interruption without a model or a host."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts import slices
import test_units


class ContextRecoveryTests(unittest.TestCase):
    invoke = test_units.TaskViews.invoke

    def setUp(self):
        test_units.TaskViews.setUp(self)
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / "state")
        self.window = 98304
        self.tasks.write_text("- [ ] T045 [US1] Acceptance\n")
        self.units.write_text(json.dumps({"T045": [[f"Scenario C{i:02}", "Check browser matrix"] for i in range(1, 9)]}))
        self.evidence = Path("result.txt")
        self.evidence.write_text("Four runs passed on this candidate")
        self.selector = ["--task", "resume", "--after", "T045.4", "--evidence", str(self.evidence),
                         "--context-session", "session-1", "--reserve", "34816", "--limit", "1800"]
        plan = {"T045.4": [{"id": "browser", "argv": [sys.executable, "-c",
                 "with open('checks-ran', 'a') as out: out.write('1')"]}]}
        self.tasks.with_name("unit-checks.json").write_text(json.dumps(plan))
        digest = json.loads(self.invoke("--check-plan"))["sha256"]
        self.invoke("--approve-checks", digest)

    def pressure(self, *args):
        std, err = StringIO(), StringIO()
        with patch.object(sys, "argv", ["slices.py", "--quiet", *args]), redirect_stdout(std), redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                slices.main()
        self.assertEqual((caught.exception.code, std.getvalue()), (75, ""))
        return json.loads(err.getvalue().splitlines()[-1])

    def test_recovered_work_order_and_verified_retry_are_idempotent(self):
        result = self.pressure(*self.selector, "--used", "63595")
        self.assertEqual(result["context"], dict(effective_ctx=98304, used_tokens=63595,
                                                reserve_budget=34816, available=-108, minimum=1))
        self.assertEqual((result["task"], result["unit"]), ("T045", "T045.4"))
        self.assertFalse(Path("checks-ran").exists())
        retry = [*self.selector, "--retry-context", result["attempt"]]
        unknown = self.pressure(*retry)
        self.assertEqual(unknown["attempt"], result["attempt"])
        self.assertIsNone(unknown["context"]["used_tokens"])
        self.assertFalse(Path("checks-ran").exists())
        for _ in range(2):
            packet = json.loads(self.invoke(*retry, "--used", "26599"))
            self.assertEqual(packet["unit"], "T045.5")
        self.assertEqual(Path("checks-ran").read_text(), "1")
        self.assertIn("- [ ] T045", self.tasks.read_text())

    def test_refuses_changed_evidence_session_or_plan(self):
        first = self.pressure(*self.selector, "--used", "63595")
        retry = [*self.selector, "--retry-context", first["attempt"], "--used", "26599"]
        self.invoke(*retry, "--context-session", "other", reject=True)
        self.evidence.write_text("Different evidence")
        self.invoke(*retry, reject=True)
        self.evidence.write_text("Four runs passed on this candidate")
        self.tasks.with_name("unit-checks.json").write_text('{"T045.4":[{"id":"different","argv":["false"]}]}')
        self.invoke(*retry, reject=True)
        self.assertFalse(Path("checks-ran").exists())

    def test_creates_private_state_without_a_verification_plan(self):
        import shutil
        shutil.rmtree(os.environ["XDG_STATE_HOME"])
        self.tasks.with_name("unit-checks.json").unlink()
        request = self.pressure(*self.selector, "--used", "63595")
        response = self.invoke(*self.selector, "--retry-context", request["attempt"], "--used", "26599")
        self.assertEqual(json.loads(response)["unit"], "T045.5")
        self.assertFalse(Path("checks-ran").exists())

    def test_rejects_evidence_that_changes_during_the_check(self):
        step = {"T045.4": [{"id": "changes-evidence", "argv": [sys.executable, "-c",
                "from pathlib import Path; Path('result.txt').write_text('changed during verification')"]}]}
        self.tasks.with_name("unit-checks.json").write_text(json.dumps(step))
        self.invoke("--approve-checks", json.loads(self.invoke("--check-plan"))["sha256"])
        request = self.pressure(*self.selector, "--used", "63595")
        stdout = StringIO()
        with patch.object(sys, "argv", ["slices.py", *self.selector, "--used", "26599",
                                        "--retry-context", request["attempt"]]), \
                redirect_stdout(stdout), redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                slices.main()
        failure = json.loads(stdout.getvalue())
        self.assertEqual(failure["status"], "changed_inputs")
        self.assertNotIn("action", failure)
        self.assertNotIn("sources", failure)
    def test_failed_verification_is_terminal_even_under_new_pressure(self):
        plan = {"T045.4": [{"id": "failed", "argv": [sys.executable, "-c", "raise SystemExit(7)"]}]}
        self.tasks.with_name("unit-checks.json").write_text(json.dumps(plan))
        self.invoke("--approve-checks", json.loads(self.invoke("--check-plan"))["sha256"])
        request = self.pressure(*self.selector, "--used", "63595")
        with patch.object(sys, "argv", ["slices.py", *self.selector, "--used", "26599",
                                        "--retry-context", request["attempt"]]), \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                slices.main()
        with patch.object(sys, "argv", ["slices.py", *self.selector, "--used", "63595"]):
            with self.assertRaisesRegex(ValueError, "saved verification failed"):
                slices.main()

    def test_packet_pressure_differs_from_intrinsic_limit(self):
        result = self.pressure(*self.selector, "--used", "63400")
        self.assertGreater(result["context"]["packet_tokens"], result["context"]["slice_budget"])
        self.assertEqual(json.loads(self.invoke(*self.selector, "--retry-context", result["attempt"],
                                                "--used", "2000"))["unit"], "T045.5")
        self.invoke(*self.selector, "--limit", "8", "--used", "2000", reject=True)
        self.assertEqual(Path("checks-ran").read_text(), "1")


if __name__ == "__main__":
    unittest.main()
