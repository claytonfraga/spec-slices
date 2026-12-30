"""Assisted closure is an explicit checkbox plus locally revalidated typed evidence."""
import json
from pathlib import Path
import subprocess
import unittest

from scripts import verification
if __package__:
    from . import test_gate, test_recovery
else:
    import test_gate, test_recovery


class AssistedEvidenceCLI(unittest.TestCase):
    cli = test_gate.TypedGateCLI.cli
    configure = test_gate.TypedGateCLI.configure
    approve = test_gate.TypedGateCLI.approve

    def setUp(self):
        test_gate.TypedGateCLI.setUp(self)
        Path(".specify/spec-slices.json").write_text('{"limit":1800}')
        self.order = self.tasks.with_name("task-order.json")
        self.tasks.write_text("- [ ] T010 Build first increment\n"
                              "- [ ] T020 Build second increment\n"
                              "- [ ] T030 Publish first increment\n"
                              "- [ ] T040 Verify both increments\n")
        self.policy = dict(version=1, mode="pull", selection="assisted",
                           requires={"T010": [], "T020": [], "T030": ["T010"]},
                           gates={"T040": {"after": ["T010", "T020"]}})
        self.order.write_text(json.dumps(self.policy))

    def mark(self, task):
        self.tasks.write_text(self.tasks.read_text().replace("[ ] " + task, "[x] " + task))

    def queue(self):
        return self.cli("--queue-state")[0]

    def verify(self, unit="T010.1"):
        return self.cli("--gate-unit", unit)[0]

    def test_untyped_and_unapproved_checks_do_not_authorize_progress(self):
        self.config.write_text('{"T010.1":[{"id":"plain","argv":["true"]}]}')
        self.approve()
        self.assertEqual(self.cli("--verify-unit", "T010.1")[0]["status"], "passed")
        Path("proof").write_text('{"status":"passed"}')
        self.assertEqual(self.cli(*self.advance, code=1)[0]["reason"], "invalid_evidence")
        self.mark("T010")
        self.assertIn("Missing typed checks", self.queue()["waiting"]["T010"])
        self.configure()
        self.assertIn("unapproved", self.queue()["waiting"]["T010"])
        self.approve()
        self.assertIn("Missing verification receipt", self.queue()["waiting"]["T010"])

    def test_recovered_handoff_rechecks_private_report(self):
        self.configure()
        self.approve()
        receipt = self.verify()
        Path("proof").write_text(json.dumps(receipt))
        args = [*self.advance, "--context-session", "s1", "--reserve", "1024"]
        pause = test_recovery.ContextRecoveryTests.pressure(self, *args, "--used", "7200")
        retry = [*args, "--retry-context", pause["attempt"], "--used", "100"]
        self.assertTrue(self.cli(*retry)[0]["review_parent"])
        self.assertTrue(self.cli(*retry)[0]["review_parent"])
        Path(receipt["checks"][0]["log"]).with_suffix(".junit.xml").unlink()
        self.assertEqual(self.cli(*retry, code=1)[0]["reason"], "invalid_evidence")

    def test_checkbox_and_publication_require_all_applicable_evidence(self):
        self.mark("T010")
        self.assertEqual(self.queue()["eligible"], ["T020"])
        self.assertEqual(self.queue()["completed"], [])
        self.configure()
        command = json.loads(self.config.read_text())["T010.1"]
        self.config.write_text(json.dumps({"T010.1": command, "T020": command}))
        self.approve()
        self.assertEqual(self.queue()["eligible"], ["T020"])
        proof = self.verify()
        self.assertEqual(self.queue()["completed"], ["T010"])
        self.assertEqual(self.queue()["eligible"], ["T020", "T030"])
        self.verify("T020")
        self.assertNotIn("T040", self.queue()["eligible"])
        self.mark("T020")
        self.assertIn("T040", self.queue()["eligible"])
        Path(proof["checks"][0]["log"]).with_suffix(".junit.xml").write_text("<testsuite/>")
        self.assertEqual(self.queue()["completed"], ["T020"])
        self.assertEqual(self.queue()["eligible"], [])
        self.assertEqual(self.queue()["status"], "blocked")

    def test_resume_uses_verified_receipt_for_every_preceding_unit(self):
        self.tasks.with_name("task-units.json").write_text(
            '{"T010":[["Build","Test"],["Document","Review"]]}')
        self.cli(*self.advance, code=1)
        self.configure(self.command + "; Path('invocations').open('a').write('1')")
        command = json.loads(self.config.read_text())["T010.1"]
        self.config.write_text(json.dumps({"T010.1": command, "T010.2": command}))
        self.approve()
        self.cli(*self.advance, code=1)
        second = self.verify("T010.2")
        Path("proof").write_text(json.dumps(second))
        final = ("--task", "resume", "--after", "T010.2", "--evidence", "proof")
        self.cli(*final, code=1)
        self.cli(*self.advance, code=1)
        first = self.verify()
        Path("proof").write_text(json.dumps(dict(first, revision="a" * 40)))
        self.cli(*self.advance, code=1)
        Path("proof").write_text(json.dumps(first))
        self.assertEqual(self.cli(*self.advance)[0]["unit"], "T010.2")
        Path("proof").write_text(json.dumps({"receipt_id": second["receipt_id"]}))
        self.assertTrue(self.cli(*final)[0]["review_parent"])
        self.assertEqual(Path("invocations").read_text(), "11")
        self.assertEqual(self.queue()["completed"], [])
        self.mark("T010")
        self.assertIn("T030", self.queue()["eligible"])
        Path("source").write_text("changed")
        self.assertNotIn("T030", self.queue()["eligible"])

    def test_later_failure_cannot_be_bypassed_by_reusing_an_older_pass(self):
        self.configure(self.command + "; raise SystemExit(int(Path('failure').exists()))")
        self.approve()
        first = self.verify()
        self.mark("T010")
        self.assertIn("T030", self.queue()["eligible"])
        Path("failure").touch()
        self.cli(*self.strict, code=1)
        self.cli(*self.strict, "--receipt", first["receipt_id"], code=4)
        self.assertNotIn("T030", self.queue()["eligible"])

    def test_receipt_survives_disjoint_commit_but_not_another_revision(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                            *args], check=True, capture_output=True)
        git("init", "-q")
        git("add", "source", str(self.tasks))
        git("commit", "-qm", "first")
        self.configure()
        self.approve()
        receipt = self.verify()
        self.mark("T010")
        Path("other").write_text("disjoint")
        git("add", "other", str(self.tasks))
        git("commit", "-qm", "other work")
        self.assertIn("T030", self.queue()["eligible"])
        git("checkout", "--orphan", "fork")
        git("commit", "-qm", "unrelated history")
        self.assertNotIn("T030", self.queue()["eligible"])
        self.cli(*self.strict, "--receipt", receipt["receipt_id"], code=4)

    def test_existing_receipt_can_be_revalidated_after_opt_in(self):
        self.order.unlink()
        self.configure()
        self.approve()
        receipt = self.verify()
        self.mark("T010")
        self.order.write_text(json.dumps(self.policy))
        # Emulate a v0.6.14 local state, with typed receipts but no per-unit index.
        root = verification.state_directory(self.tasks.parent, create=False)
        (index,) = root.glob("latest-*.json")
        index.unlink()
        self.assertNotIn("T030", self.queue()["eligible"])
        self.assertFalse(index.exists())
        self.cli(*self.strict, "--receipt", receipt["receipt_id"])
        self.assertIn("T030", self.queue()["eligible"])
        Path(receipt["report"]).write_text(json.dumps(dict(receipt, revision="0" * 40)))
        self.assertNotIn("T030", self.queue()["eligible"])
