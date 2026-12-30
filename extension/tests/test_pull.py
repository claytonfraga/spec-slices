"""Exercise admission through the public entry points, including unsafe shortcuts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import leases, slices
if __package__:
    from . import test_review
else:
    import test_review


class Pull(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / "state")
        self.tasks.write_text("- [ ] T001 [US3] Investigate storage\n"
                              "- [ ] T002 [US2-A] Update src/storage.py\n"
                              "- [x] T003 [US1-UI] Prepare checks\n"
                              "- [ ] T004 [US1-UI] Update src/theme.py\n")
        self.policy = self.tasks.with_name("task-order.json")
        self.mapping = self.tasks.with_name("story-schedule.json")
        self.order(flexible=[["T001", "T002", "T003", "T004"]])
        self.host = dict(model="remote", window=32768, used=100, isolated_workers=2)
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(self.host)

    def order(self, **data):
        self.policy.write_text(json.dumps(dict(version=1, **data)))

    def read(self, *args):
        return json.loads(self.invoke(*args))

    def test_unmapped_and_contention_in_legacy_flexible_group(self):
        self.tasks.write_text("- [ ] T001 [US3] Research\n- [ ] T002 [US2] src/one.go\n"
                              "- [ ] T003 [US1] SRC/one.go\n- [ ] T004 [US4] src/two.go\n")
        del os.environ["SPEC_SLICES_CONTEXT"]
        data = ([dict(is_processing=False, n_ctx=8192)] * 2, dict(processing=0, deferred=0),
                dict(cpu=8, available_mib=12000, gpu_free_mib=2048))
        with patch("scripts.resources.collect", return_value=data):
            plan = self.read("--schedule", "--agent-workers", 2, "--used", 0, "--reserve", 2048)
        self.assertEqual(plan["integration_order"], ["US2", "US4"])

    def test_no_manual_preflight_and_no_queue_edits(self):
        before = self.tasks.read_bytes()
        with patch.dict(os.environ, SPEC_SLICES_CONTEXT='{"model":"host","window":32768}'):
            self.assertEqual(self.read("--task", "resume")["task"], "T004")
        self.assertEqual(self.read("--task", "resume")["task"], "T004")
        self.assertEqual(self.read("--task", "next")["task"], "T004")
        self.assertEqual(self.read("--queue-state")["next"], "T004")
        for command in ("--schedule", "--pull"):
            plan = self.read(command)
            self.assertEqual([row["task"] for row in plan["assignments"]], ["T004", "T002"])
            self.assertIn("T001", str(plan["reasons"]))
        self.assertEqual(before, self.tasks.read_bytes())
        self.assertFalse(Path("state").exists())

    def test_compound_labels_and_conflict_do_not_hide_third_story(self):
        self.tasks.write_text("- [ ] T001 [US01.06-A] src/top/\n"
                              "- [ ] T002 [US4] SRC/top/x.go\n"
                              "- [ ] T003 [US5-B] src/b.go\n")
        self.order(mode="pull")
        plan = self.read("--schedule")
        self.assertEqual(plan["integration_order"], ["US01.06", "US5"])
        self.assertEqual(plan["assignments"][0]["paths"], ["src/top/"])

    def test_strict_and_disjoint_groups_do_not_leak(self):
        for config in ({}, dict(flexible=[["T002", "T003", "T004"]])):
            self.order(**config)
            self.assertEqual(self.read("--pull")["integration_order"], ["US3"])
            self.assertEqual(self.read("--task", "resume")["task"], "T001")

    def test_pull_graph_dependencies_gate_release_and_final(self):
        self.tasks.write_text("- [ ] T001 [US1] Accept\n- [ ] T002 [US1-UI] src/a.ts\n"
                              "- [ ] T003 [US1] Release\n- [ ] T004 Final\n")
        self.order(mode="pull", gates={"T001": dict(story="US1", release=["T003"])},
                   final="T004", requires={"T004": ["T003"]})
        for task in ("T002", "T001", "T003", "T004"):
            self.assertEqual(self.read("--queue-state")["next"], task)
            self.assertEqual(self.read("--task", "resume")["task"], task)
            self.tasks.write_text(self.tasks.read_text().replace("[ ] "+task, "[x] "+task))
        self.assertEqual(self.read("--pull")["status"], "complete")

    def test_pending_external_dependency_and_replan(self):
        self.order(mode="pull", blocked={"T001": "Awaiting approval", "T002": "Contract review"},
                   requires={"T004": ["T003"]})
        self.assertEqual(self.read("--task", "resume")["task"], "T004")
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T004", "[x] T004"))
        state = self.read("--queue-state")
        self.assertEqual((state["status"], state["open"], state["next"]), ("blocked", 2, None))
        self.invoke("--task", "resume", reject=True)
        self.order(mode="pull")
        self.assertEqual(self.read("--task", "resume")["task"], "T002")

    def test_mapped_story_predecessor_enforced_even_on_plain_resume(self):
        del os.environ["SPEC_SLICES_CONTEXT"]
        self.mapping.write_text(json.dumps(dict(enabled=True, max_workers=2, stories=[
            dict(story="US3", tasks=["T001"], paths=["a"], depends_on=["US2"]),
            dict(story="US2", tasks=["T002"], paths=["b"], depends_on=[]),
            dict(story="US1", tasks=["T003", "T004"], paths=["c"], depends_on=["US3"])])))
        self.assertEqual(self.read("--task", "resume")["task"], "T002")
        self.assertEqual(self.read("--queue-state")["next"], "T002")
        plan = self.read("--schedule")
        self.assertEqual(plan["integration_order"], [])
        self.assertEqual(plan["eligible"], ["T002"])
        with patch.dict(os.environ, SPEC_SLICES_CONTEXT=json.dumps(self.host)):
            self.assertEqual(self.read("--schedule")["integration_order"], ["US2"])
        self.order()
        self.assertEqual(self.read("--queue-state")["status"], "blocked")
        self.invoke("--task", "resume", reject=True)

    def test_unknown_host_capacity_cannot_be_invented(self):
        for changes in [dict(used=None), dict(isolated_workers=None)]:
            os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(self.host | changes)
            self.assertEqual(self.read("--pull", "--agent-workers", 5)["workers"], 0)
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(self.host | {"isolated_workers": 1})
        self.assertEqual(self.read("--pull", "--agent-workers", 5)["workers"], 1)
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(self.host)
        self.assertEqual(self.read("--pull", "--agent-workers", 1)["workers"], 1)

    def test_declared_gate_exclusive_even_with_disjoint_paths(self):
        self.tasks.write_text("- [ ] T001 [US1] src/a.go\n- [ ] T002 [US2] src/b.go\n")
        self.order(mode="pull", gates={"T001": {"story": "US1"}})
        self.assertEqual(self.read("--pull")["workers"], 1)

    def test_bad_policies_and_cycles_fail_before_discovery(self):
        for options in (dict(mode="push"), dict(mode="pull", flexible=[["T001","T002"]]),
                        dict(mode="pull", blocked={"T999": "wait"}),
                        dict(blocked={"T001": ""}),
                        dict(mode="pull", requires={"T002":["T004"], "T004":["T002"]})):
            self.order(**options)
            with patch.object(slices, "discover", side_effect=AssertionError):
                self.invoke("--task", "resume", reject=True)

    def test_claim_renew_exhaust_and_release(self):
        def take(worker):
            return self.read("--pull", "--worker-id", worker)
        self.assertEqual(take("w1")["assignments"][0]["task"], "T004")
        self.assertEqual(take("w1")["assignments"][0]["task"], "T004")
        self.assertEqual(take("w2")["assignments"][0]["task"], "T002")
        self.assertEqual(take("w3")["status"], "blocked")
        self.assertEqual(self.read("--queue-state")["status"], "blocked")
        self.assertEqual(self.read("--task", "resume", "--worker-id", "w2")["task"], "T002")
        self.invoke("--task", "resume", reject=True)
        self.read("--release-worker", "w2")
        self.assertEqual(take("w3")["assignments"][0]["task"], "T002")
        self.assertEqual(self.tasks.read_text().count("[ ]"), 3)

    def test_changed_claim_cannot_redirect_or_overlap(self):
        self.read("--pull", "--worker-id", "a")
        self.tasks.write_text(self.tasks.read_text().replace("theme.py", "storage.py"))
        self.invoke("--task", "resume", "--worker-id", "a", reject=True)
        self.assertEqual(self.read("--pull", "--worker-id", "b")["status"], "blocked")
        self.read("--release-worker", "a")
        self.assertEqual(self.read("--pull")["workers"], 1)

    def test_real_concurrent_callers_never_own_same_item(self):
        self.order()
        processes = [subprocess.Popen([sys.executable, "-B", slices.__file__, "--pull",
                                       "--worker-id", str(i)], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) for i in range(5)]
        owners = []
        outputs = [process.communicate(timeout=20) for process in processes]
        for process, (out, err) in zip(processes, outputs):
            if process.returncode:
                self.assertIn("Another Spec Slices operation", err)
            else:
                owners.extend(row["task"] for row in json.loads(out)["assignments"])
        self.assertEqual(owners, ["T001"])

    def test_expiry_rejects_previous_owner_without_closing_work(self):
        with patch("scripts.leases.time.time", return_value=100):
            self.read("--pull", "--worker-id", "old")
        with patch("scripts.leases.time.time", return_value=100 + leases.TTL):
            self.invoke("--task", "resume", "--worker-id", "old", reject=True)
            self.assertEqual(self.read("--pull", "--worker-id", "new")["next"], "T004")
        self.assertIn("[ ] T004", self.tasks.read_text())

    def test_predecessor_unblocks_and_same_worker_can_pull_next(self):
        self.order(mode="pull", requires={"T002": ["T004"]}, blocked={"T001":"review"})
        self.assertEqual(self.read("--pull", "--worker-id", "a")["next"], "T004")
        self.assertEqual(self.read("--pull", "--worker-id", "b")["status"], "blocked")
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T004", "[x] T004"))
        self.assertEqual(self.read("--pull", "--worker-id", "a")["next"], "T002")

    def test_ineligible_evidence_does_not_move_to_admitted_task(self):
        self.tasks.with_name("task-units.json").write_text(json.dumps(
            {"T004":[["Edit","Check"]], "T001":[["Read","Check"]]}))
        Path("proof").write_text("record")
        self.invoke("--task","resume","--after","T001.1","--evidence","proof", reject=True)
        self.assertEqual(self.read("--task","resume","--after","T004.1","--evidence","proof")["task"], "T004")

    def test_no_lease_if_host_changes_during_admission(self):
        with patch("scripts.session.snapshot", side_effect=[self.host, self.host | {"isolated_workers":1}]):
            self.invoke("--pull","--worker-id","a", reject=True)
        self.assertFalse(Path("state").exists())

    def test_explicit_zero_pauses_grants_but_preserves_eligible_work(self):
        self.order(mode="pull")
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(self.host | {"isolated_workers": 0})
        for op in [("--pull",), ("--schedule",), ("--pull", "--worker-id", "zero")]:
            plan = self.read(*op)
            self.assertEqual(plan["assignments"], [])
            self.assertEqual(plan["status"], "blocked")
            self.assertNotIn("reservation", plan)
            self.assertIn("T004", plan["waiting"])
        self.assertFalse(Path("state").exists())
        self.assertIn("T004", self.read("--check-order")["eligible"])

    def test_capability_snapshot_validation(self):
        for value in (True, -1, "2", 1.5):
            with self.subTest(value=value):
                os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(self.host | {"isolated_workers":value})
                self.invoke("--pull",reject=True)

    def test_strict_state_does_not_report_unavailable_peers(self):
        self.policy.unlink()
        self.tasks.write_text("- [ ] T001 [US1] a.py\n- [ ] T002 [US2] b.py\n")
        self.assertEqual(self.read("--queue-state")["eligible"], ["T001"])
        self.read("--pull","--worker-id","a")
        self.assertEqual(self.read("--queue-state")["eligible"], [])

    def test_flexible_group_does_not_discard_later_serial_task(self):
        self.order(mode="pull")
        tasks = []
        while (task := self.read("--task","resume")["task"]):
            tasks.append(task)
            self.tasks.write_text(self.tasks.read_text().replace("[ ] "+task, "[x] "+task))
            if len(tasks) == 3:
                break
        self.assertEqual(tasks, ["T004","T002","T001"])
        self.assertEqual(self.read("--queue-state")["status"], "complete")

    def test_gate_covers_dotted_child_story(self):
        self.tasks.write_text("- [ ] T001 [US01] Accept\n- [ ] T002 [US01.06-A] src/one.py\n")
        self.order(mode="pull", gates={"T001":{"story":"US01"}})
        self.assertEqual(self.read("--check-order")["eligible"], ["T002"])

    def test_conflicting_labels_cannot_bypass_gate(self):
        self.tasks.write_text("- [ ] T001 [US1] Accept\n- [ ] T002 [US2-A] [US1-B] a.py\n")
        self.order(mode="pull", gates={"T001":{"story":"US1"}})
        self.assertNotIn("T001", self.read("--check-order")["eligible"])

    def test_pull_final_waits_for_unrelated_release(self):
        self.tasks.write_text("- [ ] T001 Final\n- [ ] T002 Publish\n")
        self.order(mode="pull", final="T001")
        self.assertEqual(self.read("--task","resume")["task"], "T002")

    def test_story_wip_does_not_invert_same_story_for_unknown_scope(self):
        self.tasks.write_text("- [ ] T001 [US1] Research\n- [ ] T002 [US1] a.py\n")
        self.order(mode="pull")
        self.assertEqual(self.read("--task","resume")["task"], "T001")

    def test_every_backlog_permutation_obeys_dependencies_and_converges(self):
        from itertools import permutations
        self.order(mode="pull", requires={"T002": ["T001"]},
                   gates={"T003": {"story": "US1"}}, final="T004")
        lines = ["- [ ] T001 [US1-A] src/a.ts\n", "- [ ] T002 [US1-B] src/b.ts\n",
                 "- [ ] T003 [US1] Verify\n", "- [ ] T004 Deliver\n"]
        for case in permutations(lines):
            with self.subTest(order=[line.split()[2] for line in case]):
                self.tasks.write_text("".join(case))
                for task in ("T001", "T002", "T003", "T004"):
                    self.assertEqual(self.read("--queue-state")["next"], task)
                    self.assertEqual(self.read("--pull")["next"], task)
                    self.tasks.write_text(self.tasks.read_text().replace("[ ] "+task, "[x] "+task))
                self.assertEqual(self.read("--queue-state")["status"], "complete")

    def test_tlc_depends_on_is_preserved_in_pull_mode(self):
        feature = Path(".specs/features/records")
        feature.mkdir(parents=True)
        (feature / "tasks.md").write_text("- [ ] S02 Publish\n  Depends on: S01\n- [ ] S01 Read\n")
        (feature / "task-order.json").write_text('{"version":1,"mode":"pull"}')
        self.assertEqual(self.read("--queue-state", "--feature", feature)["next"], "S01")
        self.assertEqual(self.read("--task", "resume", "--feature", feature)["task"], "S01")

    def test_locked_worker_scope_cannot_be_bypassed_by_a_serial_preview(self):
        self.order(mode="pull")
        self.tasks.write_text("- [ ] T001 [US1] src/a.py\n- [ ] T002 [US2] SRC/\n"
                              "- [ ] T003 [US3] tools/b.py\n")
        self.assertEqual(self.read("--pull","--worker-id","a")["next"], "T001")
        self.assertEqual(self.read("--pull","--worker-id","b")["next"], "T003")
        self.assertEqual(self.read("--pull")["eligible"], [])
        self.assertEqual(self.read("--queue-state")["status"], "blocked")
