"""Reproduce admission on an isolated synthetic backlog with simulated host telemetry."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def compare(root, *, baseline=False):
    script = Path(root).resolve() / "extension/scripts/slices.py"
    tasks = [("T132", "US34", "src/theme.ts"), ("T068", "US34", "src/colors.ts"),
             ("T075", "US23", "src/accounts.ts"), ("T076", "US23", "src/roles.ts")]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "specs/001-example"
        folder.mkdir(parents=True)
        (Path(tmp) / ".specify").mkdir()
        (folder / "tasks.md").write_text("".join(
            f"- [ ] {task} [{story}] Edit {path}\n" for task, story, path in tasks))
        policy = folder / "task-order.json"
        mapping = folder / "story-schedule.json"
        policy.write_text('{"version":1,"mode":"pull"}')
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SPEC_SLICES_", "CODEX_"))}
        env["XDG_STATE_HOME"] = str(Path(tmp) / "state")

        def run(case, slots, expected):
            host = dict(model="fixture", window=32768, used=100, isolated_workers=slots)
            p = subprocess.run([sys.executable, "-B", str(script), "--pull"], cwd=tmp,
                               env=dict(env, SPEC_SLICES_CONTEXT=json.dumps(host)),
                               timeout=20, text=True, capture_output=True)
            ids = [a["task"] for a in json.loads(p.stdout)["assignments"]] if not p.returncode else None
            print(case, ids if ids is not None else p.stderr.strip()[-140:])
            if not baseline and ids != expected:
                raise AssertionError((case, ids, expected))

        keys = [row[0] for row in tasks]
        for n in (0, 1, 2, 3, 4, 8):
            run(f"isolated={n}", n, keys[:n])
        policy.write_text('{"version":1,"mode":"strict"}')
        run("strict", 4, keys[:1])
        policy.write_text('{"version":1,"mode":"pull"}')
        rows = [dict(story=story, tasks=[k for k, s, _ in tasks if s == story],
                     paths=[], depends_on=[], task_scopes={
                         k: {"paths": [p]} for k, s, p in tasks if s == story})
                for story in ("US34", "US23")]
        mapping.write_text(json.dumps(dict(enabled=True, stories=rows)))
        run("no project cap", 4, keys)
        rows[0]["task_scopes"]["T068"]["paths"] = ["src/theme.ts"]
        mapping.write_text(json.dumps(dict(enabled=True, stories=rows, max_workers=2)))
        run("conflict and cap=2", 4, ["T132", "T075"])
        if (Path(tmp) / "state").exists():
            raise AssertionError("Preview created state")


if __name__ == "__main__":
    compare(sys.argv[1], baseline="--baseline" in sys.argv)
