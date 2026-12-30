"""The existing session can pick one task without advertising extra workers."""
import json
import os
from pathlib import Path
import unittest
if __package__:
    from . import test_review
else:
    import test_review


@unittest.skipUnless(os.name == "posix", "Reservations require a workspace lock")
class CurrentSession(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / ".private")
        self.tasks.write_text("- [ ] T001 [US1] src/a.py\n- [ ] T002 [US1] src/b.py\n")
        self.policy = self.tasks.with_name("task-order.json")
        self.policy.write_text(json.dumps(dict(version=1, mode="pull", selection="assisted",
                                              requires=dict(T001=[], T002=[]))))
        self.profile()

    def profile(self, **fields):
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(dict(model="fixture", window=32768, used=10) | fields)

    def read(self, *argv):
        return json.loads(self.invoke(*argv))

    def query(self):
        return self.read("--candidates", "--current-session")

    def claim(self, snapshot, worker="self", task="T002"):
        return ["--pull", "--current-session", "--worker-id", worker, "--choose", task,
                "--reason", "Continue open work", "--queue-version", snapshot["queue_version"]]

    def test_one_session_can_choose_without_dispatch(self):
        ordinary = self.read("--candidates")
        self.assertEqual(ordinary["available"], 0)
        data = self.query()
        self.assertEqual(data["execution"], "current-session")
        self.assertEqual(data["available"], 1)
        self.assertEqual(data["selected"], ["T001"])
        self.assertEqual(data["eligible"], ["T001", "T002"])
        self.invoke(*self.claim(ordinary), reject=True)
        self.assertEqual(self.read(*self.claim(data))["selected"], ["T002"])
        again = self.query()
        self.assertEqual(again["available"], 0)
        self.invoke(*self.claim(again, "other", "T001"), reject=True)
        self.assertEqual(self.read("--task","resume","--worker-id","self")["task"], "T002")
        self.invoke("--release-worker", "self")
        self.assertEqual(self.query()["available"], 1)

    def test_unknown_measurement_explicit_limits_and_exhaustion(self):
        good = self.query()
        for override in [dict(used=None), dict(used=32767), dict(isolated_workers=0),
                         dict(available_workers=0), dict(infrastructure_workers=0)]:
            self.profile(**override)
            self.assertEqual(self.query()["selected"], [])
            self.invoke(*self.claim(good), reject=True)
        self.profile(isolated_workers=4, available_workers=3)
        self.assertEqual(self.query()["available"], 1)

    def test_reject_incompatible_calls_and_unmeasured_context(self):
        for flags in [["--schedule"], ["--pull"], ["--candidates","--isolated-runtime"],
                      ["--candidates","--used","0"], ["--candidates","--reserve","10"]]:
            self.invoke("--current-session", *flags, reject=True)
        del os.environ["SPEC_SLICES_CONTEXT"]
        self.invoke("--candidates", "--current-session", reject=True)
        self.profile()
        self.policy.write_text('{"version":1,"mode":"strict"}')
        self.invoke("--candidates", "--current-session", reject=True)

    def test_renew_requires_same_mode_and_valid_capacity_not_an_extra_slot(self):
        self.read(*self.claim(self.query()))
        renew = ["--pull", "--worker-id", "self"]
        self.invoke(*renew, reject=True)
        self.profile(isolated_workers=2)
        self.invoke(*renew, reject=True)
        self.profile(used=None)
        self.invoke(*renew, "--current-session", reject=True)
        self.profile(used=100, isolated_workers=1, available_workers=0)
        data = self.read(*renew, "--current-session")
        self.assertEqual(data["selected"], ["T002"])
        self.assertEqual(data["available"], 0)
        self.invoke("--release-worker", "self")
        self.profile(isolated_workers=1)
        self.read(*renew)
        self.invoke(*renew, "--current-session", reject=True)
