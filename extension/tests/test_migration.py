"""Read-only migration and evidence-aware closure on disposable queues."""
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from scripts import slices, task_order, verification
if __package__:
    from .test_review import ReviewCLI as _Base
    from . import test_gate
else:
    from test_review import ReviewCLI as _Base
    import test_gate


class Migration(TestCase):
    invoke = _Base.invoke
    setUp = _Base.setUp

    def policy(self, **fields):
        self.tasks.write_text("- [ ] T001 [US1] src/a.py\n- [ ] T002 [US1] src/b.py\n"
                              "- [ ] T003 Global acceptance\n- [ ] T004 Publish A\n")
        path = self.tasks.with_name("task-order.json")
        path.write_text(json.dumps(dict(version=1, **fields)))
        return path

    def preview(self):
        with patch.object(slices, "discover", side_effect=AssertionError):
            return json.loads(self.invoke("--preview-migration"))

    def snapshot(self):
        return {p: p.read_bytes() for p in Path().rglob("*") if p.is_file()}

    def test_repeat_apply_and_reverse_only_the_proposed_policy(self):
        path = self.policy(requires={"T001": [], "T002": [], "T004": ["T001"]},
                           gates={"T003": {"after": ["T001", "T002"]}})
        self.tasks.with_name("unit-checks.json").write_text(
            '{"T001":[{"id":"security","argv":["never-run"]}]}')
        original = self.snapshot()
        result = self.preview()
        self.assertEqual(result, self.preview())
        self.assertEqual(original, self.snapshot())
        self.assertEqual(result["before"]["eligible"], ["T001"])
        self.assertEqual(result["after"]["eligible"], ["T001", "T002"])
        self.assertIn("T001", result["after"]["waiting"]["T004"])
        self.assertIn("T002", result["after"]["waiting"]["T003"])
        self.assertIn("security", result["preserved"]["increment_checks"]["T001"])
        self.assertEqual(result["proposed_policy"], dict(json.loads(original[path]),
                                                        mode="pull", selection="assisted"))
        path.write_text(json.dumps(result["proposed_policy"]))
        applied = self.snapshot()
        repeated = self.preview()
        self.assertEqual(repeated["before"], repeated["after"])
        self.assertEqual(repeated["proposed_policy"], result["proposed_policy"])
        self.assertEqual(self.snapshot(), applied)
        self.assertEqual(json.loads(self.invoke("--queue-state"))["selection"], "assisted")
        path.write_bytes(original[path])
        self.assertEqual(self.preview(), result)
        self.assertEqual(original, self.snapshot())

    def test_explicit_strict_or_flexible_never_relaxed(self):
        for order in (dict(mode="strict"), dict(flexible=[["T001", "T002"]])):
            path = self.policy(requires={"T001": [], "T002": [], "T003": []}, **order)
            result = self.preview()
            self.assertEqual(result["before"], result["after"])
            self.assertEqual(result["proposed_policy"], json.loads(path.read_bytes()))
            self.assertTrue(result["review"])
        self.policy(mode="strict", selection="assisted")
        with self.assertRaisesRegex(ValueError, "selection"):
            task_order.check(self.tasks)

    def test_suspicious_global_prerequisite_is_not_removed_even_for_cycles(self):
        for after in (["T002"], ["T001", "T002"]):
            path = self.policy(mode="pull", requires={"T001": ["T003"], "T002": []})
            self.tasks.with_name("guardrail-release.json").write_text(json.dumps(
                {"gates": {"T003": {"after": after, "release": ["T004"]}}}))
            original = self.snapshot()
            result = self.preview()
            self.assertEqual(original, self.snapshot())
            self.assertEqual(result["proposed_policy"]["requires"], json.loads(original[path])["requires"])
            issue = next(row for row in result["review"] if row.get("task") == "T001")
            self.assertEqual(issue["prerequisite"], "T003")
            self.assertIn("task-order.json#/requires/T001", issue["origin"])
            self.assertNotIn("T001", result["after"]["eligible"])
            if "T001" in after:
                self.assertIn("cycle", result["after"]["diagnostic"])
                self.assertIn("T003", result["after"]["waiting"]["T001"])
            self.assertIn("guardrail-release.json#/gates/T003/release",
                          result["after"]["origins"]["T004"][0]["origin"])

    def test_missing_information_is_not_independence(self):
        self.policy(mode="pull", selection="assisted", requires={"T002": []},
                    gates={"T003": {"story": "US9"}, "T004": {}})
        result = task_order.check(self.tasks)
        self.assertEqual(result["eligible"], ["T002"])
        self.assertIn("requires/T001", result["origins"]["T001"][0]["origin"])
        self.assertIn("US9", result["waiting"]["T003"])
        self.assertIn("declare", result["waiting"]["T004"].lower())
        self.policy(mode="pull", selection="assisted", requires={"T001": ["T999"]})
        self.assertIn("T999", self.preview()["after"]["diagnostic"])
        with self.assertRaisesRegex(ValueError, "T999"):
            task_order.check(self.tasks)

    def test_local_delivery_can_follow_increment_while_global_gate_waits(self):
        self.policy(mode="pull", selection="assisted", requires={"T001": [], "T002": []},
                    gates={"T003": {"after": ["T001", "T002"]}, "T005": {
                        "after": ["T001"], "release": ["T004"]}})
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T001", "[x] T001")
                              + "- [x] T005 Verify A\n")
        with patch.object(verification, "completions", return_value=(
                {"T001": ["verify-a"], "T005": ["verify-local"]}, {})):
            report = self.preview()
            self.assertEqual(report["after"]["eligible"], ["T002", "T004"])
            self.assertEqual(report["preserved"]["verified"]["T001"], ["verify-a"])
        with patch.object(verification, "completions", return_value=(
                {"T005": ["verify-local"]}, {"T001": "stale evidence"})):
            result = task_order.check(self.tasks)
            self.assertEqual(result["eligible"], ["T002"])
            self.assertEqual(set(result["invalid"]), {"T001", "T005"})
            self.assertEqual(result["completed"], [])
            self.assertIn("T005", result["waiting"]["T004"])

    def test_cancellation_does_not_satisfy_explicit_prerequisite(self):
        self.policy(mode="pull", selection="assisted", requires={"T002": ["T001"]})
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T001", "[~] T001"))
        result = task_order.check(self.tasks)
        self.assertIn("T001", result["waiting"]["T002"])
        self.assertEqual(result["eligible"], [])

    def test_ambiguous_membership_holds_the_task_and_its_dependents_only(self):
        self.policy(mode="pull", selection="assisted",
                    requires={"T001": [], "T002": [], "T003": ["T001"], "T004": ["T002"]})
        self.tasks.write_text(self.tasks.read_text().replace("T001 [US1]", "T001 [US1] [US2]"))
        report = self.preview()
        self.assertEqual(report["after"]["eligible"], ["T002"])
        self.assertIn("US2", report["after"]["waiting"]["T001"])
        self.assertIn("tasks.md:1", report["review"][0]["origin"])

    def test_native_dependency_and_external_wait_have_separate_sources(self):
        self.tasks = Path(".specs/features/importer/tasks.md")
        self.tasks.parent.mkdir(parents=True)
        self.tasks.write_text("- [ ] S1 A\n- [ ] S2 B\n  Depends on: S1\n- [ ] S3 C\n")
        self.tasks.with_name("task-order.json").write_text(json.dumps(dict(
            version=1, requires={"S1": [], "S3": []}, blocked={"S2": "API changes"})))
        report = json.loads(self.invoke("--preview-migration", "--feature", "importer"))
        self.assertEqual(report["after"]["eligible"], ["S1", "S3"])
        reasons = report["after"]["origins"]["S2"]
        self.assertEqual(len(reasons), 2)
        self.assertIn("task-order.json#/blocked/S2", reasons[0]["origin"])
        self.assertIn("tasks.md:2", reasons[1]["origin"])

    def test_migration_honors_scheduled_members_even_when_markdown_is_partially_tagged(self):
        self.policy(mode="pull", requires={"T001": [], "T002": []},
                    gates={"T003": {"story": "US1", "release": ["T004"]}})
        self.tasks.write_text("- [x] T001 [US1] Build A\n- [ ] T002 Build B\n"
                              "- [ ] T003 Accept\n- [ ] T004 Publish\n")
        self.tasks.with_name("story-schedule.json").write_text(json.dumps(dict(enabled=True, stories=[
            dict(story="US1", tasks=["T001", "T002", "T003", "T004"], depends_on=[], paths=[])])))
        before = self.snapshot()
        with patch.object(verification, "completions", return_value=({"T001": ["verify-a"]}, {})):
            result = self.preview()
        self.assertEqual(self.snapshot(), before)
        self.assertIn("T003", result["before"]["eligible"])
        self.assertEqual(result["after"]["eligible"], ["T002"])
        origin, = result["after"]["origins"]["T003"]
        self.assertEqual(origin["prerequisite"], "T002")
        self.assertIn("task-order.json#/gates/T003/story", origin["origin"])
        self.assertIn("story-schedule.json#/stories/0/tasks/1", origin["origin"])

    def test_mapping_alone_supplies_membership_and_cancelled_members_require_review(self):
        self.policy(mode="pull", selection="assisted", requires={"T001": []},
                    gates={"T003": {"story": "US1"}})
        self.tasks.write_text("- [ ] T001 Build\n- [ ] T003 Accept\n")
        file = self.tasks.with_name("story-schedule.json")
        policy = dict(enabled=False, stories=[
            dict(story="US1.2", tasks=["T001"], depends_on=[], paths=[])])
        for enabled in (None, False, True):
            if enabled is not None:
                file.write_text(json.dumps(dict(policy, enabled=enabled)))
            reason = task_order.check(self.tasks)["waiting"]["T003"]
            self.assertIn("T001" if enabled else "unmatched gate story", reason)
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T001", "[x] T001"))
        with patch.object(verification, "completions", return_value=({"T001": ["verify-a"]}, {})):
            self.assertEqual(self.preview()["after"]["eligible"], ["T003"])
        self.tasks.write_text(self.tasks.read_text().replace("[x] T001", "[~] T001"))
        result = self.preview()["after"]
        self.assertEqual(result["eligible"], [])
        self.assertIn("cancelled prerequisite T001", result["waiting"]["T003"])
        self.assertIn("story-schedule.json", result["origins"]["T003"][0]["origin"])

    def test_contradictory_assignment_reports_both_sources(self):
        self.policy(mode="pull", selection="assisted", requires={"T001": []},
                    gates={"T003": {"story": "US1"}})
        self.tasks.with_name("story-schedule.json").write_text(json.dumps(dict(enabled=True, stories=[
            dict(story="US1", tasks=["T001"], depends_on=[], paths=[])])))
        for header, tag in (("", "[US2]"), ("## US2\n", "")):
            self.tasks.write_text(header + f"- [ ] T001 {tag} Build\n- [ ] T003 Accept\n")
            report = self.preview()["after"]
            self.assertEqual(report["eligible"], [])
            for fragment in ("tasks.md:", "T001", "US2", "US1", "story-schedule.json#/stories/0/tasks/0"):
                self.assertIn(fragment, report["diagnostic"])
            with self.assertRaisesRegex(ValueError, "T001"):
                self.invoke("--check-order")
        self.tasks.write_text("## US2\n- [ ] T001 [US1.2-A] Build\n- [ ] T003 Accept\n")
        self.assertIn("T001", task_order.check(self.tasks)["waiting"]["T003"])

    def test_checked_story_still_waits_for_predecessor_and_detects_mixed_cycle(self):
        path = self.policy(mode="pull", selection="assisted",
                           requires={"T001": [], "T002": [], "T003": ["T002"], "T004": []})
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T002 [US1]", "[x] T002 [US2]"))
        self.tasks.with_name("story-schedule.json").write_text(json.dumps(dict(enabled=True, stories=[
            dict(story="US1", tasks=["T001"], depends_on=[], paths=["src/a.py"]),
            dict(story="US2", tasks=["T002"], depends_on=["US1"], paths=["src/b.py"])])))
        with patch.object(verification, "completions", return_value=({"T002": ["verify-b"]}, {})):
            result = self.preview()["after"]
            self.assertEqual(result["eligible"], ["T001", "T004"])
            self.assertIn("story-schedule.json#/stories/1/depends_on", result["origins"]["T002"][0]["origin"])
            policy = json.loads(path.read_bytes())
            policy["requires"]["T001"] = ["T003"]
            path.write_text(json.dumps(policy))
            self.assertIn("cycle", self.preview()["after"]["diagnostic"])


