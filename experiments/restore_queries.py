"""Recover literal queries locally from a pinned corpus without publishing its text."""
from pathlib import Path
import hashlib
import json

mapping=json.loads(Path(__file__).with_name("query-offsets.json").read_text())
keys={}
for file, meta in mapping.items():
    raw=(Path("base") / file).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=meta["sha256"]:
        raise ValueError(f"Unexpected source revision: {file}")
    keys[Path(file).name]=[raw[start:end].decode() for start,end in meta["ranges"]]
with open("keys.json","x") as stream:
    json.dump(keys,stream)
