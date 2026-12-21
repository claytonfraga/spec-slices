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
    # Probe 3 reused the empty workspace from probe 2 after the failed run.
    if log.name == "probe2.jsonl":
        assert not completed
        return False
    assert completed == pointer.exists()
    if not completed:
        return False
    index = json.loads((root / pointer.read_text()).read_bytes())
    assert len(index["files"])==10
    for key,doc in index["files"].items():
        data=(root/key).read_bytes()
        assert data==(Path("base")/key).read_bytes()
        assert hashlib.sha256(data).hexdigest()==doc["sha256"]
        assert data==b"".join((root/part["path"]).read_bytes() for part in doc["parts"])
    return True


for number in range(1,13):
    suffix="" if number==1 else str(number)
    print(number,verify(Path("hook"+("2" if number==3 else suffix)),Path("probe"+suffix+".jsonl")))
