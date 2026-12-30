"""Verify the probe event trail and the matching on-disk slice manifest."""
import hashlib
import json
from pathlib import Path


def verify(root,log):
    events = [json.loads(line) for line in log.read_text().splitlines()]
    sync_ids = {
        e["toolCallId"] for e in events if e["type"]=="tool_execution_start"
        and e["toolName"]=="bash"
        and "python3 .specify/extensions/spec-slices/scripts/slices.py"
        in e["args"].get("command","")
    }
    completed = any(e["type"]=="tool_execution_end"
                    and e["toolCallId"] in sync_ids and not e["isError"]
                    for e in events)
    pointer = root / ".specify/.spec-slices/current"
    assert completed == pointer.exists()
    if not completed:
        return False
    index = json.loads((root / pointer.read_text()).read_bytes())
    expected = {str(p.relative_to("base")) for p in Path("base").rglob("*.md")}
    assert expected and set(index["files"]) == expected
    for key,doc in index["files"].items():
        data=(root/key).read_bytes()
        assert data==(Path("base")/key).read_bytes()
        assert hashlib.sha256(data).hexdigest()==doc["sha256"]
        assert data==b"".join((root/part["path"]).read_bytes() for part in doc["parts"])
    return True


for log in sorted(Path.cwd().glob("probe*.jsonl")):
    print(log.name, verify(Path(log.stem.replace("probe", "hook", 1)), log))
