"""Exercise physical Markdown indexes on disposable copies of the full corpus.

Run with python3 -B experiments/managed.py from the repository. No generation.
Each token total sums independently tokenized files, excluding chat framing.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / ".validation/live"
BASE = LIVE / "base"
CLI = ROOT / "extension/scripts/slices.py"
sys.dont_write_bytecode = True
sys.path.insert(0, str(CLI.parent))
from slices import discover

PROFILES = [(65536, 18432), (16384, 5500), (24576, 8192)]
USED = 5400
HEADER = re.compile(rb"^--- (.+?) \[(\d+):(\d+)\] ---\n")
OFFLINE = """
import runpy, sys
def deny(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Offline restore attempted network access")
sys.addaudithook(deny)
sys.argv = sys.argv[1:]
import os
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def check(value, message):
    if not value:
        raise ValueError(message)


def snapshot(folder):
    return {str(p.relative_to(folder)): p.read_bytes()
            for tree in ("specs", ".specify/memory")
            for p in sorted((folder / tree).rglob("*.md"))}


def hashes(files):
    return {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}


def trial(folder, original, window, reserve, measure):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("SPEC_SLICES_", "SPECIFY_"))}
    env.update(TMPDIR=str(folder), PWD=str(folder), PYTHONDONTWRITEBYTECODE="1")
    for name, data in original.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def call(*args, offline=False):
        command = [sys.executable, "-B"]
        if offline:
            command.extend(["-c", OFFLINE])
        command.extend([str(CLI), "--quiet", *args])
        return subprocess.check_output(command, cwd=folder, env=env, timeout=300)

    def review():
        return json.loads(call("--review", "--window", str(window),
                               "--used", str(USED), "--reserve", str(reserve)))

    menu = review()
    check(menu["window"] == window, "Window mismatch")
    check(set(menu["files"]) == set(original), "Incomplete review")
    ref = ["--review-id", menu["review_id"]]
    managed = snapshot(folder)
    per_file = {}
    expected_parts = set()
    for name, data in original.items():
        first, last = menu["files"][name]
        count = last - first + 1
        dest = Path(name)
        per_file[name] = dict(pages=count, original=measure(data), entry=measure(managed[name]))
        if count == 1:
            check(managed[name] == data, f"Single page modified: {name}")
            continue
        index = managed[name].decode()
        pieces = []
        for ordinal in range(1, count + 1):
            relative = Path("slices") / dest.stem / f"{ordinal:03d}.md"
            check(f"]({relative})" in index or f"](./{relative})" in index,
                  f"Missing relative link: {relative}")
            key = str(dest.parent / relative)
            expected_parts.add(key)
            pieces.append(managed[key])
        check(b"".join(pieces) == data, f"Physical reconstruction failed: {name}")
    check(set(managed) == set(original) | expected_parts, "Unexpected Markdown files")

    status = json.loads(call("--status", *ref))
    numbers = list(range(1, menu["pages"] + 1))
    check(status["remaining"] == numbers and not status["emitted"], "Unexpected initial status")
    hits = {term: json.loads(call("--map", term, *ref))["pages"]
            for term in ("T036", "T037", "FR-011")}
    recovered = {name: bytearray() for name in original}
    pages = {}
    for number in numbers:
        raw = call("--page", str(number), *ref)
        header = HEADER.match(raw)
        check(header, f"Missing page header: {number}")
        name = header[1].decode()
        start, end = int(header[2]), int(header[3])
        body = raw[header.end():]
        check(start == len(recovered[name]) and body == original[name][start:end],
              f"Invalid page: {number}")
        recovered[name].extend(body)
        pages[number] = body
    check(hashes(recovered) == hashes(original), "Page reconstruction failed")
    for term, matches in hits.items():
        check(matches and all(term.encode() in pages[n] for n in matches),
              f"Invalid mapping: {term}")
    status = json.loads(call("--status", *ref))
    check(status["emitted"] == numbers and not status["remaining"], "Incomplete delivery")
    again = review()
    check(again["files"] == menu["files"] and again["pages"] == menu["pages"],
          "Changed source ranges on second review")
    check(snapshot(folder) == managed, "Second review changed existing indexes or parts")
    call("--restore", offline=True)
    check(hashes(snapshot(folder)) == hashes(original), "Offline restore failed")
    split = [item for item in per_file.values() if item["pages"] > 1]
    return dict(window=window, used=USED, reserve=reserve, model=menu["model"],
                pages=len(numbers), files=len(original), split=len(split),
                parts=len(expected_parts), bytes=sum(map(len, original.values())),
                original_tokens=sum(f["original"] for f in per_file.values()),
                entry_tokens=sum(f["entry"] for f in per_file.values()),
                replaced_tokens=sum(f["original"] for f in split),
                index_tokens=sum(f["entry"] for f in split),
                hits=hits, verified=True, per_file=per_file)


def main():
    original = snapshot(BASE)
    check(len(original) == 10, "Expected ten Markdown sources")
    url, (model, capacity, measure) = discover(None, None)
    for window, reserve in PROFILES:
        with tempfile.TemporaryDirectory(dir=LIVE, prefix="managed-") as work:
            result = trial(Path(work), original, window, reserve, measure)
            check(result["model"] == model and discover(None, model)[:1] == (url,),
                  "Model or endpoint changed")
            check(hashes(snapshot(BASE)) == hashes(original), "Fixture changed")
            print(json.dumps(dict(endpoint=url, capacity=capacity, **result)), flush=True)


if __name__ == "__main__":
    main()