class ReceiptMigration(TestCase):
    setUp = test_gate.TypedGateCLI.setUp
    cli = test_gate.TypedGateCLI.cli
    configure = test_gate.TypedGateCLI.configure
    approve = test_gate.TypedGateCLI.approve
    snapshot = Migration.snapshot

    @skipUnless(os.name == "posix", "Local reservations require the POSIX workspace lock")
    def test_gate_choice_requires_receipts_for_all_mapped_members(self):
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(
            dict(model="test", window=32768, used=100, isolated_workers=1))
        self.tasks.write_text("- [ ] T001 [US1] Build A\n- [ ] T002 Build B\n- [ ] T003 Accept\n")
        self.tasks.with_name("task-order.json").write_text(json.dumps(dict(
            version=1, mode="pull", selection="assisted", requires={"T001": [], "T002": []},
            gates={"T003": {"story": "US1"}})))
        self.tasks.with_name("story-schedule.json").write_text(json.dumps(dict(enabled=True, stories=[
            dict(story="US1", tasks=["T001", "T002"], depends_on=[], paths=[])])))
        self.configure()
        checks = json.loads(self.config.read_bytes())["T010.1"]
        self.config.write_text(json.dumps({"T001": checks, "T002": checks}))
        self.approve()
        claim = ("--pull", "--worker-id", "reviewer", "--choose", "T003",
                 "--reason", "Check story acceptance", "--queue-version")
        for task in ("T001", "T002"):
            self.cli("--gate-unit", task)
            self.tasks.write_text(self.tasks.read_text().replace("[ ] " + task, "[x] " + task))
            candidates, _ = self.cli("--candidates")
            version = candidates["queue_version"]
            if task == "T001":
                self.assertEqual(candidates["eligible"], ["T002"])
                error, _ = self.cli(*claim, version, code=1)
                self.assertIn("T002", error)
                self.assertEqual(self.cli("--candidates")[0], candidates)
            else:
                self.assertEqual(candidates["eligible"], ["T003"])
                self.assertEqual(self.cli(*claim, version)[0]["selected"], ["T003"])

    def test_preview_preserves_local_receipt_and_approval_without_running_commands(self):
        self.tasks.write_text("- [ ] T010 Build\n- [ ] T020 Ship\n")
        self.tasks.with_name("task-order.json").write_text(
            '{"version":1,"requires":{"T010":[],"T020":["T010"]}}')
        self.configure()
        self.approve()
        receipt, _ = self.cli(*self.strict)
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T010", "[x] T010"))
        before = self.snapshot()
        with patch.object(verification, "run", side_effect=AssertionError):
            result, _ = self.cli("--preview-migration")
        self.assertEqual(result["preserved"]["verified"]["T010"], [receipt["receipt_id"]])
        self.assertEqual(result["after"]["eligible"], ["T020"])
        self.assertEqual(self.snapshot(), before)


del _Base
