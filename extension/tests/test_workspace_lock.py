"""Concurrent read-only queries share a lock. Changes stay exclusive."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
if __package__:
    from . import test_review
else:
    import test_review


@unittest.skipUnless(os.name == 'posix', 'Advisory POSIX workspace lock')
class WorkspaceLock(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        import fcntl
        test_review.ReviewCLI.setUp(self)
        self.fd = os.open(".", os.O_RDONLY)
        self.addCleanup(os.close, self.fd)
        self.fcntl = fcntl
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / ".private")
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(dict(model="fixture", window=32768, used=20))
        self.tasks.write_text("- [ ] T001 [US1] src/a.ts\n")

    def test_shared_readers_never_authorize_a_write(self):
        self.fcntl.flock(self.fd, self.fcntl.LOCK_SH)
        for action in (["--task", "T001"], ["--facts", "T001"], ["--budget"]):
            self.assertTrue(json.loads(self.invoke(*action)))
        before = self.tasks.read_bytes()
        with patch("time.sleep"):
            for action in (["--review", "--force-slices"], ["--restore"], ["--approve-checks", "a"*64]):
                with self.assertRaisesRegex(ValueError, "Another Spec Slices operation"):
                    self.invoke(*action)
        self.assertEqual(before, self.tasks.read_bytes())
        self.assertFalse(Path(".private").exists())

    def test_writer_blocks_read_and_retry_is_bounded(self):
        self.fcntl.flock(self.fd, self.fcntl.LOCK_EX)
        with patch("time.sleep") as sleep:
            with self.assertRaisesRegex(ValueError, "Another Spec Slices operation"):
                self.invoke("--task", "T001")
        self.assertTrue(0 < sleep.call_count < 12)

    def test_read_after_short_write_rechecks_snapshot(self):
        self.fcntl.flock(self.fd, self.fcntl.LOCK_EX)
        def finish(_delay):
            self.tasks.write_text("- [ ] T001 [US1] src/changed.ts\n")
            self.fcntl.flock(self.fd, self.fcntl.LOCK_UN)
        with patch("time.sleep", side_effect=finish):
            result = json.loads(self.invoke("--task", "T001"))
        self.assertIn("changed.ts", result["original"])
