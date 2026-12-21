import os
import tempfile
import unittest
from pathlib import Path
import json
from scripts.slices import generate, endpoint


class Slices(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.p = Path("specs/other/topic.md")
        self.p.parent.mkdir(parents=True)
        self.raw = ("# Sugar\r\n\r\n" + "paragraph\r\n\r\n" * 40 +
                    "~~~\n## false\n" + "x" * 200 + "\n~~~\n\n| a | b |\n|---|---|\n|1|2|\n").encode()
        self.p.write_bytes(self.raw)

    def run_case(self, size=1024, used=None):
        result = generate("fake", size, len, used, 128)
        data = json.loads(Path(result["manifest"]).read_text())
        parts = data["files"][str(self.p)]["parts"]
        chunks = [Path(p["path"]).read_bytes() for p in parts]
        self.assertEqual(b"".join(chunks), self.p.read_bytes())
        return result, parts, chunks

    def test_boundaries(self):
        r, parts, chunks = self.run_case()
        self.assertTrue(any(p["oversized"] for p in parts))
        self.assertTrue(any(b"## false" in b and b.count(b"~~~") == 2 for b in chunks))
        self.assertTrue(any(b"| a |" in b and b"|1|2|" in b for b in chunks))
        self.assertIsNone(r["available"])

    def test_capacity(self):
        self.assertLess(len(self.run_case(8192)[1]), len(self.run_case()[1]))
        self.assertEqual(self.run_case(1024, 890)[0]["available"], 6)
        self.assertEqual(self.run_case(1024, 901)[0]["available"], 0)

    def test_edit_empty_and_link(self):
        Path("specs/out.md").symlink_to(self.p.absolute())
        self.assertEqual(self.run_case()[0]["files"], 1)
        self.p.write_bytes(b"")
        self.assertEqual(self.run_case()[2], [])

    def test_items_and_reuse(self):
        self.p.write_text("- T100 abc\n- T200 def\n" * 10)
        r, parts, chunks = self.run_case()
        self.assertTrue(all(chunk.startswith(b"- T") for chunk in chunks))
        self.assertGreater(len(parts), 1)
        self.assertEqual(r["manifest"], self.run_case()[0]["manifest"])

    def test_switch(self):
        self.run_case()
        current = Path(".specify/.spec-slices/current")
        before = current.read_bytes()
        def change():
            raise ValueError("model changed")
        with self.assertRaises(ValueError):
            generate("other", 2048, len, validate=change)
        self.assertEqual(current.read_bytes(), before)

    def test_remote(self):
        with self.assertRaises(ValueError):
            endpoint("https://example.org")


if __name__ == "__main__":
    unittest.main()
