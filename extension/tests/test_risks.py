import json
import tempfile
import unittest
import os
from pathlib import Path
from unittest.mock import patch
from scripts.slices import generate, endpoint


class Server(unittest.TestCase):
    def fake(self, models, requested=None, window=2048, tokens=(1, 2, 3)):
        payloads = iter([{"data": [{"id": m} for m in models]},
                         {"default_generation_settings": {"n_ctx": window}},
                         {"tokens": tokens}])
        with patch("scripts.slices.build_opener") as builder:
            client = builder.return_value
            client.open.return_value.__enter__.return_value.read.side_effect = (
                json.dumps(p) for p in payloads)
            model, size, count = endpoint("http://127.0.0.1:8080", requested)
            self.assertEqual(count(b"test"), 3)
            self.assertEqual(json.loads(client.open.call_args.args[0].data)["add_special"], False)
            return model, size

    def test_invalid_tokens(self):
        for bad in ("abc", [], [True], [1, 2, -1], None):
            with self.subTest(tokens=bad), self.assertRaises(ValueError):
                self.fake(["a"], tokens=bad)

    def test_one(self):
        self.assertEqual(self.fake(["a"], "a"), ("a", 2048))

    def test_empty(self):
        with self.assertRaises(ValueError):
            self.fake([])

    def test_many(self):
        with self.assertRaises(ValueError):
            self.fake(["a", "b"])

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            self.fake(["a"], "b")

    def test_bad_window(self):
        with self.assertRaises(ValueError):
            self.fake(["a"], window="bad")

    def test_timeout(self):
        with patch("scripts.slices.build_opener") as builder:
            builder.return_value.open.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                endpoint("http://localhost:1")


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.root = Path(".specify/.spec-slices")
        self.pointer = self.root / "current"
        self.p = Path("specs/a/tasks.md")
        self.p.parent.mkdir(parents=True)
        self.p.write_text("# Test\n\n- [ ] Q1\n- [x] Q2\n")

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            generate("a", 0, len)

    def test_negative(self):
        with self.assertRaises(ValueError):
            generate("a", 1024, len, used=-1)

    def test_invalid_reserve(self):
        with self.assertRaises(ValueError):
            generate("a", 1024, len, reserve=1024)

    def test_exact_budget(self):
        self.assertEqual(generate("a", 512, len, 256, 256)["available"], 0)

    def test_unknown_is_not_zero(self):
        self.assertEqual(generate("a", 512, len, 0)["available"], 342)

    def test_find(self):
        a = generate("a", 512, len, query="Q1")
        self.assertEqual(a["matches"][0]["source"], str(self.p))

    def test_unknown_key(self):
        self.assertFalse(generate("a", 512, len, query="X")["matches"])

    def test_same_file_names(self):
        Path("specs/b").mkdir()
        Path("specs/b/tasks.md").write_bytes(self.p.read_bytes())
        self.assertEqual(generate("a", 512, len)["files"], 2)

    def test_rules(self):
        Path(".specify/memory").mkdir(parents=True)
        Path(".specify/memory/rules.md").write_text("rules")
        Path("specs/example.pdf").write_bytes(b"x")
        Path("secrets.md").write_text("outside")
        self.assertEqual(generate("a", 512, len)["files"], 2)

    def test_change_during_read(self):
        generate("a", 512, len)
        before = self.pointer.read_bytes()
        def change(b):
            self.p.write_text("updated")
            return len(b)
        with self.assertRaises(ValueError):
            generate("a", 512, change)
        self.assertEqual(before, self.pointer.read_bytes())

    def test_unknown_encoding(self):
        self.p.write_bytes(b"\xff")
        with self.assertRaises(UnicodeDecodeError):
            generate("a", 512, len)
        self.assertFalse(self.pointer.exists())

    def test_repair(self):
        r = generate("a", 512, len, query="Q1")
        obj = Path(r["matches"][0]["path"])
        before = obj.read_bytes()
        obj.write_text("broken")
        generate("a", 512, len)
        self.assertEqual(obj.read_bytes(), before)

    def test_output_link(self):
        self.root.parent.mkdir()
        self.root.symlink_to(Path.cwd())
        with self.assertRaises(ValueError):
            generate("a", 512, len)

    def test_object_link(self):
        self.root.mkdir(parents=True)
        (self.root / "objects").symlink_to(Path.cwd())
        with self.assertRaises(ValueError):
            generate("a", 512, len)

    def test_tokenizer_failure(self):
        def broken(b):
            raise TimeoutError
        with self.assertRaises(TimeoutError):
            generate("a", 512, broken)
        self.assertFalse(self.pointer.exists())

    def test_removed(self):
        generate("a", 512, len)
        self.p.unlink()
        self.assertEqual(generate("a", 512, len)["files"], 0)

    def test_late_edit(self):
        with self.assertRaises(ValueError):
            generate("a", 512, len, validate=lambda: self.p.write_text("edited"))
        self.assertFalse(self.pointer.exists())

    def test_probe_volume(self):
        from scripts.slices import split
        data = b"".join(f"- {i:04} {'x' * 24}\n".encode() for i in range(800))
        probes = []
        def count(raw):
            probes.append(len(raw))
            return len(raw)
        self.assertEqual(len(list(split(data, 40, count))), 800)
        self.assertLessEqual(sum(probes), 10 * len(data))


class Discovery(unittest.TestCase):
    def test_fallback_only_on_refusal(self):
        from urllib.error import URLError
        from scripts.slices import discover
        with patch("scripts.slices.endpoint", side_effect=[
                URLError(ConnectionRefusedError()), ("fixture", 2048, len)]) as probe:
            self.assertEqual(discover(None, None)[0], "http://127.0.0.1:18080")
            self.assertEqual(probe.call_count, 2)

    def test_ambiguous_server_stops_discovery(self):
        from scripts.slices import discover
        with patch("scripts.slices.endpoint", side_effect=ValueError("Ambiguous")) as probe:
            with self.assertRaises(ValueError):
                discover(None, None)
            probe.assert_called_once()

    def test_explicit_url_disables_fallback(self):
        from urllib.error import URLError
        from scripts.slices import discover
        with patch("scripts.slices.endpoint", side_effect=URLError(ConnectionRefusedError())) as probe:
            with self.assertRaises(URLError):
                discover("http://localhost:9000", None)
            probe.assert_called_once()
