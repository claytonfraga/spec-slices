import json
import os
from pathlib import Path
import tempfile
import unittest

from scripts import layout, retrieval


class Retrieval(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(home.name)
        self.folder = Path("specs/001-library")
        self.folder.mkdir(parents=True)
        self.task = "- [ ] T010 Read FR-01 and [terms](contracts/api.md#terms).\n"
        self.packet = {"task": "T010", "original": self.task, "check": "Verify renewal"}
        (self.folder / "tasks.md").write_text(self.task + "- [ ] T011 renewal\n")
        self.spec = self.folder / "spec.md"
        self.spec.write_bytes("# Regras de empréstimo\r\n\r\nFR-01 depends on RN-02.\r\n\r\n"
                              "FR-010 is different.\r\n".encode())
        (self.folder / "plan.md").write_text("Renewal workflow.\n\nRN-02: Return books.\n")
        (self.folder / "contracts").mkdir()
        (self.folder / "contracts/api.md").write_text("# Terms\n\nKeep deposits.\n\n# Other\n\nHidden.\n")

    def build(self, **kwargs):
        return retrieval.build(str(self.folder), self.packet, len, 8000, **kwargs)

    def test_ranking_exact_refs_one_hop_links_terms_and_byte_ranges(self):
        snippets = self.build()["excerpts"]
        self.assertEqual([x["match"] for x in snippets],
                         ["identifier", "link", "link", "dependency", "bm25"])
        self.assertIn("FR-01 depends", snippets[0]["text"])
        self.assertIn("Keep deposits", snippets[2]["text"])
        self.assertIn("RN-02", snippets[3]["text"])
        self.assertIn("Renewal", snippets[4]["text"])
        for part in snippets:
            raw = Path(part["source"]).read_bytes()
            self.assertEqual(part["text"].encode(), raw[part["start"]:part["end"]])

    def test_indexed_source_is_authoritative(self):
        raw = self.spec.read_bytes()
        layout.replace(self.spec, raw, [raw[:21], raw[21:]])
        source = layout.directory(self.spec) / "002.md"
        source.write_bytes(source.read_bytes().replace(b"depends", b"relies"))
        snippet = self.build()["excerpts"][0]
        self.assertIn("relies", snippet["text"])
        self.assertEqual(snippet["source"], str(self.spec))

    def test_budget_includes_checkpoint_and_all_json_labels(self):
        state = {"valid": False, "note": "revisit" * 50}
        result = retrieval.build(self.folder, self.packet, len, 900, state, [{"note": "X" * 900}])
        self.assertLessEqual(len((json.dumps(result, ensure_ascii=False) + "\n").encode()), 900)
        self.assertEqual(result["packet"], self.packet)
        self.assertEqual(result["checkpoint"], state)
        self.assertGreater(result["omitted"], 0)
        self.assertFalse(result["episodes"])
        with self.assertRaisesRegex(ValueError, "budget"):
            retrieval.build(self.folder, self.packet, len, 300, state)

    def test_direct_reference_precedes_large_history_and_blocks_stay_whole(self):
        self.spec.write_text("FR-01 Borrow books.\n\n```\nFR-01\n" + "X" * 2048 + "\n```\n")
        result = retrieval.build(self.folder, self.packet, len, 650, episodes=[{"note": "X" * 240}])
        self.assertIn("FR-01 Borrow", result["excerpts"][0]["text"])
        self.assertFalse(result["episodes"])
        self.assertGreater(result["omitted"], 0)
        self.assertNotIn("```", json.dumps(result))

    def test_link_is_not_permission_to_read_private_paths(self):
        for file in ("specs/other/spec.md", "second-brain/notes.md", ".specify/memory/private.md",
                     "specs/001-library/private.md", "specs/001-library/contracts/.private/a.md"):
            p = Path(file)
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text("FR-01 hidden content")
            self.packet["original"] += f" [notes]({file})"
        self.assertNotIn("hidden content", json.dumps(self.build()))
        (self.folder / "contracts/unsafe.md").symlink_to(Path("second-brain/notes.md").resolve())
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            self.build()

    def test_boundary_and_stale_sources(self):
        for path in ("specs", "specs/..", "specs/.private", self.folder.resolve(), "other/001-library"):
            with self.assertRaises(ValueError):
                retrieval.build(path, self.packet, len, 5000)

        def count(data):
            self.spec.write_text("replacement")
            return len(data)

        with self.assertRaisesRegex(ValueError, "changed"):
            retrieval.build(self.folder, self.packet, count, 5000)
