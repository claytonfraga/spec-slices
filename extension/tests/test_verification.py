"""Exercise verification through the CLI, with commands and evidence on disk."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts import slices
if __package__:
    from . import test_review
else:
    import test_review


class VerificationCLI(unittest.TestCase):
    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        env = patch.dict(os.environ, XDG_STATE_HOME=str(Path.cwd() / "state"))
        env.start()
        self.addCleanup(env.stop)
        self.tasks.with_name("task-units.json").write_text('{"T010":[["Build","Run tests"]]}')
        self.config = self.tasks.with_name("unit-checks.json")
        Path("proof").write_text("Candidate evidence")
        Path("source").write_text("Input")
        self.advance = ("--task", "resume", "--after", "T010.1", "--evidence", "proof")

    def cli(self, *args, code=0):
        out, err = StringIO(), StringIO()
        with patch.object(sys, "argv", ["slices.py", *args]), redirect_stdout(out), redirect_stderr(err):
            if code:
                with self.assertRaises((ValueError, SystemExit)) as failure:
                    slices.main()
                if isinstance(failure.exception, SystemExit):
                    self.assertEqual(failure.exception.code, code)
                elif not out.getvalue():
                    return str(failure.exception), err.getvalue()
            else:
                slices.main()
        return json.loads(out.getvalue()), err.getvalue()

    def plan(self, script, timeout=5):
        self.config.write_text(json.dumps({"T010.1": [
            {"id": "test", "argv": [sys.executable, "-c", script, "literal; dollar$"],
             "timeout": timeout, "inputs": ["source"]},
            {"id": "followup", "argv": [sys.executable, "-c", "print('second check')"]},
        ]}))

    def approve(self):
        info, _ = self.cli("--check-plan")
        self.assertEqual(info["path"], str(self.config))
        self.assertFalse(info["approved"])
        approved, _ = self.cli("--approve-checks", info["sha256"])
        self.assertEqual(approved["path"], str(self.config))
        return info["sha256"]

    def test_approved_manual_check_and_automatic_resume(self):
        original = self.tasks.read_bytes()
        self.plan("import sys; assert sys.argv[1] == 'literal; dollar$'; "
                  "print('Tests run: 2, Failures: 0, Errors: 0, Skipped: 0')")
        self.assertIn("approve", self.cli("--verify-unit", "T010.1", code=1)[0])
        self.assertIn("approve", self.cli(*self.advance, code=1)[0])
        self.approve()
        with patch.object(slices, "endpoint", side_effect=AssertionError):
            result, _ = self.cli("--verify-unit", "T010.1")
        self.assertEqual(result["executed"], 2)
        self.assertEqual(result["checks"][0]["exit_code"], 0)
        self.assertIn("Tests run: 2", result["checks"][0]["test_summary"][0])
        self.assertIn("second check", Path(result["checks"][1]["log"]).read_text())
        parent, stderr = self.cli(*self.advance)
        self.assertTrue(parent["review_parent"])
        self.assertIn("Verification passed", stderr)
        self.assertEqual(json.loads(Path(result["report"]).read_text()), result)
        self.assertEqual(self.tasks.read_bytes(), original)

    def test_failure_blocks_resume_and_skips_remaining_actions(self):
        self.plan("print('failure details'); raise SystemExit(7)")
        self.approve()
        failed, _ = self.cli(*self.advance, code=1)
        self.assertEqual(failed["status"], "failed")
        self.assertNotIn("review_parent", failed)
        self.assertEqual(failed["checks"][0]["exit_code"], 7)
        self.assertIn("failure details", Path(failed["checks"][0]["log"]).read_text())
        self.assertEqual(failed["checks"][1]["status"], "not_run")
        packet, _ = self.cli("--task", "resume")
        self.assertEqual(packet["unit"], "T010.1")

    def test_timeout_and_input_change_block_resume(self):
        self.plan("import time; time.sleep(8)", timeout=1)
        self.approve()
        self.assertEqual(self.cli(*self.advance, code=1)[0]["status"], "timeout")
        self.plan("from pathlib import Path; Path('source').write_text('changed')")
        self.approve()
        self.assertEqual(self.cli(*self.advance, code=1)[0]["status"], "changed_inputs")

    def test_plan_change_and_removal_require_local_approval(self):
        self.plan("pass")
        digest = self.approve()
        self.plan("raise SystemExit(99)")
        self.assertIn("SHA256", self.cli("--approve-checks", digest, code=1)[0])
        self.assertIn("approve", self.cli(*self.advance, code=1)[0])
        self.config.unlink()
        self.assertIn("missing", self.cli(*self.advance, code=1)[0])

    def test_rejects_check_working_directory_outside_project(self):
        self.config.write_text('{"T010.1":[{"id":"check","argv":["true"],"cwd":".."}]}')
        self.assertIn("project-relative", self.cli("--check-plan", code=1)[0])

    def test_rejects_duplicate_check_ids_even_with_inputs(self):
        check = {"id": "test", "argv": ["true"], "inputs": ["source"]}
        self.config.write_text(json.dumps({"T010.1": [check, check]}))
        self.assertIn("Invalid check", self.cli("--check-plan", code=1)[0])
