"""Admission must respect the task queue, file scopes and observed resources."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from scripts import schedule, layout


class StorySchedule(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(workspace.name)
        self.folder = Path("specs/001-library")
        self.folder.mkdir(parents=True)
        self.tasks = self.folder / "tasks.md"
        self.tasks.write_text("- [ ] T001 [US1] Loans\n- [ ] T002 [US1] Receipt\n"
                              "- [ ] T003 [US2] Books\n- [ ] T004 [US3] Deploy\n")
        self.policy = self.folder / "story-schedule.json"
        self.rows = [
            dict(story="US1", tasks=["T001", "T002"], depends_on=[], paths=["src/loans/"]),
            dict(story="US2", tasks=["T003"], depends_on=[], paths=["src/books/"]),
            dict(story="US3", tasks=["T004"], depends_on=["US1", "US2"], paths=["ops/"]),
        ]
        self.slots = [dict(is_processing=False, n_ctx=8192) for _ in range(3)]
        self.hardware = dict(cpu=8, available_mib=16384, gpu_free_mib=2048)
        self.inputs = dict(capacity=8192, used=1024, reserve=2048, slots=self.slots,
                           metrics=dict(processing=0, deferred=0), hardware=self.hardware, model="local", caller=3)

    def run_plan(self, **config):
        self.policy.write_text(json.dumps(dict(enabled=True, max_workers=3, stories=self.rows) | config))
        return schedule.plan(self.folder, **self.inputs)

    def test_distinct_hyphenated_task_ids_are_scheduled(self):
        raw = self.tasks.read_text().replace("T001", "T055-A").replace("T002", "T055-B")
        self.tasks.write_text(raw.replace("T055-A [US1] Loans", "**T055-A [US1] Loans**"))
        self.rows[0]["tasks"] = ["T055-A", "T055-B"]
        self.assertEqual([item["task"] for item in self.run_plan()["assignments"]], ["T055-A", "T003"])

    def test_reads_sliced_order_and_one_task_per_story(self):
        raw = self.tasks.read_bytes()
        layout.replace(self.tasks, raw, raw.splitlines(keepends=True))
        result = self.run_plan(stories=self.rows[::-1])
        self.assertEqual(result["mode"], "parallel")
        self.assertEqual(result["workers"], 2)
        self.assertEqual([item["task"] for item in result["assignments"]], ["T001", "T003"])
        self.assertEqual(layout.read(self.tasks), raw)
        self.assertEqual(self.run_plan(max_workers=1)["workers"], 1)

    def test_dependencies_and_completion(self):
        self.rows[1]["depends_on"] = ["US1"]
        self.assertEqual(self.run_plan()["workers"], 1)
        self.tasks.write_text(self.tasks.read_text().replace("[ ]", "[x]", 2))
        self.assertEqual(self.run_plan()["assignments"][0]["task"], "T003")
        self.tasks.write_text(self.tasks.read_text().replace("[ ]", "[~]"))
        self.assertEqual(self.run_plan()["workers"], 0)

    def test_transitive_incomplete_dependency(self):
        self.rows[0]["depends_on"] = ["US2"]
        self.rows[1]["depends_on"] = ["US3"]
        self.rows[2]["depends_on"] = []
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T003", "[x] T003"))
        self.assertEqual(self.run_plan()["assignments"], [])

    def test_no_bypass_of_unmapped_tasks(self):
        self.assertEqual(schedule.plan(self.folder, **self.inputs)["workers"], 1)
        self.assertEqual(self.run_plan(enabled=False)["workers"], 1)
        self.rows[0]["tasks"].remove("T002")
        self.assertEqual(self.run_plan()["workers"], 1)
        self.rows.pop(0)
        self.rows.pop()
        self.assertEqual(self.run_plan()["assignments"], [dict(story="US1", task="T001", paths=[])])

    def test_overlapping_scopes(self):
        for path in ("src/loans/a.py", "SRC/", "src/loans"):
            with self.subTest(path=path):
                self.rows[1]["paths"] = [path]
                self.assertEqual(self.run_plan()["mode"], "serial")

    def test_unsafe_paths(self):
        Path("alias").symlink_to("src")
        for path in ("", ".", "../src", "/src", "C:\\src", ".git/config", "alias/foo", "src/*"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.rows[1]["paths"] = [path]
                self.run_plan()

    def test_invalid_graph(self):
        for field, value in (("depends_on", ["US3"]), ("depends_on", ["missing"]),
                             ("tasks", ["T999"]), ("tasks", ["T003"]), ("story", "US2")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_plan(stories=[self.rows[0] | {field: value}, *self.rows[1:]])

    def test_resource_limits(self):
        self.run_plan()
        for args in (
            dict(used=None), dict(reserve=None), dict(capacity=4000), dict(model=""),
            dict(slots=self.slots[:1]), dict(slots=[*self.slots, dict(is_processing=False, n_ctx=4096)]),
            dict(metrics=dict(processing=0, deferred=1)), dict(metrics={}),
            dict(hardware=self.hardware | {"cpu": 3}), dict(hardware=self.hardware | {"available_mib": 4095}),
            dict(hardware=self.hardware | {"gpu_free_mib": 768}), dict(hardware={}),
        ):
            with self.subTest(args=args):
                result = schedule.plan(self.folder, **(self.inputs | args))
                self.assertEqual(result["mode"], "serial")
                self.assertTrue(result["reasons"])
        self.slots[0]["is_processing"] = True
        self.assertEqual(self.run_plan()["workers"], 0)
        self.inputs["metrics"]["processing"] = 1
        self.assertEqual(self.run_plan()["workers"], 2)
        self.inputs["metrics"]["processing"] = 2
        self.slots[1]["is_processing"] = True
        self.assertEqual(self.run_plan()["workers"], 1)

    def test_automatic_scope_without_manifest_or_parallel_marker(self):
        self.tasks.write_text("- [ ] T001 [US1] Update \x60src/loans.py\x60\n"
                              "- [ ] T002 [US2] Add the book form\n"
                              "- [ ] T003 [US3] Deploy \x60ops/jobs.yml\x60\n")
        paths = self.folder / "task-units.json"
        paths.write_text(json.dumps({"T002": [["Edit src/books/form.ts", "Verify tests/books.ts"]]}))
        result = schedule.plan(self.folder, **self.inputs)
        self.assertEqual(result["mode"], "parallel")
        self.assertEqual(result["assignments"], [
            dict(story="US1", task="T001", paths=["src/loans.py"]),
            dict(story="US2", task="T002", paths=["src/books/form.ts", "tests/books.ts"]),
        ])
        paths.write_text(json.dumps({"T002": [["Edit src/books/form.ts", "Verify src/loans.py"]]}))
        self.assertEqual(schedule.plan(self.folder, **self.inputs)["mode"], "serial")

    def test_automatic_discovery_preserves_barriers(self):
        for work in ("QA src/b.py", "after T001 in src/b.py", "Work on orders", "src/a.py",
                     "Alter shared src/b.py", "depends on US1 in src/b.py", "src/.../b.py"):
            self.tasks.write_text(f"- [ ] T001 [US1] src/a.py\n- [ ] T002 [US2] {work}\n"
                                  "- [ ] T003 [US3] src/c.py\n")
            with self.subTest(work=work):
                self.assertEqual(schedule.plan(self.folder, **self.inputs)["workers"], 1)
        self.tasks.write_text("One story at a time\n- [ ] T001 [US1] src/a.py\n- [ ] T002 [US2] src/b.py\n")
        self.assertEqual(schedule.plan(self.folder, **self.inputs)["mode"], "serial")

    def test_automatic_shared_root_file_is_a_conflict(self):
        self.tasks.write_text("- [ ] T001 [US1] src/a.js and package.json\n"
                              "- [ ] T002 [US2] src/b.js and package.json\n")
        self.assertEqual(schedule.plan(self.folder, **self.inputs)["workers"], 1)

    def test_mismatched_story_and_duplicate_task_cannot_grant_permission(self):
        with self.assertRaises(ValueError):
            self.run_plan(stories=[dict(self.rows[0], story="different")])
        self.tasks.write_bytes(self.tasks.read_bytes() + b"- [ ] T001 [US1] Duplicate\n")
        with self.assertRaises(ValueError):
            self.run_plan()
