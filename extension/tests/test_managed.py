"""Managed source lifecycle, with the same byte-counting endpoint as review tests."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import slices
if __package__:
    from . import test_review
else:
    import test_review


class ManagedSources(unittest.TestCase):
    # Reuse the CLI fixture without inheriting the other class's test cases.
    invoke = test_review.ReviewCLI.invoke
    lookup = test_review.ReviewCLI.lookup
    status = test_review.ReviewCLI.status

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        clean = patch.dict("os.environ", {"SPECIFY_FEATURE": "001-library"})
        clean.start()
        self.addCleanup(clean.stop)
        self.store = self.tasks.parent / "slices" / "tasks"
        self.original = b"# Tasks\r\n\r\n" + b"".join(
            f"- [ ] T{i:03} Return book {i} and keep its receipt.\r\n".encode()
            for i in range(40))
        self.tasks.write_bytes(self.original)
        self.rules = self.memory.read_bytes()

    def review(self, *options):
        menu = json.loads(self.invoke("--review", "--force-slices", "--limit", 220, *options))
        self.ref = ("--review-id", menu["review_id"])
        first, last = menu["files"][str(self.tasks)]
        self.assertLess(first, last)
        return menu, list(range(first, last + 1))

    def parts(self):
        return {p: p.read_bytes() for p in sorted(self.store.glob("*.md"))}

    def assert_index(self, expected):
        parts = self.parts()
        self.assertGreater(len(parts), 1)
        self.assertEqual(b"".join(parts.values()), expected)
        index = self.tasks.read_text()
        for number, path in enumerate(parts, 1):
            self.assertEqual(path.name, f"{number:03}.md")
            self.assertIn(f"](slices/tasks/{path.name})", index)

    def reconstruct(self, numbers):
        restored = bytearray()
        for number in numbers:
            header, separator, text = self.invoke("--page", number, *self.ref).partition("\n")
            self.assertTrue(separator)
            self.assertIn(str(self.tasks), header)
            restored.extend(text.encode())
        return bytes(restored)

    def restore(self, reject=False):
        with patch.object(slices, "discover", side_effect=AssertionError("Online restore")):
            self.invoke("--restore", reject=reject)

    def test_managed_review_retains_single_page_and_exact_original(self):
        menu, numbers = self.review()
        self.assertIsNone(menu["available"])
        self.assert_index(self.original)
        self.assertEqual(self.memory.read_bytes(), self.rules)
        self.assertGreater(len(self.parts()), 1)
        self.assertTrue(set(self.lookup("T010")) & set(numbers))
        self.assertEqual(self.status()["emitted"], [])
        self.assertEqual(self.reconstruct(numbers), self.original)
        self.assertEqual(self.status()["emitted"], numbers)
        self.assertTrue(self.status()["remaining"])

    def test_repeat_review_excludes_generated_parts(self):
        first, _ = self.review()
        self.assert_index(self.original)
        second, numbers = self.review()
        self.assertEqual(set(first["files"]), {str(self.tasks), str(self.memory)})
        self.assertEqual(second["files"], first["files"])
        self.assert_index(self.original)
        self.assertEqual(self.reconstruct(numbers), self.original)

    def edit_part(self):
        part = next(path for path, data in self.parts().items() if b"T010" in data)
        part.write_bytes(part.read_bytes().replace(b"T010", b"T999"))
        return self.original.replace(b"T010", b"T999")

    def test_offline_restore_includes_edits_and_removes_generated_parts(self):
        self.review()
        self.assert_index(self.original)
        edited = self.edit_part()
        self.restore()
        self.assertEqual(self.tasks.read_bytes(), edited)
        self.assertEqual(self.memory.read_bytes(), self.rules)
        self.assertFalse(self.store.exists())
        changed = edited + b"- [ ] T888 Check revised policy.\r\n"
        self.tasks.write_bytes(changed)
        _, numbers = self.review()
        self.assert_index(changed)
        self.assertEqual(self.reconstruct(numbers), changed)

    def test_modified_index_never_overwritten(self):
        self.review()
        self.assert_index(self.original)
        parts = self.parts()
        changed = self.tasks.read_bytes() + b"User changes.\n"
        self.tasks.write_bytes(changed)
        self.invoke("--review", "--force-slices", reject=True)
        self.restore(reject=True)
        self.assertEqual(self.tasks.read_bytes(), changed)
        self.assertEqual(self.parts(), parts)

    def test_part_edit_invalidates_old_review_and_survives_refresh(self):
        self.review()
        page, = self.lookup("T010")
        edited = self.edit_part()
        self.invoke("--page", page, *self.ref, reject=True)
        _, numbers = self.review()
        self.assertEqual(self.lookup("T010"), [])
        self.assertTrue(self.lookup("T999"))
        self.assertEqual(self.reconstruct(numbers), edited)

    def test_missing_part_blocks_restore_and_review(self):
        self.review()
        index = self.tasks.read_bytes()
        (self.store / "001.md").unlink()
        remaining = self.parts()
        self.restore(reject=True)
        self.invoke("--review", "--force-slices", reject=True)
        self.assertEqual(self.tasks.read_bytes(), index)
        self.assertEqual(self.parts(), remaining)

    def test_keep_originals_reads_pages_without_managing_sources(self):
        _, numbers = self.review("--keep-originals")
        self.assertEqual(self.tasks.read_bytes(), self.original)
        self.assertFalse(self.parts())
        self.assertEqual(self.reconstruct(numbers), self.original)

    def test_failed_review_never_removes_source(self):
        self.tasks.write_bytes(b"~~~\n" + b"x" * 800 + b"\n~~~")
        before = self.tasks.read_bytes()
        self.invoke("--review", "--force-slices", "--limit", 48, reject=True)
        self.assertEqual(self.tasks.read_bytes(), before)
        self.assertEqual(self.memory.read_bytes(), self.rules)

    def test_interrupted_publication_restores_previous_parts(self):
        self.review()
        before = self.parts()
        index = self.tasks.read_bytes()
        with patch("scripts.layout.os.replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                slices.layout.replace(self.tasks, self.original,
                                      [self.original[:110], self.original[110:]])
        self.assertEqual(self.tasks.read_bytes(), index)
        self.assertEqual(self.parts(), before)

    def test_existing_directory_is_never_claimed(self):
        self.store.mkdir(parents=True)
        other = self.store / "001.md"
        other.write_bytes(b"existing user content")
        self.invoke("--review", "--force-slices", "--limit", 220, reject=True)
        self.assertEqual(other.read_bytes(), b"existing user content")
        self.assertEqual(self.tasks.read_bytes(), self.original)

    def test_symlink_in_parts_refuses_restore(self):
        self.review()
        target = self.store / "001.md"
        target.unlink()
        target.symlink_to(self.memory.resolve())
        self.restore(reject=True)
        self.assertEqual(self.memory.read_bytes(), self.rules)

    def test_find_and_read_use_logical_source(self):
        self.review()
        result = json.loads(self.invoke("--find", "T010"))
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["matches"][0]["source"], str(self.tasks))
        self.assertIn("T010", self.invoke("--find", "T010", "--read", 2048))

    def test_missing_index_refuses_to_hide_parts(self):
        self.review()
        self.tasks.unlink()
        before = self.parts()
        self.restore(reject=True)
        self.assertEqual(self.parts(), before)
