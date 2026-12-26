import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from scripts import resources


class Resources(unittest.TestCase):
    def test_read_only_and_redacted(self):
        slots = json.dumps([dict(n_ctx=8192, is_processing=True, prompt="private")])
        metrics = ("# HELP note\nllamacpp:requests_processing 1.0\n"
                   "llamacpp:requests_deferred 2\nllamacpp:unrelated 99\n")
        with patch.object(resources, "HTTPConnection") as connection, \
                patch.object(resources, "_capacity", return_value=(8, 4000)), \
                patch.object(resources, "_gpu_free_mib", return_value=512):
            client = connection.return_value
            response = client.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.side_effect = [slots.encode(), metrics.encode()]
            result = resources.collect("http://127.0.0.1:8080/v1")
            self.assertEqual(result, ([dict(n_ctx=8192, is_processing=True)],
                                      dict(processing=1, deferred=2),
                                      dict(cpu=8, available_mib=4000, gpu_free_mib=512)))
            self.assertEqual([call.args for call in client.request.call_args_list],
                             [("GET", "/slots"), ("GET", "/metrics")])
            connection.assert_called_with("127.0.0.1", 8080, timeout=2)

    def test_invalid_server_or_redirect(self):
        with patch.object(resources, "HTTPConnection") as connection, \
                patch.object(resources, "_gpu_free_mib", return_value=None):
            self.assertEqual(resources.collect("http://8.8.8.8:80")[:2], ([], {}))
            connection.assert_not_called()
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.status = 302
            self.assertEqual(resources.collect("http://localhost:8080")[:2], ([], {}))
            connection.assert_called_once()

    def test_missing_or_malformed_signals(self):
        for slots in ("{}", "[{}]", '[{"n_ctx": 1, "is_processing": 0}]',
                      '[{"n_ctx": -1, "is_processing": true}]'):
            with self.assertRaises(ValueError):
                resources._slots(slots)
        for count in ("", "NaN", "-1", "0.5", "1\nllamacpp:requests_deferred 0"):
            with self.assertRaises(ValueError):
                resources._metrics("llamacpp:requests_processing 1\nllamacpp:requests_deferred " + count)
        with self.assertRaises(ValueError):
            resources._metrics("llamacpp:requests_processing 0")

    def test_gpu_headroom(self):
        with patch.object(subprocess, "check_output", side_effect=[
                "8000\n1600\n", "N/A\n", FileNotFoundError(), subprocess.TimeoutExpired("gpu", 2)]):
            self.assertEqual(resources._gpu_free_mib(), 1600)
            for _ in range(3):
                self.assertIsNone(resources._gpu_free_mib())

    def test_parent_cgroup_and_affinity(self):
        files = {
            "/proc/meminfo": "MemAvailable: 8192000 kB",
            "/proc/self/cgroup": "0::/parent/child",
            "/sys/fs/cgroup/cgroup.controllers": "cpu memory",
            "/sys/fs/cgroup/parent/cpu.max": "250000 100000",
            "/sys/fs/cgroup/parent/child/cpu.max": "max 100000",
            "/sys/fs/cgroup/parent/memory.max": str(4096 * 1024 ** 2),
            "/sys/fs/cgroup/parent/memory.current": str(1024 * 1024 ** 2),
        }
        with patch.object(Path, "read_text", lambda p: files[p.as_posix()]), \
                patch.object(Path, "exists", lambda p: p.as_posix() in files), \
                patch.object(resources.os, "cpu_count", return_value=16), \
                patch.object(resources.os, "sched_getaffinity", return_value={0, 1, 2}, create=True):
            self.assertEqual(resources._capacity(), (2, 3072))
            files["/sys/fs/cgroup/parent/cpu.max"] = "max 100000"
            self.assertEqual(resources._capacity(), (3, 3072))
