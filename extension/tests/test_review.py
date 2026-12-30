"""Exercise the review CLI with a deterministic byte-counting local endpoint."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import slices


class ReviewCLI(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(work.name)
        self.model = "fixture"
        self.window = 8192
        self.tasks = Path("specs/001-library/tasks.md")
        self.tasks.parent.mkdir(parents=True)
        self.memory = Path(".specify/memory/constitution.md")
        self.memory.parent.mkdir(parents=True)
        self.memory.write_text("# Rules\n\nRetain the original record.\n")
        self.tasks.write_bytes(
            b"# Tasks\r\n\r\n- [ ] T010 Return a book.\r\n"
            b"- [~] T011 ~~Remove the old record.~~\r\n"
            b"- [X] T012 ~~Cancelled despite the check mark.~~\r\n"
            b"- [ ] T013 Keep the receipt.\r\n"
        )
        clean = patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                        if not k.startswith(("SPEC_SLICES_", "CODEX_"))}, clear=True)
        clean.start()
        os.environ["SPEC_SLICES_URL"] = "http://127.0.0.1:8080"
        self.addCleanup(clean.stop)
        server = patch.object(slices, "endpoint",
                              side_effect=lambda *a, **kw: (self.model, self.window, len))
        server.start()
        self.addCleanup(server.stop)

    def invoke(self, *args, reject=False):
        out = StringIO()
        with patch.object(sys, "argv", ["slices.py", *map(str, args)]), \
                redirect_stdout(out), redirect_stderr(StringIO()):
            if reject:
                with self.assertRaises((ValueError, SystemExit)) as failure:
                    slices.main()
                if isinstance(failure.exception, SystemExit):
                    self.assertNotEqual(failure.exception.code, 0)
                self.assertEqual(out.getvalue(), "")
                return
            slices.main()
        return out.getvalue()

    def start(self, *args):
        menu = json.loads(self.invoke("--review", "--force-slices", *args))
        self.assertTrue(menu["review_id"])
        self.assertGreater(menu["pages"], 0)
        self.ref = ("--review-id", menu["review_id"])
        return menu

    def lookup(self, text):
        return json.loads(self.invoke("--map", text, *self.ref))["pages"]

    def status(self):
        return json.loads(self.invoke("--status", *self.ref))

    def test_unknown_usage_and_focus_keep_full_inventory(self):
        menu = self.start("--focus", "T010", "--limit", 180)
        self.assertIsNone(menu["available"])
        self.assertTrue(self.lookup("T011"))
        self.assertTrue(self.lookup("original record"))

    def test_ambiguous_workspace_and_feature_scope(self):
        other = Path("specs/002-catalog/tasks.md")
        other.parent.mkdir()
        other.write_text("- [ ] T010 Other feature only.\n")
        self.invoke("--review", "--force-slices", reject=True)
        self.start("--feature", "001-library")
        self.assertTrue(self.lookup("T010"))
        self.assertFalse(self.lookup("Other feature only"))
        self.assertTrue(self.lookup("original record"))

    def test_active_feature_pointer(self):
        other = Path("specs/002-catalog/tasks.md")
        other.parent.mkdir()
        other.write_text("- [ ] T010 Other feature only.\n")
        Path(".specify/feature.json").write_text(json.dumps({"feature_directory": str(other.parent)}))
        self.start()
        self.assertTrue(self.lookup("Other feature only"))
        self.assertFalse(self.lookup("Return a book"))

    def test_identifier_boundary_and_literal_phrase(self):
        self.tasks.write_text("T0100 and XT010 are unrelated.\n\nKeep a [copy] here.\n")
        self.start()
        self.assertFalse(self.lookup("T010"))
        self.assertTrue(self.lookup("T0100"))
        self.assertTrue(self.lookup("a [copy] here"))
        self.assertFalse(self.lookup("a .* here"))

    def test_all_occurrences_and_distinct_delivery(self):
        self.tasks.write_text("".join(f"- T010 Record {n} remains available.\n" for n in range(30)))
        menu = self.start("--limit", 210)
        pages = self.lookup("T010")
        self.assertGreater(len(set(pages)), 1)
        before = self.status()
        self.assertEqual(before["emitted"], [])
        self.assertEqual(sorted(before["remaining"]), list(range(1, menu["pages"] + 1)))
        first = pages[0]
        for _ in range(2):
            self.assertIn("T010", self.invoke("--page", first, *self.ref))
        after = self.status()
        self.assertEqual(after["emitted"], [first])
        self.assertEqual(set(after["remaining"]), set(before["remaining"]) - {first})

    def test_labels_budget_and_byte_coverage(self):
        limit = 170
        originals = {str(p): p.read_bytes() for p in (self.tasks, self.memory)}
        menu = self.start("--limit", limit)
        recovered = {p: b"" for p in originals}
        for number in range(1, menu["pages"] + 1):
            page = self.invoke("--page", number, *self.ref).encode()
            self.assertLessEqual(len(page), limit)
            labels = list(re.finditer(rb"^--- (.+?) \[(\d+):(\d+)\] ---\n", page, re.M))
            self.assertTrue(labels)
            for label in labels:
                path = label[1].decode()
                start, end = int(label[2]), int(label[3])
                self.assertEqual(start, len(recovered[path]))
                self.assertGreater(end, start)
                chunk = page[label.end():label.end() + end - start]
                self.assertEqual(chunk, originals[path][start:end])
                recovered[path] += chunk
        self.assertEqual(recovered, originals)
        self.assertEqual(self.status()["remaining"], [])

    def test_budget_cli(self):
        self.window = 4096
        self.invoke("--budget", "--used", 2472, reject=True)
        info = json.loads(self.invoke("--budget", "--explain", "--used", 2471))
        self.assertEqual(info["slice_budget"], 600)
        self.assertTrue(info["explanation"]["usage_known"])
        self.invoke("--review", "--force-slices", "--window", 2048, "--used", 1000, "--reserve", 600, reject=True)

    def test_explicit_budget(self):
        menu = self.start("--limit", 1800, "--window", 2048, "--used", 1000, "--reserve", 600)
        self.assertEqual(menu["available"], 448)

    def test_no_partial_delivery_when_usage_grows(self):
        self.start("--limit", 512)
        self.invoke("--page", 1, *self.ref, "--used", 8191, reject=True)
        self.assertEqual(self.status()["emitted"], [])

    def test_invalid_pages_do_not_count_as_delivered(self):
        menu = self.start()
        for number in (0, menu["pages"] + 1):
            self.invoke("--page", number, *self.ref, reject=True)
        self.assertEqual(self.status()["emitted"], [])

    def test_changed_source_rejects_and_refreshes(self):
        original = self.start()
        self.tasks.write_text("- [ ] T099 Replacement task.\n")
        self.invoke("--page", 1, *self.ref, reject=True)
        self.assertNotEqual(self.start()["review_id"], original["review_id"])
        self.assertTrue(self.lookup("T099"))

    def test_changed_server_rejects(self):
        self.start()
        self.model = "changed"
        self.invoke("--page", 1, *self.ref, reject=True)

    def test_changed_window_rejects(self):
        self.start()
        self.window //= 2
        self.invoke("--page", 1, *self.ref, reject=True)

    def test_impossible_navigation_budget_rejected(self):
        self.tasks.write_text("```\n" + "x" * 400 + "\n```\n")
        self.invoke("--review", "--force-slices", "--limit", 48, reject=True)

    def test_page_needs_review_id(self):
        self.invoke("--page", 1, reject=True)

    def test_corrupt_object_never_marked_emitted(self):
        self.start()
        page = self.lookup("T010")[0]
        for obj in Path(".specify/.spec-slices/objects").glob("*.md"):
            if b"T010" in obj.read_bytes():
                obj.write_bytes(b"damaged")
        self.invoke("--page", page, *self.ref, reject=True)
        self.assertFalse(self.status()["emitted"])

    def test_sessions_do_not_share_receipts(self):
        self.start()
        self.invoke("--page", 1, *self.ref)
        self.start()
        self.assertFalse(self.status()["emitted"])

    def test_empty_file_is_visible(self):
        self.tasks.write_bytes(b"")
        self.assertEqual(self.start()["files"][str(self.tasks)], [])

    def test_reject_invalid_ids_and_page_numbers(self):
        self.start()
        for number in (0, -1, 999):
            self.invoke("--page", number, *self.ref, reject=True)
        self.invoke("--status", "--review-id", "../outside", reject=True)
        self.invoke("--review", "--force-slices", "--feature", "../outside", reject=True)

    def test_missing_literal_does_not_hide_an_exception(self):
        self.tasks.write_text("Always return books.\n\nExcept on public holidays.\n")
        menu = self.start("--focus", "vacation")
        self.assertEqual(menu["highlights"], [])
        self.assertIn("Except on public holidays", self.invoke(
            "--page", self.lookup("holidays")[0], *self.ref))

    def test_constitution_before_first_feature(self):
        self.tasks.unlink()
        self.tasks.parent.rmdir()
        self.assertEqual(list(self.start()["files"]), [str(self.memory)])
