"""Verify redirected CLI output with a local HTTP fixture and real subprocesses."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest


CLI = Path(__file__).resolve().parents[1] / "scripts" / "slices.py"


class LocalModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, payload):
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/v1/models":
            self.reply({"data": [{"id": "fixture"}]})
        elif self.path == "/props":
            self.reply({"default_generation_settings": {"n_ctx": 8192}})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/tokenize":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.server.fail_tokenization:
            self.send_error(503, "Tokenizer unavailable")
            return
        self.reply({"tokens": list(body["content"].encode())})


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), LocalModel)
        cls.addClassCleanup(cls.server.server_close)
        worker = Thread(target=cls.server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.server.fail_tokenization = False
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.path = "specs/001-library/tasks.md"
        source = self.root / self.path
        source.parent.mkdir(parents=True)
        original = b"# Tasks\r\n\r\n- [ ] T010 Return a book.\r\n"
        source.write_bytes(original)
        self.expected = f"--- {self.path} [0:{len(original)}] ---\n".encode() + original
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("SPEC_SLICES_", "CODEX_")) and k != "SPECIFY_FEATURE"}
        self.env["SPEC_SLICES_URL"] = f"http://127.0.0.1:{self.server.server_port}"
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"

    def invoke(self, *args, quiet=False, fail=False):
        command = [sys.executable, str(CLI), *args]
        if quiet:
            command.append("--quiet")
        result = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True,
                                timeout=15, check=False)
        self.assertNotIn(b"Traceback", result.stderr)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
            self.assertTrue(result.stderr.strip())
            self.assertNotIn(b"Done", result.stderr)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        if quiet:
            self.assertEqual(result.stderr, b"")
        else:
            self.assertIn(b"Spec Slices", result.stderr)
            self.assertIn(b"Done", result.stderr)
        return result.stdout

    def check_workflow(self, quiet):
        def run(*args):
            return self.invoke(*args, "--used", "100", quiet=quiet)

        self.assertEqual(json.loads(run())["files"], 1)
        found = json.loads(run("--find", "T010"))
        self.assertEqual(found["matches"][0]["source"], self.path)
        self.assertEqual(run("--find", "T010", "--read", "512"), self.expected)
        review = json.loads(run("--review", "--force-slices"))
        ref = ("--review-id", review["review_id"])
        self.assertEqual(json.loads(run("--map", "T010", *ref))["pages"], [1])
        self.assertEqual(run("--page", "1", *ref), self.expected)
        self.assertEqual(json.loads(run("--status", *ref))["emitted"], [1])

    def test_redirected_progress_preserves_machine_output(self):
        self.check_workflow(False)

    def test_quiet_preserves_machine_output(self):
        self.check_workflow(True)

    def test_progress_is_available_before_completion(self):
        with subprocess.Popen([sys.executable, str(CLI), "--review", "--force-slices"], cwd=self.root,
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            first = proc.stderr.readline()
            data, log = proc.communicate(timeout=15)
        self.assertIn(b"Connecting", first)
        self.assertEqual(proc.returncode, 0)
        self.assertIn(b"Available unknown", log)
        self.assertIn(b"Indexing 1/1", log)
        self.assertIn(b"Done", log)
        self.assertIn(json.loads(data)["review_id"].encode(), log)
        self.assertNotIn(b"Return a book", log)

    def test_no_results_offer_an_alternative(self):
        menu = json.loads(self.invoke("--review", "--force-slices"))
        run = subprocess.run([sys.executable, str(CLI), "--map", "unlisted",
                              "--review-id", menu["review_id"]], cwd=self.root,
                             env=self.env, capture_output=True, timeout=15, check=True)
        self.assertEqual(json.loads(run.stdout)["pages"], [])
        self.assertIn(b"Try another literal", run.stderr)

    def test_invalid_options(self):
        for quiet in (False, True):
            with self.subTest(quiet=quiet):
                error = self.invoke("--read", "512", quiet=quiet, fail=True)
                self.assertIn(b"--find", error)

    def test_tokenizer_failure(self):
        self.server.fail_tokenization = True
        for quiet in (False, True):
            with self.subTest(quiet=quiet):
                error = self.invoke("--review", "--force-slices", quiet=quiet, fail=True)
                self.assertIn(b"503", error)


if __name__ == "__main__":
    unittest.main()
