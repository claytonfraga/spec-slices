"""0.6.14 exposed eligible peers but could only reserve the first suggestion."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import leases, slices, verification
if __package__:
    from . import test_review
else:
    import test_review


@unittest.skipUnless(os.name == "posix", "Local reservations require the POSIX workspace lock")
class AssistedSelection(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        os.environ["XDG_STATE_HOME"] = str(Path.cwd() / "state")
        self.state = verification.state_directory(self.tasks.parent, create=False) / "workers.json"
        self.policy = self.tasks.with_name("task-order.json")
        self.tasks.write_text("- [ ] T001 [US1] src/a.py\n- [ ] T002 [US2] src/b.py\n"
                              "- [ ] T003 [US3] src/c.py\n- [ ] T004a-UI [US3] src/d.py\n"
                              "- [ ] T005 [US4] src/e.py\n")
        self.config = dict(version=1, mode="pull", selection="assisted",
                           requires={"T001": [], "T002": ["T001"], "T003": [], "T004a-UI": []},
                           blocked={"T001": "Review"})
        self.order()
        self.host()

    def order(self, **changes):
        self.policy.write_text(json.dumps(self.config | changes))

    def host(self, **changes):
        host = dict(model="test", window=32768, used=100, isolated_workers=1) | changes
        os.environ["SPEC_SLICES_CONTEXT"] = json.dumps(host)
        return host

    def query(self, *args):
        return json.loads(self.invoke("--candidates", *args))

    def claim(self, version, task="T004a-UI", worker="owner", reason="Finish frontend"):
        return ["--pull", "--worker-id", worker, "--choose", task,
                "--queue-version", version, "--reason", reason]

    def test_complete_ids_read_only_and_choose_outside_first_batch(self):
        self.tasks.write_text(self.tasks.read_text().replace("src/d.py", "src/d.py\n  private note"))
        data = self.query()
        self.assertEqual(self.query(), data)
        self.assertFalse(self.state.parent.exists())
        self.assertEqual(data["selected"], ["T003"])
        self.assertEqual(data["eligible"], ["T003", "T004a-UI"])
        self.assertEqual(data["capacity_waiting"], ["T004a-UI"])
        details = {r["task"]: r for r in data["candidates"]}
        self.assertEqual(set(details), set(self.config["requires"]) | {"T005"})
        self.assertEqual(details["T001"]["dependents"], ["T002"])
        self.assertIn("Review", details["T001"]["reason"])
        self.assertIn("T001", details["T002"]["reason"])
        self.assertIn("Declare", details["T005"]["reason"])
        self.assertEqual(details["T004a-UI"]["story"], "US3")
        self.assertNotIn("private note", str(data))
        version = data["queue_version"]
        for task in ("T001", "T002", "T005", "T004", "T999"):
            self.assertFalse(details.get(task, {}).get("eligible"))
            self.invoke(*self.claim(version, task), reject=True)
        self.assertEqual(self.query(), data)
        self.assertFalse(self.state.exists())
        pull = json.loads(self.invoke(*self.claim(version)))
        self.assertEqual(pull["selected"], ["T004a-UI"])
        self.assertEqual(pull["capacity_waiting"], ["T003"])
        expected = dict(task="T004a-UI", worker="owner", reason="Finish frontend",
                        revision=None, queue_version=version)
        self.assertEqual(pull["reservation"]["choice"], expected)
        self.assertEqual(json.loads(self.state.read_text())["owner"]["choice"], expected)
        self.assertNotIn("private note", self.state.read_text())

    def test_retry_renew_resume_release_and_requery(self):
        original = self.tasks.read_bytes()
        version = self.query()["queue_version"]
        first = json.loads(self.invoke(*self.claim(version)))["reservation"]
        before = self.state.read_bytes()
        self.invoke(*self.claim(version), reject=True)
        self.invoke(*self.claim(self.query()["queue_version"], task="T003"), reject=True)
        self.assertEqual(before, self.state.read_bytes())
        renewed = json.loads(self.invoke("--pull", "--worker-id", "owner"))
        self.assertEqual(first["choice"], renewed["reservation"]["choice"])
        for _ in range(2):
            data = json.loads(self.invoke("--task", "resume", "--worker-id", "owner"))
            self.assertEqual(data["task"], "T004a-UI")
            self.invoke("--release-worker", "other")
        self.invoke("--release-worker", "owner")
        archive = self.state.with_name(f"choice-{version}.json")
        self.assertEqual(json.loads(archive.read_text()), first["choice"])
        self.invoke(*self.claim(version), reject=True)
        self.assertEqual(self.query()["next"], "T003")
        self.assertEqual(original, self.tasks.read_bytes())

    def test_legacy_configuration_and_no_preference(self):
        for policy in (dict(version=1), dict(version=1, mode="pull"), self.config):
            self.policy.write_text(json.dumps(policy))
            data = self.query()
            if "selection" not in policy:
                self.invoke(*self.claim(data["queue_version"]), reject=True)
                self.assertEqual(data["selection"], "deterministic")
                self.assertEqual(data["next"], "T001")
            self.assertEqual(json.loads(self.invoke("--pull"))["next"], data["next"])
            self.assertEqual(json.loads(self.invoke("--task", "resume"))["task"], data["next"])
            result = json.loads(self.invoke("--pull", "--worker-id", "one"))
            self.assertEqual(result["selected"], [data["next"]])
            self.invoke("--release-worker", "one")

    def test_capacity_and_context_rechecked_while_usage_can_change(self):
        version = self.query()["queue_version"]
        for options in [dict(isolated_workers=0), dict(occupied_workers=1), dict(used=32767),
                        dict(used=None), dict(infrastructure_workers=0)]:
            self.host(**options)
            self.invoke(*self.claim(version), reject=True)
            data = self.query()
            self.assertEqual(data["status"], "blocked")
            self.assertEqual(data["capacity_waiting"], ["T003", "T004a-UI"])
            self.assertTrue(data["reasons"])
            self.assertFalse(self.state.exists())
        host = self.host(used=400)
        with patch("scripts.session.snapshot", side_effect=[host, host | {"isolated_workers": 0}]):
            self.invoke(*self.claim(version), reject=True)
        self.assertFalse(self.state.exists())
        self.assertEqual(json.loads(self.invoke(*self.claim(version)))["next"], "T004a-UI")

    def test_capacity_wait_differs_from_blocked_and_finished(self):
        self.order(blocked={task: "external" for task in self.config["requires"]})
        data = self.query()
        self.assertEqual((data["status"], data["capacity_waiting"]), ("blocked", []))
        self.tasks.write_text(self.tasks.read_text().replace("[ ]", "[~]"))
        data = self.query()
        self.assertEqual((data["status"], data["capacity_waiting"]), ("complete", []))

    def test_two_available_workers_within_and_across_stories(self):
        self.host(isolated_workers=2)
        for label in ("US3", "US4"):
            self.tasks.write_text(self.tasks.read_text().replace("US3] src/d.py", label + "] src/d.py"))
            first = self.query()
            self.assertEqual(first["selected"], ["T003", "T004a-UI"])
            self.invoke(*self.claim(first["queue_version"]))
            self.invoke(*self.claim(first["queue_version"], "T003", "two"), reject=True)
            self.invoke(*self.claim(self.query()["queue_version"], "T003", "two"))
            self.assertEqual(self.query()["active"], ["T004a-UI", "T003"])
            self.invoke("--release-worker", "two")
            self.invoke("--release-worker", "owner")

    def test_obsolete_state_policy_inputs_or_head_require_fresh_query(self):
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=test", "-c",
                                            "user.email=test@example.invalid", *args], text=True).strip()
        git("init", "-q")
        git("commit", "--allow-empty", "-qm", "baseline")
        version = self.query()["queue_version"]
        git("commit", "--allow-empty", "-qm", "new revision")
        self.invoke(*self.claim(version), reject=True)
        self.assertEqual(self.query()["revision"], git("rev-parse", "HEAD"))
        changes = [
            lambda: self.order(blocked=dict(T001="Review", T003="Retry")),
            lambda: self.tasks.write_text(self.tasks.read_text().replace("src/c.py", "src/q.py")),
            lambda: self.tasks.with_name("task-units.json").write_text('{"T004a-UI":[["Edit","Check"]]}'),
            lambda: self.tasks.with_name("unit-checks.json").write_text(json.dumps(
                {"T004a-UI": [dict(id="build", argv=["true"], inputs=["contract"])]})),
            lambda: Path("contract").write_text("updated"),
            lambda: self.order(blocked={"T001": "Review", "T004a-UI": "Wait"}),
        ]
        for change in changes:
            version = self.query()["queue_version"]
            change()
            with self.assertRaisesRegex(ValueError, "Stale queue"):
                self.invoke(*self.claim(version))
            self.assertFalse(self.state.exists())
        self.assertNotIn("T004a-UI", self.query()["eligible"])

    def test_expiry_and_intervening_block(self):
        self.host(isolated_workers=2)
        with patch("scripts.leases.time.time", return_value=100):
            self.invoke(*self.claim(self.query()["queue_version"]))
            version = self.query()["queue_version"]
        with patch("scripts.leases.time.time", return_value=100 + leases.TTL):
            self.invoke(*self.claim(version, "T003", "new"), reject=True)
            self.invoke("--task", "resume", "--worker-id", "owner", reject=True)
            self.invoke(*self.claim(self.query()["queue_version"], "T003", "new"))
            self.assertEqual(len(list(self.state.parent.glob("choice-*.json"))), 1)
            self.order(blocked={"T001": "Review", "T003": "Paused"})
            self.invoke("--task", "resume", "--worker-id", "new", reject=True)
            self.invoke("--release-worker", "new")
            self.assertEqual(self.query()["eligible"], ["T004a-UI"])
        self.assertEqual(self.tasks.read_text().count("[ ]"), 5)

    def test_edit_in_nested_directory_or_during_admission_invalidates_choice(self):
        self.tasks.with_name("story-schedule.json").write_text(json.dumps(dict(enabled=True, stories=[
            dict(story="US3", tasks=["T003", "T004a-UI"], paths=["src/"], depends_on=[])])))
        source = Path("src/package/entry.py")
        source.parent.mkdir(parents=True)
        source.write_text("before")
        version = self.query()["queue_version"]
        source.write_text("after edit")
        with self.assertRaisesRegex(ValueError, "Stale queue"):
            self.invoke(*self.claim(version))
        version = self.query()["queue_version"]

        def refresh():
            host = self.host()
            yield host
            source.write_text("concurrent edit")
            yield host

        with patch("scripts.session.snapshot", side_effect=refresh()), self.assertRaisesRegex(
                ValueError, "Queue inputs changed"):
            self.invoke(*self.claim(version))
        self.assertFalse(self.state.exists())

    def test_selection_respects_exclusions_and_explicit_ceiling(self):
        options = ["--agent-workers", "0", "--exclude-task", "T003"]
        data = self.query(*options)
        self.assertEqual(data["eligible"], ["T004a-UI"])
        self.assertEqual(data["capacity_waiting"], ["T004a-UI"])
        for extra in [[], options, options[:2], options[2:]]:
            self.invoke(*self.claim(data["queue_version"]), *extra, reject=True)
        self.assertFalse(self.state.exists())

    def test_changed_derived_units_require_requery_and_reconciliation(self):
        self.tasks.write_text(self.tasks.read_text().replace("src/d.py", "BDD"))
        scenario = self.tasks.with_name("checkout.feature")
        version = self.query()["queue_version"]
        scenario.write_text("@US3\nScenario: first\n")
        self.invoke(*self.claim(version), reject=True)
        self.invoke(*self.claim(self.query()["queue_version"]))
        self.assertIn("first", self.invoke("--task", "resume", "--worker-id", "owner"))
        scenario.write_text("@US3\nScenario: second\n")
        self.invoke("--task", "resume", "--worker-id", "owner", reject=True)

    def test_invalid_dependency_diagnostics_precede_admission(self):
        for edges, error in [({"T003": ["T999"]}, "Missing task T999"),
                             ({"T003": ["T004a-UI"], "T004a-UI": ["T003"]}, "Dependency cycle")]:
            self.order(requires=edges)
            with self.assertRaisesRegex(ValueError, error):
                self.query()
            self.invoke(*self.claim("a"*64), reject=True)
        self.assertFalse(self.state.exists())

    def test_choice_contract_and_atomic_replace_failure(self):
        version = self.query()["queue_version"]
        for args in (["--candidates", "--worker-id", "one"], ["--pull", "--choose", "T003"],
                     ["--pull", "--reason", "alone"], self.claim(version)[:-2],
                     *(self.claim(version, reason=r) for r in [" ", "two\nlines", "a" * 241])):
            self.invoke(*args, reject=True)
        with patch.object(Path, "replace", side_effect=OSError("disk failure")), self.assertRaises(OSError):
            self.invoke(*self.claim(version))
        self.assertFalse(self.state.exists())
        self.assertFalse(list(self.state.parent.iterdir()))

    def test_concurrent_same_task_or_overlapping_writes_never_assign_a_substitute(self):
        self.host(isolated_workers=2)
        self.tasks.write_text(self.tasks.read_text().replace("src/d.py", "SRC/c.py"))
        for task in ("T003", "T004a-UI"):
            data = self.query()
            self.assertEqual(data["eligible"], ["T003", "T004a-UI"])
            self.assertEqual(data["selected"], ["T003"])
            args = [self.claim(data["queue_version"], key, worker)
                    for worker, key in [("one", "T003"), ("two", task)]]
            jobs = [subprocess.Popen([sys.executable, "-B", slices.__file__, *arg],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    for arg in args]
            outputs = [job.communicate(timeout=20) for job in jobs]
            self.assertCountEqual([job.returncode for job in jobs], [0, 1], outputs)
            rows = leases.active(self.tasks.parent)
            self.assertEqual(len(rows), 1)
            owner = next(iter(rows))
            self.assertEqual(rows[owner]["task"], "T003" if owner == "one" else task)
            self.assertEqual(self.query()["eligible"], [])
            other = "T003" if rows[owner]["task"] != "T003" else "T004a-UI"
            self.invoke(*self.claim(self.query()["queue_version"], other, "new"), reject=True)
            self.invoke("--release-worker", owner)
