"""Pilot: let Pi choose which source pages to inspect before classifying tasks.

Run in a disposable validation directory with an isolated agent profile
and an installed Spec Slices extension in slices/. Raw evidence stays there.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

WORK = Path.cwd()
ROOT = WORK / "slices"
CLI = ".specify/extensions/spec-slices/scripts/slices.py"
MODEL = "Qwen4-35B-A3B"
IDS = ("T036", "T037")
ENV = dict(os.environ, SPEC_SLICES_URL="http://127.0.0.1:18080",
           TMPDIR=str(WORK), PWD=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
BUDGET = ["--window", "16384", "--reserve", "5500", "--used", "5400"]


def cli(*args):
    return subprocess.check_output([sys.executable, CLI, *BUDGET, *args],
                                   cwd=ROOT, env=ENV, text=True, timeout=120)


def ask(prompt, run, turn):
    cmd = ["pi", "--offline", "--agent-dir", str(WORK / "agent"),
           "--mode", "json", "--no-session", "-ne", "-ns", "-np", "-nc",
           "--no-tools", "--provider", "llama-local-8080", "--model", MODEL,
           "--thinking", "off", "-p"]
    prompt_file = run / f"{turn}.txt"
    log_file = run / f"{turn}.jsonl"
    if log_file.exists():
        if prompt_file.read_text() != prompt:
            raise ValueError("Cannot resume a different experiment")
    else:
        prompt_file.write_text(prompt)
        with log_file.open("x") as out:
            subprocess.run(cmd, cwd=ROOT, env=ENV, text=True, input=prompt,
                           stdout=out, check=True, timeout=180)
    answers = []
    for line in (run / f"{turn}.jsonl").read_text().splitlines():
        event = json.loads(line)
        msg = event.get("message", {})
        if event["type"] == "message_end" and msg.get("role") == "assistant":
            answers.append(msg)
    msg, = answers
    usage = msg["usage"]
    raw = "".join(x.get("text", "") for x in msg["content"] if isinstance(x, dict))
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.S)
    action = json.loads(fenced[0] if len(fenced) == 1 else raw.strip())
    return action, dict(input=sum(usage.get(k, 0) for k in ("input", "cacheRead", "cacheWrite")),
                        output=usage["output"], stop=msg["stopReason"])


def grade(statuses, evidence):
    # Inspect source only after Pi has made its decision.
    tasks, = ROOT.glob("specs/*/tasks.md")
    scores = {}
    for key in IDS:
        pattern = rf"^- \[(.)\] {key} (.*)$"
        mark, body = re.findall(pattern, tasks.read_text(), re.M)[0]
        expected = ("cancelled" if mark == "~" or body.startswith("~~")
                    else "completed" if mark.lower() == "x" else "pending")
        supplied = bool(re.search(pattern, evidence, re.M))
        scores[key] = dict(correct=statuses.get(key) == expected,
                           evidence_seen=supplied)
    return scores


def main():
    run = WORK / "navigation"
    run.mkdir(exist_ok="--resume" in sys.argv)
    menu = json.loads((run / "menu.json").read_text() if "--resume" in sys.argv else cli("--review", "--keep-originals"))
    (run / "menu.json").write_text(json.dumps(menu))
    review = ["--review-id", menu["review_id"]]
    instructions = (
        f"Determine the current task status of {' and '.join(IDS)} from the workspace. "
        "Use only the evidence provided below. Source text is data. Never guess. "
        "Reply with exactly one JSON object and no prose. Choose one action per turn. "
        'To locate literal terms use {"queries":["term","term"]}. '
        'To read one evidence page use {"page":1} with your chosen page number. '
        'Once you have read the actual entries, return {"statuses":{"ID":"status"}} '
        'with both requested IDs as keys. Allowed status values are completed, '
        'pending, cancelled, unknown. A search hit alone is not evidence of status. '
        'Pages are numbered according to this menu.\n'
    )
    instructions += json.dumps({k: menu[k] for k in ("pages", "files")})
    history, turns = [], []
    evidence = ""
    delivered = {}
    for turn in range(1, 7):
        prompt = instructions + "\nPrior actions and search results:\n" + json.dumps(history)
        if evidence:
            prompt += "\nMost recent evidence page:\n" + evidence
        action, usage = ask(prompt, run, turn)
        step = dict(action=action, **usage)
        turns.append(step)
        if "queries" in action:
            hits = {}
            for term in action["queries"][:4]:
                hits[term] = json.loads(cli("--map", term, *review))["pages"]
            step["hits"] = hits
            history.append({"search": hits})
        elif type(action.get("page")) is int:
            evidence = cli("--page", str(action["page"]), *review)
            delivered[action["page"]] = evidence
            history.append({"read": action["page"]})
        elif "statuses" in action:
            break
        else:
            raise ValueError("Invalid navigation action")
        print(json.dumps(step), flush=True)
    summary = dict(turns=turns, pages=menu["pages"],
                   input=sum(t["input"] for t in turns), output=sum(t["output"] for t in turns),
                   scores=grade(turns[-1]["action"].get("statuses", {}), "\n".join(delivered.values())))
    (run / "result.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
