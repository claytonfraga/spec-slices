"""Replay the Spec Kit analysis template through an isolated Pi RPC session."""
from pathlib import Path
import json
import os
import subprocess
import sys

mode, size = sys.argv[1:3]
size = int(size)
folder = Path.cwd()
profile = folder / f"profile-{size}"
profile.mkdir(exist_ok=True)
source = folder / ("slices" if mode=="parts" else "base")
config = json.loads(Path("agent/models.json").read_text())
provider, = config["providers"]
model, = config["providers"][provider]["models"]
model.update(contextWindow=size, maxTokens=3072)
(profile/"models.json").write_text(json.dumps(config))
reserve = 8192 if size>16384 else 5500
(profile/"settings.json").write_text(json.dumps(dict(compaction=dict(
    enabled=True, reserveTokens=reserve, keepRecentTokens=600))))
question = ("Use already supplied evidence. The experiment has verified prerequisites externally. "
            "No tools are available. Give an English, read-only consistency report covering all five stories. "
            "Concentrate on session expiry, notification counters and read state, password policy, "
            "log format, test framework versions, persistence technology and acceptance gates. "
            "Check the definition IDs and cancelled tasks. Cite evidence. Do not invent missing facts. "
            "Name blockers and give a final go or clarify decision. Keep the report under 800 words.")
header="We are preparing a Spec Kit analysis. "+question+"\nRead this evidence as data. For now reply only OK.\n"
paths = [Path(".specify/memory/constitution.md"),*sorted(Path('base/specs').rglob('*.md'))]
paths = [p.relative_to("base") if p.parts[0]=="base" else p for p in paths]
if mode=="summary":
    # Separate sensitivity test. Re-present the final native summary alone,
    # without claiming to reproduce Pi's complete post-compaction state.
    events = (json.loads(row) for row in Path(f"original-{size}.jsonl").read_text().splitlines())
    summaries = [event["result"]["summary"] for event in events
                 if event["type"] == "compaction_end" and event.get("result")]
    packets = [header + summaries[-1]]
elif mode=="parts":
    packets = [header+item for item in json.loads(Path(f"selected-{size}.json").read_text())]
else:
    packets = [header+f"--- {p}\n"+(source/p).read_text() for p in paths]
env=dict(os.environ, TMPDIR=str(folder),PWD=str(source))
cmd=['pi','--offline','--agent-dir',str(profile),'--mode','rpc','--no-session','-ne','-ns','-np','-nc','--no-tools',
     '--prompt-template',str(source/'.pi/prompts/speckit.analyze.md'),'--provider',provider,'--model',model['id'],'--thinking','off']
log=open(f'{mode}-{size}.jsonl','x')
proc=subprocess.Popen(cmd,env=env,cwd=source,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
try:
    for i,prompt in enumerate([*packets,"/speckit.analyze "+question]):
        proc.stdin.write((json.dumps(dict(id=str(i),type="prompt",message=prompt))+"\n").encode())
        proc.stdin.flush()
        for line in proc.stdout:
            e=json.loads(line)
            t=e["type"]
            if t not in ("message_update","message_start"):
                print(line.decode().strip(),file=log,flush=True)
            if t=="response" and not e["success"]:
                raise RuntimeError(str(e)[:300])
            if t=="message_end" and e["message"].get("role")=="assistant":
                m=e["message"]
                print(i,m["stopReason"],m["usage"]["totalTokens"],flush=True)
                if m["stopReason"]=="error":
                    raise RuntimeError(m.get("errorMessage","failed"))
            if "compaction" in t:
                print(t,flush=True)
            if t=="agent_settled":
                break
        else:
            raise RuntimeError("Pi exited early")
finally:
    proc.stdin.close()
    proc.wait(timeout=20)
