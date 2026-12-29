"""Conformance tests for typed evidence in CI and normal unit execution."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from scripts import gate
if __package__:
    from . import test_verification
else:
    import test_verification


class TypedGateCLI(unittest.TestCase):
    def setUp(self):
        test_verification.VerificationCLI.setUp(self)
        self.spec = self.tasks.with_name("spec.md")
        self.criterion = "- FR-031: Expire an inactive connection after upgrade."
        self.spec.write_text("# Specification\n\n" + self.criterion + "\n")
        self.junit = '<testsuite><testcase classname="Session" name="upgrade"/></testsuite>'
        self.command = ("import os; from pathlib import Path; "
                        "Path(os.environ['SPEC_SLICES_GATE_JUNIT']).write_text(" + repr(self.junit) + ")")
        self.strict = ("--gate-unit", "T010.1")

    cli = test_verification.VerificationCLI.cli
    approve = test_verification.VerificationCLI.approve

    def configure(self, command=None, *, optional=()):
        check = {
            "id": "criterion-test", "argv": [sys.executable, "-c", command or self.command],
            "inputs": ["source"], "timeout": 5,
            "criterion": {"id": "FR-031", "source": str(self.spec), "text": self.criterion},
            "junit": {"required_cases": ["Session#upgrade"], "min_passed": 1},
        }
        self.config.write_text(json.dumps({"T010.1": [check, *optional]}))

    def test_structured_approval_requirement_and_legacy_plan(self):
        self.configure()
        self.assertEqual(self.cli(*self.strict, code=2)[0]["status"], "unapproved_plan")
        self.config.write_text(json.dumps({"T010.1": [{"id": "plain", "argv": ["true"]}]}))
        self.approve()
        self.assertEqual(self.cli(*self.strict, code=3)[0]["reason"], "missing_typed_checks")
        self.assertEqual(self.cli("--verify-unit", "T010.1")[0]["status"], "passed")
        self.assertNotIn("schema", self.cli("--verify-unit", "T010.1")[0])

    def test_no_bypass_by_manual_verify_or_resume(self):
        self.configure(self.command.replace('name="upgrade"', 'name="http"'))
        self.approve()
        for args, code in ((self.strict, 3), (("--verify-unit", "T010.1"), 1),
                           (self.advance, 1)):
            result, _ = self.cli(*args, code=code)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["schema"], gate.SCHEMA)
            self.assertEqual(result["checks"][0]["evidence"]["required"], {"Session#upgrade": "missing"})
            self.assertNotIn("review_parent", result)

    def test_stale_report_cannot_be_reused_after_tampering(self):
        self.configure()
        self.approve()
        result, _ = self.cli(*self.strict)
        case = Path(result["report"]).with_name("criterion-test.junit.xml")
        case.write_text(self.junit + "\n")
        saved, _ = self.cli(*self.strict, "--receipt", result["receipt_id"], code=4)
        self.assertEqual(saved["reason"], "changed_artifact")

    def test_receipt_survives_an_unrelated_commit_and_checkbox_change(self):
        self.configure()
        self.approve()
        command = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        subprocess.run(command + ["init", "-q"], check=True)
        subprocess.run(command + ["add", "source"], check=True)
        subprocess.run(command + ["commit", "-qm", "baseline"], check=True)
        result, _ = self.cli(*self.strict)
        self.assertIsNotNone(result["revision"])
        Path("unrelated").write_text("noise")
        subprocess.run(command + ["add", "unrelated"], check=True)
        subprocess.run(command + ["commit", "-qm", "unrelated"], check=True)
        self.tasks.write_bytes(self.tasks.read_bytes().replace(b"- [ ] T010", b"- [x] T010"))
        self.spec.write_text(self.spec.read_text() + "\n- FR-032: Outside this gate.\n")
        saved, _ = self.cli(*self.strict, "--receipt", result["receipt_id"])
        self.assertEqual(saved["status"], "passed")
        self.assertTrue(saved["reused"])
        self.assertEqual(saved["executed"], 0)
        self.assertNotEqual(saved["current_revision"], saved["revision"])
        Path("source").write_text("Relevant edit.")
        stale, _ = self.cli(*self.strict, "--receipt", result["receipt_id"], code=4)
        self.assertEqual(stale["reason"], "changed_binding")

    def test_assertion_failure_and_intermittent_command_do_not_retry(self):
        command = (self.command + "; counter = Path('attempt'); "
                   "raise SystemExit(0 if counter.exists() else (counter.touch() or 7))")
        self.configure(command)
        self.approve()
        failed, _ = self.cli(*self.strict, code=1)
        self.assertEqual(failed["checks"][0]["exit_code"], 7)
        self.assertNotIn("evidence", failed["checks"][0])
        invalid, _ = self.cli(*self.strict, "--receipt", failed["receipt_id"], code=2)
        self.assertEqual(invalid["reason"], "not_a_successful_receipt")

    def test_criterion_change_during_command_blocks_binding(self):
        command = self.command + "; Path(" + repr(str(self.spec)) + ").write_text('# changed')"
        self.configure(command)
        self.approve()
        failed, _ = self.cli(*self.strict, code=4)
        self.assertEqual(failed["status"], "changed_inputs")

    def test_existing_copy_or_external_symlink_is_not_fresh_evidence(self):
        Path("old.xml").write_text(self.junit)
        self.configure("pass")
        self.approve()
        missing, _ = self.cli(*self.strict, code=3)
        self.assertEqual(missing["checks"][0]["evidence"]["reason"], "missing_report")
        command = ("import os; from pathlib import Path; Path(os.environ['SPEC_SLICES_GATE_JUNIT'])"
                   ".symlink_to(Path('old.xml').resolve())")
        self.configure(command)
        self.approve()
        invalid, _ = self.cli(*self.strict, code=3)
        self.assertEqual(invalid["checks"][0]["evidence"]["reason"], "invalid_report")

    def test_junit_duplicate_and_malformed_inputs_fail_closed(self):
        for contents in ('<!DOCTYPE testsuite [<!ENTITY foo "x">]><testsuite/>',
                         '<testsuite><testcase classname="Session" name="upgrade"/>'
                         '<testcase classname="Session" name="upgrade"/></testsuite>',
                         '<testsuite tests="100" failures="0"/>',
                         '<testsuite><system-out><testcase classname="Session" name="upgrade"/>'
                         '</system-out></testsuite>',
                         '<testsuite><testcase classname="Session" name="upgrade" '
                         'status="notrun" result="suppressed"/></testsuite>',
                         '<testsuite><testcase classname="Session" name="upgrade">'
                         '<j:failure xmlns:j="urn:junit"/></testcase></testsuite>'):
            file = Path("report.xml")
            file.write_text(contents)
            self.assertEqual(gate.evaluate_junit(
                file, {"min_passed": 1, "required_cases": ["Session#upgrade"]})["status"], "incomplete")

    def test_rejects_malformed_typed_plan_and_receipt_traversal(self):
        self.configure()
        original = json.loads(self.config.read_text())
        for edit in ({"criterion": {"id": "FR-031", "source": "../spec.md", "text": "- FR-031: a"}},
                     {"inputs": []},
                     {"junit": {"required_cases": ["Session#upgrade", "Session#upgrade"], "min_passed": 1}}):
            self.config.write_text(json.dumps({"T010.1": [dict(original["T010.1"][0], **edit)]}))
            invalid, _ = self.cli(*self.strict, code=2)
            self.assertEqual(invalid["status"], "invalid_plan")
        self.configure()
        self.approve()
        invalid, _ = self.cli(*self.strict, "--receipt", "../../old.json", code=2)
        self.assertEqual(invalid["status"], "invalid_receipt")

    def test_rechecks_prior_artifact_after_later_command(self):
        self.configure()
        plan = json.loads(self.config.read_text())
        first = plan["T010.1"][0]
        tamper = self.command + (
            "; Path(os.environ['SPEC_SLICES_GATE_JUNIT']).with_name('criterion-test.junit.xml')"
            ".write_text('<testsuite/>')")
        plan["T010.1"].append(dict(first, id="second", argv=[sys.executable, "-c", tamper]))
        self.config.write_text(json.dumps(plan))
        self.approve()
        result, _ = self.cli(*self.strict, code=4)
        self.assertEqual(result["status"], "stale")
        self.assertEqual([check["status"] for check in result["checks"]], ["passed", "passed"])
        reused, _ = self.cli(*self.strict, "--receipt", result["receipt_id"], code=2)
        self.assertEqual(reused["reason"], "not_a_successful_receipt")

    def test_rechecks_approval_after_command(self):
        change = self.command + "; next(Path(os.environ['XDG_STATE_HOME']).rglob('approved')).unlink()"
        self.configure(change)
        self.approve()
        result, _ = self.cli(*self.strict, code=4)
        self.assertEqual(result["status"], "changed_inputs")

    def test_gate_reuses_resume_receipt_with_bound_handoff(self):
        self.configure(self.command + "; Path('invocations').open('a').write('1')")
        self.approve()
        _, stderr = self.cli(*self.advance)
        report = Path(stderr.split("Verification passed | ")[-1].splitlines()[0])
        receipt = json.loads(report.read_text())
        self.assertEqual(receipt["handoff_evidence"], "proof")
        accepted, _ = self.cli(*self.strict, "--receipt", receipt["receipt_id"])
        self.assertTrue(accepted["reused"])
        self.assertEqual(Path("invocations").read_text(), "1")
        Path("proof").write_text("Changed original handoff evidence")
        stale, _ = self.cli(*self.strict, "--receipt", receipt["receipt_id"], code=4)
        self.assertEqual(stale["reason"], "changed_binding")
