"""Experimental router. Select intact ranges according to declared evidence needs."""
from pathlib import Path
import sys
import json
import os

folder = Path.cwd()
from synthetic import CLI, ORIGINAL, QUERIES
sys.path.insert(0, str(CLI.parent))
from slices import generate, split

os.chdir("slices")
model, window, count = "synthetic", 65536, len
keys=json.loads((folder/"keys.json").read_text())
assert keys == QUERIES
assert all(Path(name).read_bytes() == raw for name, raw in ORIGINAL.items())
for size in [24576,16384]:
    reserve=8192 if size==24576 else 5500
    assert size<=window
    # Leave space for the analysis prompt, system text, chat framing and reply.
    allowance=size-reserve-5400
    result=generate(model,size,count,used=5400,reserve=reserve)
    manifest=json.loads(Path(result["manifest"]).read_text())
    sizes={}
    def measure(raw):
        if raw not in sizes:
            sizes[raw]=count(raw)
        return sizes[raw]
    for divisor in [1,2,4,8,16,32]:
        cap=result["cap"]//divisor
        pieces=[]
        hits=set()
        for name,file in manifest["files"].items():
            rules=keys[Path(name).name]
            for part in file["parts"]:
                raw=Path(part["path"]).read_bytes()
                spans=[(0,len(raw))] if divisor==1 else split(raw,cap,measure)
                for a,b in spans:
                    block=raw[a:b]
                    found=[(name,x) for x in rules if x in block.decode()]
                    if found:
                        hits.update(found)
                        start=part["start"]+a
                        pieces.append((name,start,block))
        assert len(hits)==sum(map(len,keys.values())), (hits,keys)
        text=""
        last=None
        for name,start,block in sorted(pieces):
            if last!=(name,start):
                text+=f"\n--- {name} @{start}\n"
            text+=block.decode()
            last=(name,start+len(block))
        cost=measure(text.encode())
        print(size,allowance,cap,len(pieces),cost,flush=True)
        if cost<=allowance:
            (folder/f"selected-{size}.json").write_text(json.dumps([text]))
            break
