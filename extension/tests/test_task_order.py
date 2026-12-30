"""Regression tests for mixed queue and gate constraints."""
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from scripts import slices
if __package__:
    from .test_review import ReviewCLI as _Base
else:
    from test_review import ReviewCLI as _Base


class Closure(TestCase):
    invoke = _Base.invoke
    setup_workspace = _Base.setUp

    def setUp(self):
        self.setup_workspace()
        self.policy = self.tasks.with_name("task-order.json")
        self.tasks.write_text("## US1\n\n- [ ] T001 [US1] Accept\n- [ ] T002 [US1] Verify\n")
        self.write(gates={"T001": {"story": "US1"}})

    def write(self, **policy):
        self.policy.write_text(json.dumps(dict(version=1, **policy)))

    def check(self):
        return json.loads(self.invoke("--check-order"))

    def snapshot(self):
        return {p: p.read_bytes() for p in Path().rglob("*") if p.is_file()}

    def test_block_before_model_or_writes(self):
        Path("receipt").write_bytes(b"keep")
        before = self.snapshot()
        with patch.object(slices, "discover", side_effect=AssertionError):
            for args in [("--check-order",), ("--task", "resume"), ("--task","next"),
                         ("--review",), ("--review","--keep-originals"), ("--schedule",)]:
                with self.assertRaisesRegex(ValueError, "T001 .*tasks.md:3.*T002 .*:4.*#/gates/T001/story.*Ask"):
                    self.invoke(*args)
        self.assertEqual(before, self.snapshot())

    def test_reordered_roundtrip_and_authorization(self):
        raw = b"## US1\r\n\r\n- [ ] T002 Verify\r\n- [ ] T001 Accept\r\n- [ ] T003 Ship\r\n"
        self.tasks.write_bytes(raw)
        self.write(gates={"T001": {"story": "US1", "release": ["T003"]}})
        self.assertEqual(self.check()["next"], "T002")
        self.invoke("--review")
        self.assertEqual(json.loads(self.invoke("--task","resume"))["task"], "T002")
        self.assertEqual(self.check()["evidence"], "not-evaluated")
        self.invoke("--task","resume","--after","T002.1","--evidence","none",reject=True)
        self.invoke("--restore")
        self.assertEqual(self.tasks.read_bytes(),raw)

    def test_import_and_location_across_parts(self):
        self.policy.unlink()
        Path(".specify/spec-slices.json").write_text('{"task_pages":true}')
        self.invoke("--review")
        self.tasks.with_name("guardrail-demo.json").write_text('{"gates":{"T001":{"story":"US1","after":[]}}}')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "slices/tasks/.*md:1.*guardrail-demo.json"):
            self.invoke("--review")
        self.assertEqual(before,self.snapshot())
        self.invoke("--restore")
        with self.assertRaisesRegex(ValueError,"tasks.md:3"):
            self.check()

    def test_releases_inherit_phase_unless_explicit(self):
        self.tasks.write_text("## User Story 1\n- [ ] T001 Accept\n### Ship\n- [ ] T003 Ship\n")
        with self.assertRaisesRegex(ValueError,"T003"):
            self.check()
        self.write(gates={"T001":{"story":"US1","release":["T003"]}})
        self.assertEqual(self.check()["next"],"T001")

    def test_cycles_including_flexible(self):
        self.tasks.write_text("- [ ] T001 [US1]\n- [ ] T002 [US2]\n- [ ] T003 [US3]\n")
        self.write(requires={"T001":["T003"],"T002":["T001"]},
                   gates={"T003":{"after":["T002"]}}, flexible=[["T001","T002","T003"]])
        with self.assertRaisesRegex(ValueError,"Dependency cycle") as err:
            self.check()
        for name in ("T001","T002","T003","/after","/requires"):
            self.assertIn(name,str(err.exception))

    def test_closed_cancelled_and_fenced(self):
        self.tasks.write_text("- [ ] T001\n- [~] T002\n- [X] T003\n\n```\n- [ ] T001\n```\n")
        self.write(requires={"T001":["T002","T003"]})
        self.assertEqual(self.check()["open"],1)

    def test_flexible_selection(self):
        self.write(requires={"T001":["T002"]}, flexible=[["T001","T002"]])
        self.assertEqual(self.check()["next"],"T002")
        self.assertEqual(json.loads(self.invoke("--task","resume"))["task"],"T002")

    def test_no_policy_and_required(self):
        self.policy.unlink()
        Path(".specify/spec-slices.json").write_text('{"task_pages":true}')
        self.assertEqual(self.check()["status"],"no-policy")
        Path(".specify/spec-slices.json").write_text('{"require_task_order":true}')
        with self.assertRaisesRegex(ValueError,"Missing"):
            self.check()

    def test_queue_state_offline_with_and_without_policy(self):
        self.write(requires={"T001": ["T002"]}, flexible=[["T001", "T002"]])
        before = self.snapshot()
        with patch.object(slices, "discover", side_effect=AssertionError):
            state = json.loads(self.invoke("--queue-state"))
        self.assertEqual((state["status"], state["next"], state["eligible"], state["open"]),
                         ("ready", "T002", ["T002"], 2))
        self.assertEqual(state["evidence"], "not-evaluated")
        self.assertEqual(before, self.snapshot())
        self.policy.unlink()
        self.assertEqual(json.loads(self.invoke("--queue-state"))["next"], "T001")
        self.tasks.write_text("- [x] T001 Done\n- [~] T002 Cancelled\n")
        state = json.loads(self.invoke("--queue-state"))
        self.assertEqual((state["status"], state["next"], state["eligible"], state["open"]),
                         ("complete", None, [], 0))

    def test_queue_state_rejects_invalid_inventory_and_order(self):
        with self.assertRaisesRegex(ValueError, "closure cycle"):
            self.invoke("--queue-state")
        self.policy.unlink()
        self.tasks.write_text("- [ ] T001 Same\n- [ ] T001 Duplicate\n")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.invoke("--queue-state")
        self.tasks.write_text("# Empty\n")
        with self.assertRaisesRegex(ValueError, "No recognized tasks"):
            self.invoke("--queue-state")

    def test_reject_invalid(self):
        for invalid in [dict(requires={"T001":["T900"]}),dict(gates={"T001":{"bad":1}}),
                        dict(flexible=[["T001","T002"],["T001","T002"]]),
                        dict(requires={"T001":"T002"}),dict(gates={"T001":{"after":["T001"]}})]:
            self.write(**invalid)
            self.invoke("--check-order",reject=True)
        self.policy.write_text('{"version":1,"version":1}')
        self.invoke("--check-order",reject=True)



    def test_explain_external_wait_and_transitive_dependencies_without_acceptance(self):
        self.tasks.write_text("- [ ] T132 [US34] src/a.py\n- [ ] T068 [US34] src/b.py\n"
                              "- [ ] T075 [US23] src/c.py\n- [x] T076 [US23] done\n"
                              "- [ ] T077 [US34] Accept\n- [ ] T078 Publish\n")
        self.write(mode="pull", blocked={"T132": "waiting for design"},
                   requires={"T068": ["T132"]},
                   gates={"T077": {"story": "US34", "release": ["T078"]}})
        before = self.snapshot()
        for option in ("--check-order", "--queue-state"):
            info = json.loads(self.invoke(option))
            self.assertEqual(info["next"], "T075")
            self.assertEqual(info["completed"], ["T076"])
            self.assertIn("design", info["waiting"]["T132"])
            self.assertIn("T132", info["waiting"]["T068"])
            self.assertIn("T068", info["waiting"]["T077"])
            self.assertIn("T077", info["waiting"]["T078"])
            self.assertEqual(info["evidence"], "not-evaluated")
        self.assertEqual(before, self.snapshot())

    def test_strict_order_explains_later_rank(self):
        self.write(mode="strict")
        self.assertIn("T001", self.check()["waiting"]["T002"])


del _Base
