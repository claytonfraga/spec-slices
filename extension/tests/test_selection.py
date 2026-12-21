import os
from pathlib import Path
import tempfile
import unittest

from scripts.slices import generate, select


class Selection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.file = Path("specs/readme.md")
        self.file.parent.mkdir()
        self.file.write_text("# Test\n\n" + "".join(
            f"- RULE-{i:03} Keep a record of each update.\n" for i in range(40)))
        self.result = generate("local", 2048, len, query="RULE-010")

    def test_reduces_fixture_and_retains_rule(self):
        text = select(self.result, len, 512)
        self.assertIn("RULE-010", text)
        self.assertIn("specs/readme.md", text)
        self.assertLess(len(text), len(self.file.read_text()))

    def test_explicit_limit_includes_labels(self):
        limit = self.result["matches"][0]["tokens"]
        with self.assertRaises(ValueError):
            select(self.result, len, limit)

    def test_available_limits_request(self):
        self.result["available"] = 0
        with self.assertRaises(ValueError):
            select(self.result, len, 4096)

    def test_no_partial_result(self):
        many = generate("local", 2048, len, query="RULE-")
        with self.assertRaises(ValueError):
            select(many, len, 512)

    def test_missing(self):
        self.result["matches"] = []
        with self.assertRaises(ValueError):
            select(self.result, len, 512)

    def test_stale_source(self):
        self.file.write_text("edited")
        with self.assertRaises(ValueError):
            select(self.result, len, 512)

    def test_damaged_object(self):
        Path(self.result["matches"][0]["path"]).write_text("damaged")
        with self.assertRaises(ValueError):
            select(self.result, len, 512)
