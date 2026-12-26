import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import memory


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        env = patch.dict(os.environ, XDG_STATE_HOME=str(Path.cwd() / "private"))
        env.start()
        self.addCleanup(env.stop)
        Path("input").write_text("requirement")
        Path("code").write_text("code")
        Path("proof").write_text("test output")
        self.packet = dict(task="T101", unit="T101.1", original="Borrow", sources=["input"], check="test")
        self.store = self.open_store()

    def open_store(self, feature="library"):
        db = memory.Store(feature)
        self.addCleanup(db.close)
        return db

    def test_persistence_scope_and_invalidation(self):
        db = self.store
        db.record(self.packet, "verified", "Receipt checked", "proof", ["code"])
        self.assertTrue(self.open_store().latest(self.packet)["valid"])
        self.assertIsNone(self.open_store("other").latest(self.packet))
        self.assertIsNone(db.latest(dict(self.packet, unit="T101.2")))
        self.assertFalse(db.latest(dict(self.packet, check="new"))["valid"])
        for filename in ("input", "code", "proof"):
            file = Path(filename)
            old = file.read_bytes()
            file.write_text("modified")
            self.assertFalse(db.latest(self.packet)["valid"])
            file.unlink()
            self.assertFalse(db.latest(self.packet)["valid"])
            file.write_bytes(old)
        self.assertTrue(db.latest(self.packet)["valid"])
        Path("elsewhere").mkdir()
        os.chdir("elsewhere")
        self.assertIsNone(self.open_store().latest(self.packet))

    def test_verification_requires_safe_evidence(self):
        Path("empty").touch()
        Path("link").symlink_to("proof")
        for name in (None, "", "empty", "link", "missing", str(Path("proof").absolute()), ".", "../input"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.store.record(self.packet, "verified", "note", name)
        self.assertIsNone(self.store.latest(self.packet))

    def test_history_not_a_checkpoint(self):
        self.store.record(self.packet, "active", "first")
        self.store.record(self.packet, "blocked", "retry")
        self.store.record(self.packet, "active", "receipt", kind="episode")
        self.assertEqual(self.store.latest(self.packet)["note"], "retry")
        for fts in (self.store.fts, False):
            self.store.fts = fts
            self.assertEqual(self.store.search('receipt "*(;')[0]["kind"], "episode")
            self.assertEqual(len(self.store.search("T101", 2)), 2)
            self.assertEqual(self.store.search("nonexistent"), [])

    @unittest.skipUnless(shutil.which("git"), "git unavailable")
    def test_revision_change(self):
        subprocess.run(["git", "init", "-q"], check=True)
        def commit():
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                            "commit", "--no-gpg-sign", "--allow-empty", "-qm", "test"], check=True)
        commit()
        self.store.record(self.packet, "verified", "ok", "proof")
        self.assertTrue(self.store.latest(self.packet)["valid"])
        commit()
        self.assertFalse(self.store.latest(self.packet)["valid"])

    def test_feature_path_and_retrieval_by_id(self):
        db = self.open_store("specs/001-library")
        packet = dict(task="T003", original="Checkout")
        item = db.record(packet, "active", "Started")
        db.record(packet, "blocked", "Collect result", kind="episode")
        self.assertEqual(db.latest(packet)["id"], item["id"])
        self.assertEqual({e["kind"] for e in db.search("T003")}, {"episode", "checkpoint"})
        self.assertIsNone(self.store.latest(packet))
        if os.name == "posix":
            file = next(Path("private/spec-slices").glob("*.sqlite"))
            self.assertEqual(file.stat().st_mode & 0o077, 0)

    def test_source_text_never_persisted(self):
        never_store = "private log output"
        Path("proof").write_text(never_store)
        self.store.record(self.packet, "verified", "Test passed", "proof")
        self.assertFalse(any(never_store.encode() in file.read_bytes()
                             for file in Path("private/spec-slices").glob("*")))
        self.assertEqual(self.store.search("private"), [])

    def test_compact(self):
        raw = "secret" * 500 + "\nTests run: 153, Failures: 0, Errors: 0, Skipped: 0\nBUILD SUCCESS"
        summary = memory.compact(raw, 256)
        self.assertEqual(summary, memory.compact(raw, 256))
        self.assertIn(hashlib.sha256(raw.encode()).hexdigest(), summary)
        self.assertNotIn("secret", summary)
        self.assertIn("Tests run: 153", summary)
        self.assertLessEqual(len(summary), 256)
