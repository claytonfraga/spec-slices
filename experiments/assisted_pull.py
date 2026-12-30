"""Exercise the public CLI with a disposable queue and one simulated worker."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def demo(root):
    script = Path(root).resolve() / "extension/scripts/slices.py"
    with tempfile.TemporaryDirectory() as tmp:
        feature = Path(tmp) / "specs/001-example"
        feature.mkdir(parents=True)
        (Path(tmp) / ".specify").mkdir()
        tasks = feature / "tasks.md"
        tasks.write_text("- [ ] T001 [US1] Edit src/data.py\n- [ ] T002 [US1] Edit src/query.py\n"
                         "- [ ] T003 [US2] Edit src/nav.py\n- [ ] T004 [US2] Edit src/menu.py\n")
        policy = feature / "task-order.json"
        policy.write_text(json.dumps(dict(version=1, mode="pull", selection="assisted",
                                          requires=dict(T001=[], T002=["T001"], T003=[], T004=[]),
                                          blocked=dict(T001="Waiting for data"))))
        before = tasks.read_bytes(), policy.read_bytes()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SPEC_SLICES_", "CODEX_"))}
        state = Path(tmp) / "state"
        env.update(XDG_STATE_HOME=str(state), SPEC_SLICES_CONTEXT=json.dumps(
            dict(model="fixture", window=32768, used=100, isolated_workers=1)))

        def cli(*args, reject=False):
            result = subprocess.run([sys.executable, "-B", str(script), "--quiet", *args],
                                    cwd=tmp, env=env, capture_output=True, text=True, timeout=20)
            if bool(result.returncode) != reject:
                raise AssertionError((args, result.returncode, result.stderr, result.stdout))
            if not reject:
                return json.loads(result.stdout)

        query = cli("--candidates")
        assert query == cli("--candidates") and not state.exists()
        assert query["selected"] == ["T003"] and query["eligible"] == ["T003", "T004"]
        print("Eligible", query["eligible"], "Suggested", query["selected"])

        def claim(task, reject):
            return cli("--pull", "--worker-id", "editor", "--choose", task, "--queue-version",
                       query["queue_version"], "--reason", "Finish the open menu", reject=reject)

        claim("T002", True)
        assert cli("--candidates") == query
        assert claim("T004", False)["selected"] == ["T004"]
        assert cli("--task", "resume", "--worker-id", "editor")["task"] == "T004"
        cli("--release-worker", "editor")
        claim("T004", True)
        assert before == (tasks.read_bytes(), policy.read_bytes())
        print("Reserved and resumed T004. Blocked T002 and stale choice rejected. Queue intact.")


if __name__ == "__main__":
    demo(sys.argv[1])
