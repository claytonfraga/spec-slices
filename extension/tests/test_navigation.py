"""Navigation belongs to the physical Markdown, never to the editable source."""
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import layout
if __package__:
    from . import test_review
else:
    import test_review


class Navigation(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        self.blocks = [b"# Tasks\r\n\r\n", b"- [ ] T055-A First line\r\n",
                       "  versão\r\n".encode(), b"  last line\r\n", b"- [ ] T055-B Next"]
        self.raw = b"".join(self.blocks)
        self.tasks.write_bytes(self.raw)
        self.folder = layout.directory(self.tasks)
        self.manifest = []
        for number, block in enumerate(self.blocks, 1):
            path = Path(hashlib.sha256(block).hexdigest())
            path.write_bytes(block)
            item = dict(path=str(path))
            if number in (2, 3):
                item["continues"] = True
            if number in (3, 4):
                item["continued"] = True
            self.manifest.append(item)

    def publish(self):
        key = str(self.tasks)
        layout.publish({key: dict(parts=self.manifest)}, {key: self.raw}, lambda _: None)

    def test_logical_offsets_and_reversible_links(self):
        self.publish()
        self.assertTrue(self.tasks.read_bytes().startswith(layout.NAV_PREFIX))
        self.assertIn(b"<!-- continuations:0110 -->", self.tasks.read_bytes())
        self.assertEqual(layout.parts(self.tasks), self.blocks)
        for i, block in enumerate(self.blocks, 1):
            rendered = (self.folder / f"{i:03}.md").read_bytes()
            self.assertEqual(rendered, layout.decorate(block, i, i in (3, 4), i in (2, 3)))
            self.assertEqual(Path(self.manifest[i-1]["path"]).read_bytes(), block)
        middle = (self.folder / "003.md").read_bytes()
        self.assertEqual(middle, b"[Prev](002.md)<!--ss:p--> [Next](004.md)<!--ss:n-->\n\n" + self.blocks[2])
        for key, indexes in (("T055-A", [2, 3, 4]), ("T055-B", [5])):
            packet = json.loads(self.invoke("--task", key, "--limit", 1800))
            self.assertEqual(packet["sources"], [str(self.folder / f"{i:03}.md") for i in indexes])
            self.assertEqual(packet["original"].encode(), b"".join(self.blocks[i-1] for i in indexes))
        self.publish()
        self.invoke("--restore")
        self.assertEqual(self.tasks.read_bytes(), self.raw)

    def test_edit_survives_restore(self):
        self.publish()
        part = self.folder / "003.md"
        part.write_bytes(part.read_bytes().replace(self.blocks[2], b"  revised\n"))
        self.invoke("--restore")
        self.assertEqual(self.tasks.read_bytes(), self.raw.replace(self.blocks[2], b"  revised\n"))

    def test_damaged_or_removed_navigation_stops_restore(self):
        self.publish()
        path = self.folder / "003.md"
        original = path.read_bytes()
        for damaged in (self.blocks[2], original.replace(b"002.md", b"099.md"),
                        original.replace(b"ss:n", b"bad"), original[1:]):
            path.write_bytes(damaged)
            self.invoke("--restore", reject=True)
            self.assertEqual(path.read_bytes(), damaged)
        path.write_bytes(original)
        index = self.tasks.read_bytes()
        for damaged in (index.replace(b"0110", b"0000"), index.replace(layout.NAV_PREFIX, layout.PREFIX)):
            self.tasks.write_bytes(damaged)
            self.invoke("--restore", reject=True)
            self.assertEqual(self.tasks.read_bytes(), damaged)

    def test_reject_unpaired_manifest_before_publication(self):
        for part, key, value in [(0, "continued", True), (2, "continued", False),
                                 (4, "continues", True), (3, "continues", 0)]:
            with patch.dict(self.manifest[part], {key: value}):
                with self.assertRaisesRegex(ValueError, "[Cc]ontinuation"):
                    self.publish()
            self.assertEqual(self.tasks.read_bytes(), self.raw)
            self.assertFalse(self.folder.exists())

    def test_atomic_republication_and_legacy_compatibility(self):
        layout.replace(self.tasks, self.raw, self.blocks)
        legacy = self.tasks.read_bytes()
        self.assertTrue(legacy.startswith(layout.PREFIX))
        self.publish()
        index = self.tasks.read_bytes()
        with patch("scripts.layout.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                layout.replace(self.tasks, self.raw, self.blocks)
        self.assertEqual(self.tasks.read_bytes(), index)
        self.assertEqual(layout.read(self.tasks), self.raw)
        layout.replace(self.tasks, self.raw, self.blocks)
        self.assertEqual(self.tasks.read_bytes(), legacy)
        self.assertEqual(layout.parts(self.tasks), self.blocks)

    def test_source_link_like_content_remains_literal(self):
        literal = layout.decorate(b"example", 2, True, True)
        self.tasks.write_bytes(literal + b"end")
        for edges in ((), (True,)):
            layout.replace(self.tasks, literal + b"end", [literal, b"end"], edges)
            self.assertEqual(layout.read(self.tasks), literal + b"end")
            self.invoke("--restore")

    def test_links_are_visible_before_an_unclosed_fence(self):
        from markdown_it import MarkdownIt
        block = layout.decorate(b"```python\nprint(True)", 2, True, True)
        html = MarkdownIt("commonmark").render(block.decode())
        self.assertIn('<a href="001.md">Prev</a>', html)
        self.assertIn('<a href="003.md">Next</a>', html)
        self.assertLess(html.index('003.md'), html.index('<pre>'))
