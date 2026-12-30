"""Exercise admission through the public CLI without a project schedule."""
import json
import unittest
from unittest.mock import patch

if __package__:
    from . import test_review
else:
    import test_review


class SchedulingCLI(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        self.tasks.write_text("- [ ] T001 [US1] Update src/a.py\n- [ ] T002 [US2] Update src/b.py\n")
        self.args = ("--schedule", "--used", 0, "--reserve", 2048)
        self.data = ([dict(is_processing=False, n_ctx=8192)] * 2,
                     dict(processing=0, deferred=0),
                     dict(cpu=8, available_mib=16384, gpu_free_mib=2048))

    def test_auto_without_policy_and_caller_cap(self):
        original = self.tasks.read_bytes()
        with patch("scripts.resources.collect", return_value=self.data):
            self.assertEqual(json.loads(self.invoke(*self.args))["workers"], 0)
            self.assertEqual(json.loads(self.invoke(*self.args, "--isolated-runtime"))["workers"], 2)
            result = json.loads(self.invoke(*self.args, "--agent-workers", 2))
            self.assertEqual(result["integration_order"], ["US1", "US2"])
            self.assertEqual(result["mode"], "parallel")
            self.data[0].pop()
            self.assertEqual(json.loads(self.invoke(*self.args, "--agent-workers", 2))["mode"], "serial")
        self.assertEqual(self.tasks.read_bytes(), original)

    def test_unavailable_and_invalid_options(self):
        with patch("scripts.resources.collect", side_effect=OSError()):
            self.assertEqual(json.loads(self.invoke(*self.args, "--agent-workers", 2))["workers"], 0)
        self.invoke("--schedule", "--agent-workers", -1, reject=True)
        self.invoke("--budget", "--isolated-runtime", reject=True)
        self.invoke("--queue-state", "--exclude-task", "T001", reject=True)
        self.invoke("--task", "next", "--agent-workers", 2, reject=True)
