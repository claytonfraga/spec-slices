"""Read literal task declarations without selecting work or modifying the workspace."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts import layout, slices

if __package__:
    from . import test_review
else:
    import test_review


class TaskFacts(unittest.TestCase):
    setUp = test_review.ReviewCLI.setUp
    invoke = test_review.ReviewCLI.invoke

    def facts(self, task="T010"):
        return json.loads(self.invoke("--facts", task))

    def test_native_fields_ignore_examples_titles_and_nested_blocks(self):
        self.tasks.write_text(
            "- [ ] T010 Depends on: T991\n  **Depende de:** T003a-UI, T004b\n"
            "  \n  > Depends on: T992\n\n  ~~~\n  Depends on: T993\n  ~~~\n\n"
            "  - Depends on: T994\n\n  ### Depends on: T995\n\n"
            "  `Depends on: T996`\n\n  <!-- Depends on: T997 -->\n"
            "- [x] T011 Build\n  Depends on: T003a-UI\n"
            "- [ ] T003a-UI Set up\n- [ ] T004b Test\n")
        self.assertEqual(self.facts(), dict(task="T010", marker=" ", sources={
            str(self.tasks): {"requires": ["T003a-UI", "T004b"]}}))
        self.assertEqual(self.facts("T011"), dict(task="T011", marker="x", sources={
            str(self.tasks): {"requires": ["T003a-UI"]}}))
        self.assertEqual(self.facts("T003a-UI")["sources"], {})

    def test_prose_order_story_tags_and_paths_do_not_imply_dependencies(self):
        self.tasks.write_text(
            "- [ ] T010 [US1] src/a.py\n"
            "- [ ] T011 [US1] Após T010, verificar src/a.py.\n"
            "- [ ] T012 Ship after T010.\n"
            "- [ ] T013 Depende de T010 e T011.\n"
            "- [ ] T014 Step depends on T010 and T011.\n"
            "- [ ] T015 Step\n  After T010, run the checks.\n  Não depende de T011.\n")
        for key in ("T011", "T012", "T013", "T014", "T015"):
            with self.subTest(key=key):
                self.assertEqual(self.facts(key), dict(task=key, marker=" ", sources={}))

    def test_each_source_is_preserved_without_resolving_or_enforcing_links(self):
        self.tasks.write_text("- [ ] T010 Ship\n  Depends on: T011\n- [ ] T011 Build\n  Depends on: T010\n")
        order = self.tasks.with_name("task-order.json")
        order.write_text(json.dumps(dict(version=1, requires={"T010": ["T999"], "T011": []}, final="T010")))
        stories = self.tasks.with_name("story-schedule.json")
        stories.write_text(json.dumps(dict(enabled=True, stories=[
            dict(story="US5", tasks=["T010"], depends_on=["US2"])])))
        gates = self.tasks.with_name("release-gates.json")
        gates.write_text(json.dumps(dict(gates={"T011": {"release": ["T010"]}})))
        guard = self.tasks.with_name("guardrail-input.json")
        guard.write_text(json.dumps(dict(blocked={"T010": "Pending review"})))
        before = {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}
        self.assertEqual(self.facts()["sources"], {
            str(self.tasks): {"requires": ["T011"]},
            str(order): {"requires": ["T999"], "final": True},
            str(stories): {"story": "US5", "depends_on": ["US2"]},
            str(gates): {"released_by": ["T011"]},
            str(guard): {"blocked": "Pending review"},
        })
        self.assertEqual(self.facts("T011")["sources"], {
            str(self.tasks): {"requires": ["T010"]},
            str(order): {"requires": []},
            str(gates): {"gates": {"release": ["T010"]}},
        })
        slices.endpoint.assert_not_called()
        self.assertEqual(before, {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()})
        self.assertEqual(json.loads(self.invoke("--task", "T010"))["task"], "T010")

    def test_read_logical_task_across_source_parts(self):
        blocks = [b"- [~] T010 Return\r\n", b"  Depends on: T013\r\n", b"- [ ] T013 Issue\r\n"]
        raw = b"".join(blocks)
        self.tasks.write_bytes(raw)
        layout.replace(self.tasks, raw, blocks, (True, False))
        self.assertEqual(self.facts(), dict(task="T010", marker="~", sources={
            str(self.tasks): {"requires": ["T013"]}}))
        self.assertEqual(layout.parts(self.tasks), blocks)

    def test_rejects_ambiguous_ids_and_malformed_declarations(self):
        for key in ("T01", "T010.1", "T999", "next", "resume"):
            self.invoke("--facts", key, reject=True)
        self.tasks.write_bytes(self.tasks.read_bytes() + b"- [ ] T010 Duplicate\n")
        self.invoke("--facts", "T010", reject=True)
        for field in ("T011 or T012", "T011, T011"):
            self.tasks.write_text(f"- [ ] T010 Build\n  Depends on: {field}\n- [ ] T011 Done\n")
            self.invoke("--facts", "T010", reject=True)
            self.assertEqual(self.facts("T011")["sources"], {})
        self.tasks.with_name("task-order.json").write_text('{"requires": {}, "requires": {}}')
        self.invoke("--facts", "T011", reject=True)

    def test_rejects_removed_commands_and_task_aliases(self):
        for alias in ("next", "resume"):
            self.invoke("--task", alias, reject=True)
        for args in (
            ("--schedule",), ("--pull",), ("--candidates",), ("--check-order",),
            ("--queue-state",), ("--preview-migration",), ("--choose", "T010"),
            ("--release-worker", "one"), ("--worker-id", "one"), ("--agent-workers", "1"),
            ("--queue-version", "v"), ("--reason", "test"), ("--exclude-task", "T010"),
            ("--current-session",), ("--isolated-runtime",), ("--context-session", "session"),
            ("--retry-context", "id"), ("--after", "T010.1"), ("--evidence", "proof"),
            ("--task", "resume", "--after", "T010.1", "--evidence", "proof"),
        ):
            output = StringIO()
            with self.subTest(args=args), patch.object(sys, "argv", ["slices.py", *args]), \
                    redirect_stdout(output), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as rejected:
                    slices.main()
                self.assertEqual(rejected.exception.code, 2)
                self.assertEqual(output.getvalue(), "")
