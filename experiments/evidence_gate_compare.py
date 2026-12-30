"""Paired conformance test with synthetic export and import scenarios.

Use: python3 -B experiments/evidence_gate_compare.py BASELINE_ROOT CANDIDATE_ROOT
The same producer runs on both sides. Candidate plans add only gate metadata.
"""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

CASES = (
    ("preview-only", ("Export#preview",), ("Export#complete",), (), 0, "incomplete"),
    ("zero-tests", (), ("Export#complete",), (), 0, "incomplete"),
    ("two-formats", ("Export#text", "Export#binary"),
     ("Export#text", "Export#binary"), (), 0, "passed"),
    ("old-artifact-only", None, ("Export#complete",), (), 0, "incomplete"),
    ("import-skipped", ("Import#empty", "Import#full"),
     ("Import#full",), ("Import#full",), 0, "incomplete"),
    ("import-complete", ("Import#text", "Import#binary"),
     ("Import#text", "Import#binary"), (), 0, "passed"),
    ("failed-command", ("Export#complete",), ("Export#complete",), (), 7, "failed"),
)

PRODUCER = """import os, pathlib, sys
output = pathlib.Path(os.environ.get("SPEC_SLICES_GATE_JUNIT", "legacy-junit.xml"))
if pathlib.Path("fixture.xml").is_file():
    output.write_bytes(pathlib.Path("fixture.xml").read_bytes())
path = pathlib.Path("calls")
path.write_text(str(int(path.read_text()) + 1) if path.exists() else "1")
raise SystemExit(int(sys.argv[1]))
"""


def create_xml(cases, skipped):
    suite = ET.Element("testsuite")
    for case in cases:
        namespace, name = case.split("#")
        item = ET.SubElement(suite, "testcase", classname=namespace, name=name)
        if case in skipped:
            ET.SubElement(item, "skipped")
    return ET.tostring(suite)


def scenario(source, root, case, strict):
    name, cases, required, skipped, code, _ = case
    feature = root / "specs" / "001-evidence"
    feature.mkdir(parents=True)
    task = "T101"
    unit = task + ".1"
    (feature / "tasks.md").write_text(f"- [ ] {task} Verify the example\n")
    (feature / "task-units.json").write_text(json.dumps({task: [["Run checks", "Inspect evidence"]]}))
    criterion = "FR-001: Process every input row."
    (feature / "spec.md").write_text(f"# Spec\n\n- {criterion}\n")
    (root / "producer.py").write_text(PRODUCER)
    (root / "behavior.txt").write_text("example input")
    inputs = ["producer.py", "behavior.txt"]
    if cases is not None:
        (root / "fixture.xml").write_bytes(create_xml(cases, skipped))
        inputs.append("fixture.xml")
    if name == "old-artifact-only":
        (root / "legacy-junit.xml").write_bytes(create_xml(required, ()))
    cmd = {"id": "checks", "argv": [sys.executable, "producer.py", str(code)], "inputs": inputs}
    if strict:
        cmd.update(criterion={"id": "FR-001", "source": "specs/001-evidence/spec.md",
                              "text": f"- {criterion}"},
                   junit={"required_cases": list(required), "min_passed": len(required)})
    (feature / "unit-checks.json").write_text(json.dumps({unit: [cmd]}))
    env = dict(os.environ, XDG_STATE_HOME=str(root / ".state"))
    script = source / "extension" / "scripts" / "slices.py"

    def cli(*arguments):
        result = subprocess.run([sys.executable, "-B", str(script), *arguments],
                                cwd=root, env=env, text=True, capture_output=True, timeout=20)
        try:
            return result.returncode, json.loads(result.stdout)
        except ValueError as error:
            raise AssertionError(result.stderr) from error

    plan = cli("--check-plan")[1]
    assert cli("--approve-checks", plan["sha256"])[0] == 0
    flag = "--gate-unit" if strict else "--verify-unit"
    _, receipt = cli(flag, unit)
    if strict and name == "two-formats":
        assert receipt["status"] == "passed"
        token = receipt["receipt_id"]
        (root / "unrelated.md").write_text("Outside verification scope.")
        assert cli(flag, unit, "--receipt", token)[1]["status"] == "passed"
        (root / "behavior.txt").write_text("Changed relevant input.")
        assert cli(flag, unit, "--receipt", token)[1]["status"] == "stale"
        (root / "behavior.txt").write_text("example input")
        (feature / "spec.md").write_text(f"# Spec\n\n- {criterion} Include empty inputs.\n")
        assert cli(flag, unit, "--receipt", token)[1]["status"] == "stale"
    assert (root / "calls").read_text() == "1"
    return receipt["status"]


def main():
    parser = ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path, nargs="?")
    args = parser.parse_args()
    results = []
    with TemporaryDirectory(prefix="spec-slices-gate-comparison-") as directory:
        for index, case in enumerate(CASES):
            root = Path(directory)
            expected = case[-1]
            baseline = scenario(args.baseline.resolve(), root / f"baseline-{index}", case, False)
            row = {"case": case[0], "expected": expected, "baseline": baseline}
            if args.candidate:
                candidate = scenario(args.candidate.resolve(), root / f"candidate-{index}", case, True)
                row["candidate"] = candidate
            results.append(row)
    print(json.dumps(results, indent=2))
    if args.candidate:
        assert all(row["expected"] == row["candidate"] for row in results)
        assert any(row["baseline"] == "passed" != row["expected"] for row in results)


if __name__ == "__main__":
    main()
