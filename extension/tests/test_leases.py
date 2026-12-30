"""Real CLI contention with synthetic host telemetry and isolated project state."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Barrier
import time
import unittest
from unittest.mock import patch

from scripts import slices, verification
if __package__:
    from . import test_review
else:
    import test_review


@unittest.skipUnless(os.name == "posix", "Local reservations require the POSIX workspace lock")
class Reservations(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / "state")
        self.state = verification.state_directory(self.tasks.parent, create=False) / "workers.json"
        self.tasks.write_text("- [ ] T132 [US34] src/a.py\n- [ ] T068 [US34] src/b.py\n"
                              "- [ ] T075 [US23] src/c.py\n- [ ] T076 [US23] src/d.py\n")
        self.tasks.with_name("task-order.json").write_text('{"version":1,"mode":"pull"}')
        self.capacity(2)

    def capacity(self, total, **extra):
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(
            dict(model="fixture", window=32768, used=100, isolated_workers=total, **extra))

    def read(self, *args):
        return json.loads(self.invoke(*args))

    def pull(self, worker):
        return self.read("--pull", "--worker-id", worker)

    def race(self, *workers):
        start = Barrier(len(workers))

        def claim(worker):
            start.wait(timeout=15)
            for attempt in range(8):
                process = subprocess.run([sys.executable, "-B", slices.__file__, "--pull", "--worker-id", worker],
                                         text=True, capture_output=True, timeout=20)
                if not process.returncode:
                    return json.loads(process.stdout)["next"]
                self.assertIn("Another Spec Slices operation", process.stderr)
                time.sleep(0.01 * (attempt + 1))
            self.fail("Workspace lock remained busy")

        with ThreadPoolExecutor(max_workers=len(workers)) as pool:
            return list(pool.map(claim, workers))

    def test_concurrent_same_story_and_idempotent_retries(self):
        result = self.race("a", "b", "c", "d")
        self.assertCountEqual(result, ["T132", "T068", None, None])
        owners = {worker: task for worker, task in zip("abcd", result) if task}
        self.assertEqual({w: r["task"] for w, r in json.loads(self.state.read_text()).items()}, owners)
        owner = next(iter(owners))
        self.assertEqual(self.race(owner, owner), [owners[owner]] * 2)
        self.assertEqual(self.read("--task", "resume", "--worker-id", owner)["task"], owners[owner])
        self.assertEqual(len(json.loads(self.state.read_text())), 2)

    def test_concurrent_claims_cannot_reuse_a_single_observed_free_slot(self):
        workers = ["a", "b", "c"]
        for total, extra in ((None, {}), (4, {"occupied_workers": 3})):
            with self.subTest(total=total):
                self.capacity(total, available_workers=1, **extra)
                result = self.race(*workers)
                self.assertCountEqual(result, ["T132", None, None])
                owner = workers[result.index("T132")]
                self.assertEqual(self.pull(owner)["next"], "T132")
                self.assertIsNone(self.pull("extra")["next"])
                self.read("--release-worker", owner)
                self.assertEqual(self.pull("extra")["next"], "T132")
                self.read("--release-worker", "extra")

    def test_concurrent_one_task_and_expired_owner_cannot_release_successor(self):
        self.tasks.write_text("- [ ] T132 [US34] src/a.py\n")
        result = self.race("old", "other", "third")
        self.assertCountEqual(result, ["T132", None, None])
        old = ("old", "other", "third")[result.index("T132")]
        expires = json.loads(self.state.read_text())[old]["expires"]
        with patch("scripts.leases.time.time", return_value=expires):
            self.invoke("--task", "resume", "--worker-id", old, reject=True)
            self.assertEqual(self.pull("new")["next"], "T132")
            self.assertIsNone(self.read("--release-worker", old)["released"])
            self.assertEqual(self.read("--task", "resume", "--worker-id", "new")["task"], "T132")
        self.assertEqual(self.tasks.read_text(), "- [ ] T132 [US34] src/a.py\n")

    def test_readers_never_create_renew_or_prune_reservations(self):
        previews = [("--queue-state",), ("--check-order",), ("--schedule",), ("--pull",)]
        for args in [*previews, ("--task", "resume")]:
            self.read(*args)
        self.assertFalse(self.state.exists())
        expires = self.pull("a")["reservation"]["expires"]
        before = self.state.read_bytes(), self.state.stat().st_ino
        for args in [*previews, ("--task", "resume", "--worker-id", "a")]:
            self.read(*args)
        with patch("scripts.leases.time.time", return_value=expires):
            self.assertEqual(self.read("--pull")["next"], "T132")
        self.assertEqual((self.state.read_bytes(), self.state.stat().st_ino), before)

    def test_one_slot_refill_after_completion_cancellation_and_capacity_changes(self):
        first, second = self.pull("a")["next"], self.pull("b")["next"]
        self.assertEqual([first, second], ["T132", "T068"])
        before = self.state.read_bytes()
        for total in (1, 0):
            self.capacity(total)
            self.assertIsNone(self.pull("c")["next"])
            self.assertEqual(self.state.read_bytes(), before)
            self.assertEqual(self.read("--task", "resume", "--worker-id", "b")["task"], second)
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T132", "[x] T132"))
        self.capacity(1)
        self.assertIsNone(self.pull("c")["next"])
        self.capacity(2, occupied_workers=1, available_workers=1)
        self.assertEqual(self.pull("c")["next"], "T075")
        self.assertEqual(self.read("--task", "resume", "--worker-id", "b")["task"], second)
        self.assertIsNone(self.pull("d")["next"])
        self.tasks.write_text(self.tasks.read_text().replace("[ ] T075", "[~] T075"))
        self.assertEqual(self.pull("d")["next"], "T076")
        self.assertEqual(self.tasks.read_text().count("[ ]"), 2)

    def test_failed_verification_requires_release_then_another_worker_can_retry(self):
        self.tasks.with_name("task-units.json").write_text('{"T132":[["Build","Check"]]}')
        command = dict(id="broken", argv=[sys.executable, "-c", "raise SystemExit(1)"])
        self.tasks.with_name("unit-checks.json").write_text(json.dumps({"T132.1": [command]}))
        self.read("--approve-checks", self.read("--check-plan")["sha256"])
        Path("proof").write_text("Candidate")
        self.pull("a")
        self.pull("b")
        with self.assertRaises(SystemExit):
            self.invoke("--task", "resume", "--worker-id", "a", "--after", "T132.1", "--evidence", "proof")
        self.assertIsNone(self.pull("c")["next"])
        self.assertEqual(self.read("--release-worker", "a")["released"], "T132")
        self.assertIsNone(self.read("--release-worker", "a")["released"])
        replacement = self.read("--pull", "--worker-id", "c", "--exclude-task", "T132")
        self.assertEqual(replacement["next"], "T075")
        self.read("--release-worker", "c")
        self.assertEqual(self.pull("retry")["next"], "T132")
        self.assertEqual(self.tasks.read_text().count("[ ]"), 4)

    def git(self, *args):
        cmd = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        return subprocess.check_output([*cmd, *args], text=True).strip()

    def commit(self, path):
        Path(path).write_text("changed")
        self.git("add", path)
        self.git("commit", "-qm", path)

    def test_revision_changes_checked_against_scope_and_verification_inputs(self):
        self.git("init", "-q")
        Path("src").mkdir()
        self.commit("baseline")
        command = dict(id="check", argv=["true"], inputs=["contract"])
        self.tasks.with_name("unit-checks.json").write_text(json.dumps({"T068": [command]}))
        self.pull("a")
        self.commit("unrelated")
        self.assertEqual(self.read("--task", "resume", "--worker-id", "a")["task"], "T132")
        self.assertEqual(self.pull("b")["next"], "T068")
        for worker, changed in (("a", "src/a.py"), ("b", "contract")):
            self.commit(changed)
            before = self.state.read_bytes()
            self.invoke("--task", "resume", "--worker-id", worker, reject=True)
            self.assertIsNone(self.pull(worker)["next"])
            self.assertEqual(self.state.read_bytes(), before)
            self.read("--release-worker", worker)

    def test_receipt_is_revalidated_on_the_integrated_candidate_before_acceptance(self):
        self.git("init", "-q")
        self.commit("baseline")
        Path("src").mkdir()
        Path("src/a.py").write_text("initial")
        Path("proof").write_text("worker handoff")
        spec = self.tasks.with_name("spec.md")
        criterion = "- FR-1: The candidate must pass."
        spec.write_text(criterion)
        self.tasks.with_name("task-units.json").write_text('{"T132":[["Build","Check"]]}')
        junit = '<testsuite><testcase classname="Build" name="check"/></testsuite>'
        script = ("import os; from pathlib import Path; "
                  f"Path(os.environ['SPEC_SLICES_GATE_JUNIT']).write_text({junit!r})")
        check = dict(id="build", argv=[sys.executable, "-c", script], inputs=["src/a.py"],
                     criterion=dict(id="FR-1", source=str(spec), text=criterion),
                     junit=dict(required_cases=["Build#check"], min_passed=1))
        self.tasks.with_name("unit-checks.json").write_text(json.dumps({"T132.1": [check]}))
        self.read("--approve-checks", self.read("--check-plan")["sha256"])
        self.pull("a")
        result = self.read("--task", "resume", "--worker-id", "a", "--after", "T132.1", "--evidence", "proof")
        self.assertTrue(result["review_parent"])
        receipt, = self.state.parent.glob("verify-*/result.json")
        gate = ["--gate-unit", "T132.1"]
        reuse = [*gate, "--receipt", receipt.parent.name]
        self.commit("unrelated")
        confirmed = self.read(*reuse)
        self.assertEqual(confirmed["current_revision"], self.git("rev-parse", "HEAD"))
        self.assertNotEqual(confirmed["current_revision"], confirmed["revision"])
        self.commit("src/a.py")
        rejected = subprocess.run([sys.executable, "-B", slices.__file__, *reuse],
                                  text=True, capture_output=True, timeout=20)
        self.assertEqual(rejected.returncode, 4, rejected.stderr)
        self.assertEqual(json.loads(rejected.stdout)["status"], "stale")
        self.read("--release-worker", "a")
        fresh = self.read(*gate)
        self.assertEqual(fresh["revision"], self.git("rev-parse", "HEAD"))
        self.assertEqual(fresh["executed"], 1)
        self.assertEqual(self.tasks.read_text().count("[ ]"), 4)

    def test_head_change_during_grant_leaves_no_reservation(self):
        self.git("init", "-q")
        self.commit("baseline")
        host = json.loads(os.environ["SPEC_SLICES_CONTEXT"])

        def snapshots():
            yield host
            self.commit("changed-during-validation")
            yield host

        with patch("scripts.session.snapshot", side_effect=snapshots()):
            self.invoke("--pull", "--worker-id", "a", reject=True)
        self.assertFalse(self.state.exists())

    def test_legacy_git_lease_and_changed_plan_require_reconciliation(self):
        self.git("init", "-q")
        self.commit("baseline")
        self.pull("a")
        rows = json.loads(self.state.read_text())
        rows["a"].pop("revision")
        self.state.write_text(json.dumps(rows))
        self.invoke("--task", "resume", "--worker-id", "a", reject=True)
        self.assertIsNone(self.pull("b")["next"])
        self.assertEqual(self.read("--release-worker", "a")["released"], "T132")
        self.assertEqual(self.pull("b")["next"], "T132")
        checks = {"T132": [dict(id="added", argv=["true"])]}
        self.tasks.with_name("unit-checks.json").write_text(json.dumps(checks))
        self.invoke("--task", "resume", "--worker-id", "b", reject=True)
        self.assertIsNone(self.pull("b")["next"])

    def test_invalid_duplicate_owners_are_not_silently_overwritten(self):
        self.pull("a")
        row = json.loads(self.state.read_text())["a"]
        for bad in (json.dumps(dict(a=row, b=row)), '{"a":{},"a":' + json.dumps(row) + '}'):
            self.state.write_text(bad)
            self.invoke("--pull", "--worker-id", "c", reject=True)
            self.assertEqual(self.state.read_text(), bad)

    def test_failed_atomic_replace_preserves_previous_owners(self):
        self.pull("a")
        before = self.state.read_bytes()
        files = list(self.state.parent.iterdir())
        with patch.object(Path, "replace", side_effect=OSError("simulated disk failure")):
            with self.assertRaises(OSError):
                self.pull("b")
        self.assertEqual(self.state.read_bytes(), before)
        self.assertCountEqual(self.state.parent.iterdir(), files)
        self.assertEqual(self.pull("b")["next"], "T068")
