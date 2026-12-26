"""Check the public CLI against a byte-counting tokenizer and isolated state."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from scripts import slices
if __package__:
    from . import test_review
else:
    import test_review


class RuntimeCLI(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        env = patch.dict(os.environ, XDG_STATE_HOME=str(Path.cwd() / "state"))
        env.start()
        self.addCleanup(env.stop)
        self.tasks.with_name("task-units.json").write_text(
            '{"T010":[["Read","Confirm"],["Check","Record"]]}')
        Path("proof").write_text("confirmed")
        Path("code").write_text("first")

    def context(self):
        return json.loads(self.invoke("--context", "--limit", 5000))

    def test_progress_revalidation_and_parent(self):
        self.invoke("--review")
        self.assertEqual(self.context()["packet"]["unit"], "T010.1")
        self.invoke("--checkpoint", "active", "--expect", "T010.1", "--note", "review receipt")
        self.assertEqual(self.context()["checkpoint"]["note"], "review receipt")
        self.invoke("--checkpoint", "verified", "--expect", "T010.1", "--note", "checked",
                    "--evidence", "proof", "--source", "code")
        self.assertEqual(self.context()["packet"]["unit"], "T010.2")
        self.invoke("--checkpoint", "blocked", "--expect", "T010.1", "--note", "late", reject=True)
        self.invoke("--checkpoint", "verified", "--expect", "T010.2", "--note", "done",
                    "--evidence", "proof")
        self.assertTrue(self.context()["packet"]["review_parent"])
        Path("code").write_text("changed")
        view = self.context()
        self.assertFalse(view["checkpoint"]["valid"])
        self.assertEqual(view["packet"]["unit"], "T010.1")
        self.assertEqual(json.loads(self.invoke("--task", "resume"))["unit"], "T010.1")

    def test_offline_and_empty(self):
        self.tasks.write_text("- [ ] T010 first\n")
        self.tasks.with_name("task-units.json").unlink()
        with patch.object(slices, "endpoint", side_effect=AssertionError):
            self.invoke("--episode", "Check receipt", "--expect", "T010")
            self.assertTrue(json.loads(self.invoke("--history", "receipt")))
            self.invoke("--checkpoint", "verified", "--expect", "T010", "--note", "ok",
                        "--evidence", "proof")
        self.assertTrue(self.context()["packet"]["review_parent"])
        self.tasks.write_text("- [x] T010 first\n")
        self.assertEqual(self.context(), {"done": True})
        self.invoke("--episode", "late", "--expect", "T010", reject=True)
        self.tasks.write_text("No task list")
        self.invoke("--context", reject=True)

    def test_budget_and_arguments(self):
        self.invoke("--context", "--limit", 4, reject=True)
        self.invoke("--context", "--used", 8191, reject=True)
        self.invoke("--checkpoint", "active", "--note", "missing ID", reject=True)
        self.invoke("--context", "--note", "bad", reject=True)
        self.invoke("--episode", "bad", "--expect", "T010.1", "--evidence", "proof", reject=True)

    def test_exact_episode_scope(self):
        self.tasks.write_text("- [ ] T055-B Return a book.\n")
        self.invoke("--episode", "See T055-A", "--expect", "T055-B")
        self.tasks.write_text("- [ ] T055-A Return a book.\n")
        self.invoke("--episode", "Only A", "--expect", "T055-A")
        self.assertEqual([e["note"] for e in self.context()["episodes"]], ["Only A"])

    def test_revalidate_prefix_after_unit_commit(self):
        subprocess.run(["git", "init", "-q"], check=True)
        def commit():
            subprocess.run(["git", "-c", "user.email=user@example.org", "-c", "user.name=Test",
                            "commit", "--no-gpg-sign", "--allow-empty", "-qm", "fixture"], check=True)
        def confirm(unit, **kw):
            self.invoke("--checkpoint", "verified", "--expect", unit, "--note", "checked",
                        "--evidence", "proof", **kw)
        commit()
        confirm("T010.1")
        self.assertEqual(self.context()["packet"]["unit"], "T010.2")
        commit()
        confirm("T010.2", reject=True)
        self.assertFalse(self.context()["checkpoint"]["valid"])
        confirm("T010.1")
        confirm("T010.2")
        self.assertTrue(self.context()["packet"]["review_parent"])
