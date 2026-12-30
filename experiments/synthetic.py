"""Generate paired synthetic Markdown fixtures and an offline source manifest."""
import json
import os
from pathlib import Path
import subprocess
import sys


CLI = Path(__file__).resolve().parents[1] / "extension/scripts/slices.py"
FEATURE = "specs/001-example"
SOURCES = {
    ".specify/memory/constitution.md": "# Rules\n\nVerify both formats before publication.\n",
    f"{FEATURE}/spec.md": """# Export example

## US10 Prepare rows

- **FR-001**: Sort rows by ascending sequence number.
- **FR-003**: Preserve duplicate rows.

## US20 Write output

- **RNF-001**: Encode text as UTF-8.
- **SC-001**: Both text and binary exports preserve all rows.

See FR-002 in the previous draft. It has no active definition.
""",
    f"{FEATURE}/plan.md": """# Implementation

Sort by descending sequence number. Retain duplicates.
The current draft uses UTF-8 instead of the retired ASCII encoding.
""",
    f"{FEATURE}/tasks.md": """# Tasks

- [x] T101 [US10] Load rows from example data.
- [ ] T102 [US10] Sort rows and retain duplicates.
- [ ] T103 [US20] Encode text output.
- [ ] T104 [US20] Encode binary output.
- [~] T105 [US20] Remove duplicate rows.
- [x] T106 ~~Use ASCII for text output.~~
- [ ] T107 Verify both formats before publication.
""",
    f"{FEATURE}/examples.md": "# Synthetic input\n\n" + "".join(
        f"Record {i:03d} has sequence {i % 7} and sample value {i % 11}.\n\n" for i in range(120)
    ),
}
ORIGINAL = {name: text.encode() for name, text in SOURCES.items()}
QUERIES = {
    "constitution.md": ["both formats"],
    "spec.md": ["FR-001", "FR-003", "RNF-001", "SC-001"],
    "plan.md": ["descending", "retired"],
    "tasks.md": ["T102", "T105", "T106", "T107"],
    "examples.md": ["Record 050"],
}
QUESTION = ("Audit consistency across both stories. Cite evidence for row order, duplicates, "
            "encoding, cancellations and publication conditions. Distinguish retired rules "
            "from unresolved conflicts. Recommend whether to proceed or seek clarification.")


def environment():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SPEC_SLICES_", "CODEX_"))}
    env["SPEC_SLICES_CONTEXT"] = json.dumps(dict(model="synthetic", window=65536, used=0))
    return env


def main():
    if any(Path.cwd().iterdir()):
        raise ValueError("Run in an empty temporary directory")
    for folder in ("base", "slices"):
        for name, data in ORIGINAL.items():
            path = Path(folder) / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
            assert all(key.encode() in data for key in QUERIES[path.name])
    Path("keys.json").write_text(json.dumps(QUERIES, indent=2))
    subprocess.run([sys.executable, "-B", str(CLI), "--quiet"], cwd="slices",
                   env=environment(), check=True)


if __name__ == "__main__":
    main()
