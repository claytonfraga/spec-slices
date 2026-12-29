"""Exercise the offline gate with real Playwright JUnit output, without a browser."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

CONFIG = """module.exports = {
  projects: [{ name: "chromium-light" }, { name: "firefox-dark" }],
  testMatch: "matrix.spec.cjs",
  workers: 1,
  retries: 0,
  reporter: [["junit", {
    outputFile: process.env.SPEC_SLICES_GATE_JUNIT,
    includeProjectInTestName: true,
  }]],
}
"""
TEST = """const { test, expect } = require("@playwright/test")
test("matrix acceptance", () => expect(1).toBe(1))
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("playwright_node_modules", type=Path)
    args = parser.parse_args()
    modules = args.playwright_node_modules.resolve(strict=True)
    runner = modules / "@playwright" / "test" / "cli.js"
    if not runner.is_file():
        parser.error("Provide node_modules containing @playwright/test")
    cli = Path(__file__).resolve().parents[1] / "extension" / "scripts" / "slices.py"
    with TemporaryDirectory(prefix="spec-slices-playwright-gate-") as directory:
        root = Path(directory)
        feature = root / "specs" / "001-gate"
        feature.mkdir(parents=True)
        (root / "node_modules").symlink_to(modules, target_is_directory=True)
        (root / "playwright.config.cjs").write_text(CONFIG)
        (root / "matrix.spec.cjs").write_text(TEST)
        criterion = "- FR-045: Both configured projects complete the scenario."
        (feature / "spec.md").write_text(criterion + "\n")
        (feature / "tasks.md").write_text("- [ ] T045 Verify matrix\n")
        (feature / "task-units.json").write_text('{"T045":[["Run matrix","Inspect cases"]]}\n')
        ids = [f"matrix.spec.cjs#[{project}] matrix acceptance"
               for project in ("chromium-light", "firefox-dark")]
        command = {
            "id": "matrix", "argv": ["node", str(runner), "test"],
            "inputs": ["playwright.config.cjs", "matrix.spec.cjs"],
            "criterion": {"id": "FR-045", "source": "specs/001-gate/spec.md", "text": criterion},
            "junit": {"min_passed": 2, "required_cases": ids}, "timeout": 15,
        }
        (feature / "unit-checks.json").write_text(json.dumps({"T045.1": [command]}))
        env = dict(os.environ, XDG_STATE_HOME=str(root / "state"))

        def check(*flags):
            run = subprocess.run([sys.executable, "-B", str(cli), *flags], cwd=root, env=env,
                                 check=True, capture_output=True, text=True, timeout=20)
            return json.loads(run.stdout)

        check("--approve-checks", check("--check-plan")["sha256"])
        receipt = check("--gate-unit", "T045.1")
        assert receipt["checks"][0]["evidence"]["required"] == {key: "passed" for key in ids}
        assert check("--gate-unit", "T045.1", "--receipt", receipt["receipt_id"])["executed"] == 0
        print("Real Playwright JUnit passed both project-specific case assertions and receipt reuse.")


if __name__ == "__main__":
    main()
