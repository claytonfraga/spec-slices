"""Check physical indexes, repeated reviews and offline restoration on synthetic data."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from synthetic import CLI, ORIGINAL, environment

PROFILES = [(65536, 18432), (16384, 5500), (24576, 8192)]
USED = 5400
HEADER = re.compile(rb"^--- (.+?) \[(\d+):(\d+)\](?: prev:\d+)?(?: next:\d+)? ---\n")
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


def trial(folder, original, window, reserve, policy):
    env = environment()
    env.update(TMPDIR=str(folder), PWD=str(folder), PYTHONDONTWRITEBYTECODE="1")
    for name, data in original.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    (folder / ".specify/spec-slices.json").write_text(json.dumps({"budget": {"mode": policy}}))

    def call(*args, offline=False):
        command = [sys.executable, "-B"]
        if offline:
            command.extend(["-c", OFFLINE])
        command.extend([str(CLI), "--quiet", *args])
        return subprocess.check_output(command, cwd=folder, env=env, timeout=300)

    def review():
        return json.loads(call("--review", "--force-slices", "--window", str(window),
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
        per_file[name] = dict(pages=count, original=len(data), entry=len(managed[name]))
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
            block = managed[key]
            if block.startswith((b"[Prev](", b"[Next](")):
                links, _, block = block.partition(b"\n\n")
                expected = [f"[Prev]({ordinal - 1:03d}.md)<!--ss:p-->", f"[Next]({ordinal + 1:03d}.md)<!--ss:n-->"]
                check(links.decode() in [*expected, " ".join(expected)], f"Bad navigation links: {key}")
            pieces.append(block)
        check(b"".join(pieces) == data, f"Physical reconstruction failed: {name}")
    check(set(managed) == set(original) | expected_parts, "Unexpected Markdown files")

    status = json.loads(call("--status", *ref))
    numbers = list(range(1, menu["pages"] + 1))
    check(status["remaining"] == numbers and not status["emitted"], "Unexpected initial status")
    hits = {term: json.loads(call("--map", term, *ref))["pages"]
            for term in ("T105", "T106", "FR-001", "Record 050")}
    recovered = {name: bytearray() for name in original}
    pages, lengths = {}, {}
    for number in numbers:
        raw = call("--page", str(number), *ref)
        lengths[number] = len(raw)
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
    read = {n for numbers in hits.values() for n in numbers}
    return dict(policy=policy, limit=menu["limit"], read_bytes=sum(lengths[n] for n in read),
                window=window, used=USED, reserve=reserve, model=menu["model"],
                pages=len(numbers), files=len(original), split=len(split),
                parts=len(expected_parts), bytes=sum(map(len, original.values())),
                original_bytes=sum(f["original"] for f in per_file.values()),
                entry_bytes=sum(f["entry"] for f in per_file.values()),
                replaced_bytes=sum(f["original"] for f in split),
                index_bytes=sum(f["entry"] for f in split),
                hits=hits, verified=True, per_file=per_file)


def main():
    for window, reserve in PROFILES:
        for policy in ("fixed", "percent"):
            with tempfile.TemporaryDirectory(prefix="managed-") as work:
                result = trial(Path(work), ORIGINAL, window, reserve, policy)
                print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
