"""Synthetic pull admission. None of these tests contacts a model server."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import leases, schedule


class AdaptiveSchedule(unittest.TestCase):
    ids = ["T101", "T102", "T103", "T104"]

    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(workspace.name)
        state = patch.dict(os.environ, XDG_STATE_HOME=str(Path.cwd() / "state"))
        state.start()
        self.addCleanup(state.stop)
        self.folder = Path("specs/001-demo")
        self.folder.mkdir(parents=True)
        self.tasks = self.folder / "tasks.md"
        self.tasks.write_text("- [ ] T101 [US10] src/one.py\n- [ ] T102 [US10] src/two.py\n"
                              "- [ ] T103 [US20] src/three.py\n- [ ] T104 [US4] src/four.py\n")
        self.policy = self.folder / "story-schedule.json"
        self.rows = [
            dict(story="US10", tasks=self.ids[:2], depends_on=[], paths=["src/"],
                 task_scopes={"T101": {"paths": ["src/one.py"]}, "T102": {"paths": ["src/two.py"]}}),
            dict(story="US20", tasks=["T103"], depends_on=[], paths=["src/three.py"]),
            dict(story="US4", tasks=["T104"], depends_on=[], paths=["src/four.py"]),
        ]
        self.scopes = self.rows[0]["task_scopes"]
        self.order(mode="pull")

    def order(self, **config):
        (self.folder / "task-order.json").write_text(json.dumps(dict(version=1, **config)))

    def configure(self, **config):
        self.policy.write_text(json.dumps(dict(enabled=True, stories=self.rows) | config))

    def plan(self, **options):
        inputs = dict(capacity=32768, used=100, reserve=4096, slots=[], metrics={},
                      hardware={}, model="simulated", isolated=3)
        return schedule.plan(self.folder, **(inputs | options))

    def test_sibling_tasks_with_and_without_a_manifest(self):
        for manifest in (False, True):
            if manifest:
                self.configure()
            with self.subTest(manifest=manifest):
                assignments = self.plan()["assignments"]
                self.assertEqual([(a["story"], a["task"]) for a in assignments],
                                 [("US10", "T101"), ("US10", "T102"), ("US20", "T103")])
                self.assertEqual(assignments[0]["paths"], ["src/one.py"])

    def test_capacity_and_explicit_limits(self):
        self.configure()
        for count in (0, 1, 2, 3, 4, 12):
            with self.subTest(count=count):
                plan = self.plan(isolated=count)
                self.assertEqual(plan["selected"], self.ids[:count])
                self.assertEqual(plan["eligible"], self.ids)
                self.assertEqual(set(plan["waiting"]), set(self.ids[count:]))
                self.assertEqual(plan["available"], count)
        self.assertEqual(self.plan(caller=2)["workers"], 2)
        self.assertEqual(self.plan(infrastructure=1)["workers"], 1)
        self.configure(max_workers=2)
        self.assertEqual(self.plan(isolated=8)["workers"], 2)

    def test_project_ceiling_counts_only_project_leases(self):
        self.configure(max_workers=2)
        host = dict(isolated=4, occupied=3, available=1)
        self.assertEqual(self.plan(**host, worker="one", claim=True)["next"], "T101")
        self.assertEqual(self.plan(**host)["workers"], 0)
        host.update(occupied=2, available=2)
        self.assertEqual(self.plan(**host)["selected"], ["T102"])
        self.plan(**host, worker="two", claim=True)
        self.assertEqual(self.plan(isolated=8)["workers"], 0)

    def test_no_speculative_capacity(self):
        self.configure()
        for change in (dict(isolated=None), dict(isolated=None, caller=5),
                       dict(model=""), dict(used=None), dict(reserve=None),
                       dict(capacity=5996), dict(available=0), dict(occupied=3)):
            with self.subTest(change=change):
                result = self.plan(**change)
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["workers"], 0)
                self.assertTrue(result["reasons"])
        self.assertEqual(schedule.single(self.folder)["next"], "T101")
        self.assertFalse(Path("state").exists())

    def test_reads_and_ancestor_conflicts(self):
        self.rows[0]["reads"] = ["common/"]
        self.rows[1]["reads"] = ["COMMON/guide.md"]
        self.configure()
        self.assertEqual(self.plan()["selected"], self.ids[:3])
        for scope in (dict(paths=["SRC/one.py"]), dict(paths=["src/"]),
                      dict(reads=["src/one.py"]), dict(paths=["common/config"])):
            with self.subTest(scope=scope):
                self.scopes["T102"] = dict(paths=["src/two.py"]) | scope
                self.configure()
                result = self.plan()
                self.assertEqual(result["selected"], ["T101", "T103", "T104"])
                self.assertIn("T101", result["waiting"]["T102"])

    def test_resources_priority_exclusive_and_inheritance(self):
        for resource in ("migration:db", "artifact:package", "env:qa"):
            self.rows[0].update(resources=[resource])
            self.scopes["T102"].update(priority=9, resources=["another"])
            self.configure()
            result = self.plan()
            self.assertEqual(result["selected"], ["T102", "T103", "T104"])
            self.assertIn(resource, result["waiting"]["T101"])
        self.scopes["T102"]["exclusive"] = True
        self.configure()
        self.assertEqual(self.plan()["selected"], ["T102"])
        self.rows[0].pop("resources")
        self.scopes["T102"] = {}
        self.configure()
        self.assertEqual(self.plan()["selected"], ["T101", "T103", "T104"])
        self.scopes["T102"] = {"paths": []}
        self.configure()
        self.assertEqual(self.plan()["selected"], ["T101", "T103", "T104"])

    def test_order_waits_and_completion(self):
        self.configure()
        self.order(mode="pull", requires={"T102": ["T101"], "T104": ["T102"]},
                   blocked={"T101": "Awaiting review"})
        result = self.plan()
        self.assertEqual(result["selected"], ["T103"])
        self.assertEqual(set(result["waiting"]), {"T101", "T102", "T104"})
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T101", "[x] T101"))
        result = self.plan()
        self.assertEqual(result["completed"], ["T101"])
        self.assertEqual(result["selected"], ["T102", "T103"])
        self.assertIn("T104", result["waiting"])

    def test_strict_and_flexible_do_not_gain_intra_story_parallelism(self):
        self.configure()
        self.order()
        self.assertEqual(self.plan()["selected"], ["T101"])
        self.order(flexible=[self.ids])
        self.assertEqual(self.plan()["selected"], ["T101", "T103", "T104"])

    def test_free_slots_and_occupancy_are_not_debited_twice(self):
        self.configure()
        self.assertEqual(self.plan(worker="one", claim=True)["selected"], ["T101"])
        for options in (dict(available=2), dict(occupied=1), dict(isolated=None, available=2)):
            with self.subTest(options=options):
                result = self.plan(**options)
                self.assertEqual(result["active"], ["T101"])
                self.assertEqual(result["selected"], ["T102", "T103"])
        self.assertEqual(self.plan(occupied=2)["selected"], ["T102"])
        self.assertEqual(self.plan(isolated=0)["selected"], [])
        self.assertEqual(self.plan(isolated=0, worker="one")["next"], "T101")
        self.assertEqual(self.plan(isolated=4)["selected"], self.ids[1:])

    def test_static_free_reports_cover_only_one_grant_until_release_or_refresh(self):
        self.configure()
        for observation in (dict(isolated=4, occupied=3, available=1),
                            dict(isolated=4, occupied=3), dict(isolated=None, available=1)):
            with self.subTest(observation=observation):
                self.assertEqual(self.plan(**observation, worker="one", claim=True)["next"], "T101")
                # A context refresh and renewal must not manufacture a fresh worker slot.
                self.assertEqual(self.plan(worker="one", claim=True)["next"], "T101")
                self.assertEqual(self.plan(**observation, worker="two", claim=True, used=120)["workers"], 0)
                self.assertEqual(self.plan(**observation)["available"], 0)
                leases.release(self.folder, "one")
                self.assertEqual(self.plan(**observation)["available"], 1)

    def test_fresh_occupancy_includes_previous_reservation(self):
        self.configure()
        first = dict(isolated=4, occupied=2, available=2)
        next_report = dict(isolated=4, occupied=3, available=1)
        self.plan(**first, worker="one", claim=True)
        self.assertEqual(self.plan(**first)["available"], 1)
        self.assertEqual(self.plan(**next_report, worker="two", claim=True)["next"], "T102")
        self.assertEqual(self.plan(**next_report)["available"], 0)
        leases.release(self.folder, "two")
        self.assertEqual(self.plan(**next_report)["available"], 1)

    def test_priority_respects_waits_and_drains_exclusive_and_unknown_work(self):
        self.scopes["T102"].update(priority=5, exclusive=True)
        self.rows[2]["paths"] = []
        self.configure()
        self.order(mode="pull", blocked={"T102": "Review required"})
        self.assertEqual(self.plan(worker="one", claim=True)["next"], "T101")
        self.order(mode="pull")
        plan = self.plan()
        self.assertIn("T101", plan["waiting"]["T102"])
        self.assertEqual(plan["selected"], ["T103"])
        for task in self.ids:
            if task != "T101":
                self.assertEqual(self.plan(worker="one", claim=True)["next"], task)
            self.tasks.write_text(self.tasks.read_text().replace(f"[ ] {task}", f"[x] {task}"))
        self.assertEqual(self.plan()["status"], "complete")

    def test_local_ram_headroom_limits_repeated_claims(self):
        local = dict(slots=[dict(is_processing=False, n_ctx=32768)] * 4,
                     hardware=dict(cpu=8, available_mib=2048, gpu_free_mib=4096),
                     metrics=dict(processing=0, deferred=0))
        self.assertEqual(self.plan(**local, worker="one", claim=True)["next"], "T101")
        self.assertEqual(self.plan(**local, worker="two", claim=True)["workers"], 0)

    def test_assignment_does_not_wait_for_an_unclaimed_peer(self):
        self.rows[1]["paths"] = ["src/two.py"]
        self.configure()
        result = self.plan(worker="one", claim=True)
        self.assertEqual(result["selected"], ["T101"])
        self.assertIn("T103", result["eligible"])
        self.assertNotIn("T103", result["waiting"])

    def test_skip_failed_task_but_preserve_strict_order(self):
        self.configure()
        result = self.plan(exclude=["T101"])
        self.assertEqual(result["selected"], self.ids[1:])
        self.assertIn("T101", result["waiting"])
        self.order()
        self.assertEqual(self.plan(exclude=["T101"])["selected"], [])

    def test_invalid_scope_never_grants_permission(self):
        for invalid in (dict(priority=True), dict(exclusive=1), dict(resources=[""]),
                        dict(reads=["../secret"]), dict(paths=[".git/index"]), dict(other=[])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.scopes["T101"] = invalid
                self.configure()
                self.plan()
        self.scopes["T101"] = {}
        self.scopes["T103"] = {}
        self.configure()
        with self.assertRaises(ValueError):
            self.plan()
