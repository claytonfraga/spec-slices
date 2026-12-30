"""The same byte-budget fixture drives the two feature readers."""

import json
from pathlib import Path
from unittest import TestCase

from scripts import slices

if __package__:
    from . import test_review
else:
    import test_review


class NativeTLC(TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        Path(".specify/spec-slices.json").write_text('{"limit":1200}')
        self.folder = Path(".specs/features/loans")
        self.folder.mkdir(parents=True)
        self.path = self.folder / "tasks.md"
        self.raw = (
            b"# Loans\r\n\r\n**Build**: `touch BAD`\r\n\r\n## Slices\r\n\r\n"
            b"- [x] **S1** List - BOOK-01\r\n"
            b"- [ ] **S2** Edit - BOOK-02..04\r\n  Where: loans.ts\r\n"
            b"- [ ] **S3** Close - BOOK-05\r\n\r\n"
            b"## Checks\r\n\r\n**C1** - Editing (BOOK-03)\r\nProof: run something\r\n"
        )
        self.path.write_bytes(self.raw)
        Path(".specs/STATE.md").write_text("# TLC decisions\n")

    def run_tlc(self, *args):
        return json.loads(self.invoke("--feature", "loans", *args))

    def test_collision_and_lookup(self):
        self.invoke("--review", "--force-slices", reject=True)
        other = Path("specs/loans")
        other.mkdir()
        (other / "tasks.md").write_text("- [ ] T001 Different\n")
        self.invoke("--task", "S2", "--feature", "loans", reject=True)
        native = json.loads(self.invoke("--feature", str(self.folder), "--review", "--force-slices"))
        self.assertTrue(
            json.loads(self.invoke("--map", "BOOK-03", "--review-id", native["review_id"]))["pages"]
        )
        self.assertEqual(
            json.loads(self.invoke("--feature", "specs/loans", "--task", "T001"))["task"], "T001"
        )
        self.assertNotIn(str(self.memory), native["files"])
        self.assertIn(".specs/STATE.md", native["files"])

    def test_native_packet(self):
        packet = self.run_tlc("--task", "S2")
        self.assertEqual(packet["task"], "S2")
        self.assertEqual(packet["tlc"]["requirements"], ["BOOK-02", "BOOK-03", "BOOK-04"])
        self.assertEqual(packet["tlc"]["checks"], [{"id": "C1", "line": 14, "proof_lines": [15]}])
        self.assertIn("Where:", packet["original"])
        self.assertNotIn("S3", packet["original"])
        self.assertEqual(self.run_tlc("--task", "S1")["status"], "x")
        self.assertFalse(Path("BAD").exists())

    def test_shared_budget_and_round_trip(self):
        Path(".specify/spec-slices.json").write_text('{"task_pages":true}')
        for limit in [185, 300]:
            review = self.run_tlc("--review", "--force-slices", "--limit", limit)
            rid = review["review_id"]
            first, last = review["files"][str(self.path)]
            self.assertGreater(last, first)
            pages = [self.invoke("--review-id", rid, "--page", i).encode() for i in range(first, last + 1)]
            self.assertTrue(all(len(p) <= limit for p in pages))
            self.assertEqual(b"".join(p.split(b"\n", 1)[1] for p in pages), self.raw)
            self.assertEqual(self.path.read_bytes(), self.raw)
            self.assertEqual(self.invoke("--restore").strip(), '{"restored": 0}')
        self.path.write_text("# New\n")
        self.invoke("--review-id", rid, "--status", reject=True)

    def test_heading_and_dependency(self):
        self.path.write_text("## Slices\n### S1: Update\n**Closes**: AB-01\n### S2: End\n")
        self.assertEqual(self.run_tlc("--task", "S1")["task"], "S1")
        self.path.write_text("### T1: Start\n**Depends on**: T2\n### T2: End\n")
        self.assertEqual(self.run_tlc("--task", "T1")["task"], "T1")
        self.assertEqual(self.run_tlc("--facts", "T1")["sources"], {str(self.path): {"requires": ["T2"]}})

    def test_unknown_duplicate_and_fence(self):
        for data in ["## Nothing\n", "- [ ] S1 A\n- [ ] S1 B\n", "~~~\n- [ ] S2 X\n~~~\n"]:
            self.path.write_text(data)
            self.invoke("--task", "S1", "--feature", "loans", reject=True)

    def test_native_policy_and_unit(self):
        policy = self.folder / "task-order.json"
        policy.write_text('{"version":1,"mode":"strict","requires":{"S2":["S3"]}}')
        self.assertEqual(self.run_tlc("--facts", "S2")["sources"], {str(policy): {"requires": ["S3"]}})
        self.assertEqual(self.run_tlc("--task", "S2")["task"], "S2")
        (self.folder / "task-units.json").write_text('{"S2":[["Edit","Check"]]}')
        self.assertEqual(self.run_tlc("--task", "S2.1")["unit"], "S2.1")

    def test_auto_discovery(self):
        self.tasks.unlink()
        self.tasks.parent.rmdir()
        self.assertEqual(json.loads(self.invoke("--task", "S2"))["task"], "S2")

    def test_equivalent_budget(self):
        sample = b"## Example\n\n" + b"- x\n" * 100
        self.tasks.with_name("spec.md").write_bytes(sample)
        (self.folder / "spec.md").write_bytes(sample)
        meta = slices.generate("fixture", 4096, len, ceiling=64)
        files = json.loads(Path(meta["manifest"]).read_bytes())["files"]
        self.assertEqual(files[str(self.folder / "spec.md")], files[str(self.tasks.with_name("spec.md"))])

    def test_examples_do_not_inject_edges_or_checks(self):
        self.path.write_bytes(self.raw + b"\n~~~\n**C9** - Example BOOK-03\nProof: ignored\n~~~\n")
        self.assertEqual(len(self.run_tlc("--task", "S2")["tlc"]["checks"]), 1)
        self.path.write_text("### T1: Start\n~~~\n**Depends on**: T9\n~~~\n")
        self.assertEqual(self.run_tlc("--facts", "T1")["sources"], {})

    def test_no_cross_profile_unit_approval(self):
        (self.folder / "unit-checks.json").write_text('{"S2":[{"id":"ok","argv":["true"]}]}')
        self.assertFalse(self.run_tlc("--check-plan")["approved"])
        self.invoke("--feature", "loans", "--verify-unit", "S2", reject=True)
        self.tasks.with_name("unit-checks.json").write_text('{"S2":[{"id":"ok","argv":["true"]}]}')
        self.invoke("--feature", "001-library", "--check-plan", reject=True)

    def test_review_before_planning_and_without_design(self):
        self.path.unlink()
        spec = self.folder / "spec.md"
        spec.write_text("# Requirements\n\nBOOK-01 Read.\n")
        review = self.run_tlc("--review", "--force-slices")
        self.assertEqual(set(review["files"]), {str(spec), ".specs/STATE.md"})
        with self.assertRaisesRegex(FileNotFoundError, "tasks.md"):
            self.run_tlc("--task", "S1")
