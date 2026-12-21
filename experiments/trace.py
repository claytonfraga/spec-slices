"""Inspect chronological Pi RPC events. Retain truncated responses in the audit."""
from pathlib import Path
import json

for path in sorted(Path.cwd().glob("*-[0-9]*.jsonl")):
    print(path.name)
    n = 0
    for line in path.read_text().splitlines():
        event = json.loads(line)
        if event["type"] == "compaction_end":
            result = event.get("result") or {}
            print("summary", result.get("tokensBefore"), event.get("aborted"),
                  event.get("willRetry"), (result.get("usage") or {}).get("output"))
        if event["type"] != "message_end":
            continue
        m = event["message"]
        if m.get("role") != "assistant":
            continue
        n += 1
        text = "".join(c.get("text","") for c in m["content"] if c.get("type")=="text")
        usage = m["usage"]
        print(n, m["stopReason"], usage["totalTokens"], usage["output"],len(text))
        if text.strip() != "OK":
            path.with_suffix(f".{n}.out").write_text(text)
