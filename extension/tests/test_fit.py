"""Exercise the public contract against disposable specifications and host measurements."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import slices, layout
if __package__:
    from . import test_review
else:
    import test_review


class ContextFit(unittest.TestCase):
    setUp = test_review.ReviewCLI.setUp
    invoke = test_review.ReviewCLI.invoke

    def result(self, *args):
        return json.loads(self.invoke(*args))

    def files(self):
        return {p: p.read_bytes() for p in Path(".").rglob("*") if p.is_file()}

    def test_fits_larger_than_one_page_unchanged(self):
        self.tasks.write_text("Requisito observável.\n\n" * 70)
        before = self.files()
        for command in ("--assess", "--review"):
            r = self.result(command, "--used", 900)
            self.assertEqual(r["status"], "fits")
            self.assertIn("desenvolver sem fatiar", r["message"])
            self.assertGreater(r["document_tokens"], r["slice_budget"])
            self.assertEqual(r["files"], 2)
            self.assertEqual(self.files(), before)
            self.assertFalse(Path(".specify/.spec-slices").exists())

    def test_unknown_usage_session_and_exhaustion_never_grant_fit(self):
        before = self.files()
        for command in ("--assess", "--review"):
            self.assertEqual(self.result(command)["status"], "unknown")
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(self.result(command)["status"], "unknown")
            result = self.result(command, "--used", 8192)
            self.assertEqual(result["status"], "slice")
            self.assertIsNone(result["slice_budget"])
            self.assertEqual(self.files(), before)

    def test_one_token_gap_and_minimum_page_are_separate(self):
        r = self.result("--assess", "--used", 0)
        boundary = self.window - r["reserve_budget"] - r["document_tokens"]
        self.assertLess(r["document_tokens"], r["slice_budget"])
        for offset, expected in ((-1, "fits"), (0, "slice"), (1, "slice")):
            self.assertEqual(self.result("--review", "--used", boundary+offset)["status"], expected)

    def test_context_combinations_and_runtime_reserve(self):
        self.tasks.write_text("abcde\n\n"*500)
        before = self.files()
        for window, used, output, expected in ((4096, 200, 700, "slice"),
                (32768, 150, 2048, "fits"), (131072, 127000, 5500, "slice"),
                (8192, 3550, 2048, "slice"), (8192, 250, 2048, "fits")):
            with patch.dict(os.environ, SPEC_SLICES_CONTEXT=json.dumps(dict(
                    model="portable", harness="test", window=window, used=used, output=output))):
                r = self.result("--assess")
                self.assertEqual(r["status"], expected)
                self.assertGreaterEqual(r["reserve_budget"], output + 2048)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.result("--assess","--used",250,"--window",4096)["status"],"slice")

    def test_slice_large_scope_and_remeasure_same_logical_bytes(self):
        self.tasks.write_bytes(b"One repeated paragraph.\r\n\r\n" * 350)
        before = self.files()
        r = self.result("--assess", "--used", 500)
        self.assertEqual(r["status"], "slice")
        self.assertEqual(self.files(), before)
        result = self.result("--review", "--used", 500)
        self.assertEqual(result["assessment"], r)
        self.assertGreater(result["pages"], 1)
        self.assertTrue(layout.parts(self.tasks))
        indexed = self.files()
        self.window = 65536
        larger = self.result("--review", "--used", 500)
        self.assertEqual(larger["document_tokens"], r["document_tokens"])
        self.assertEqual(larger["status"], "fits")
        self.assertEqual(self.files(), indexed)
        self.result("--restore")
        for path, data in before.items():
            self.assertEqual(path.read_bytes(), data)

    def test_no_active_text_and_isolation_of_features(self):
        self.tasks.write_text("  \n")
        self.assertEqual(self.result("--review", "--used", 100)["status"], "empty")
        other = Path("specs/002-other/spec.md")
        other.parent.mkdir()
        other.write_text("unrelated"*5000)
        self.tasks.write_text("one feature")
        self.invoke("--assess", "--used", 200, reject=True)
        self.assertEqual(self.result("--assess","--feature","001-library","--used",200)["status"], "fits")
        self.assertEqual(self.result("--assess","--feature","002-other","--used",200)["status"], "slice")
        self.invoke("--assess", "--force-slices", reject=True)

    def test_changed_inputs_must_not_pass(self):
        def counting(data):
            self.tasks.write_text("Changed during tokenization")
            return len(data)
        with patch.object(slices, "endpoint", return_value=("test", 9000, counting)):
            self.invoke("--assess","--used",200,reject=True)
        self.assertFalse(Path(".specify/.spec-slices").exists())

    def test_explicit_page_menu_for_small_spec(self):
        before = self.tasks.read_bytes()
        self.assertIn("review_id", self.result("--review","--force-slices","--keep-originals","--used",150))
        self.assertEqual(before,self.tasks.read_bytes())
