"""Run from the test workspace, with SPEC_SLICES_URL set."""
from collections import Counter
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(".specify/extensions/spec-slices/scripts").resolve()))
import slices

counts = Counter()


def audit(event, args):
    if event != "urllib.Request":
        return
    url, _, _, method = args
    key = method + " " + urlsplit(url).path
    if key not in {"GET /props", "GET /v1/models", "POST /tokenize"}:
        raise RuntimeError("Unexpected request")
    counts[key] += 1


sys.addaudithook(audit)
for limit, used, reserve in [(None, None, None), (8192, None, None), (None, 46000, 18432)]:
    counts.clear()
    url = os.environ["SPEC_SLICES_URL"]
    model, window, count = slices.endpoint(url)
    def validate():
        global final
        final = slices.endpoint(url)[:2]
        if final != (model, window):
            raise RuntimeError("Configuration changed")
    out = slices.generate(model, min(window, limit or window), count, used, reserve,
                          validate=validate)
    data = json.loads(Path(out["manifest"]).read_text())
    parts = [p for doc in data["files"].values() for p in doc["parts"]]
    for source, doc in data["files"].items():
        if b"".join(Path(p["path"]).read_bytes() for p in doc["parts"]) != Path(source).read_bytes():
            raise RuntimeError("Mismatch")
    print(json.dumps(dict(start=[model, window], end=final, effective=out["window"],
                          used=used, reserve=data["reserve"], files=out["files"],
                          cap=out["cap"], parts=len(parts), maximum=max(p["tokens"] for p in parts),
                          oversized=sum(p["oversized"] for p in parts), http=counts,
                          reconstruction="ok")))
