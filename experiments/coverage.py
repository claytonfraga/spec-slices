"""Run from .validation/live. Measure evidence coverage, not generated answers."""
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


ROOT = Path.cwd()
WORKSPACE = ROOT / "slices"
CLI = WORKSPACE / ".specify/extensions/spec-slices/scripts/slices.py"
USED = 5400
PROFILES = ((16384, 5500), (24576, 8192))
HEADER = re.compile(rb"^--- (.+?\.md) (?:@(\d+)|\[(\d+):(\d+)\] ---)\n", re.M)
DEFINITION = re.compile(rb"^- \*\*((?:FR|RNF|SC)-\d+)\*\*:")
TASK = re.compile(rb"^- \[(.)\] (T\d+) (.*)$")
CANCELLED = {"T002", "T036", "T037", "T038"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sources(folder):
    return {str(p.relative_to(folder)): p.read_bytes()
            for tree in ("specs", ".specify/memory")
            for p in sorted((folder / tree).rglob("*.md"))}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected tokenizer redirect")


def tokenizer(url):
    location = urlsplit(url)
    require(location.scheme == "http" and location.hostname in {"localhost", "127.0.0.1", "::1"}
            and not location.query and not location.fragment, "Expected a local server")
    client = build_opener(ProxyHandler({}), NoRedirect())

    def measure(data):
        body = json.dumps({"content": data.decode(), "add_special": False}).encode()
        req = Request(url.rstrip("/") + "/tokenize", body, {"Content-Type": "application/json"})
        with client.open(req, timeout=60) as response:
            ids = json.load(response)["tokens"]
        require(isinstance(ids, list) and ids and all(type(i) is int for i in ids),
                "Invalid token count")
        return len(ids)

    return measure


def review(window, reserve, limit):
    def run(*flags):
        return subprocess.check_output(
            [sys.executable, "-B", str(CLI), "--window", str(window), "--reserve",
             str(reserve), "--used", str(USED), "--limit", str(limit), *flags],
            cwd=WORKSPACE, env={**os.environ, "TMPDIR": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"})

    index = json.loads(run("--review", "--keep-originals"))
    pages = index["pages"]
    require(type(pages) is int and pages > 0, "Expected a nonempty review")
    return [run("--page", str(number), "--review-id", index["review_id"])
            for number in range(1, pages + 1)]


def inventory(original):
    declarations, tasks, cancelled = {}, {}, set()
    for path, data in original.items():
        for line in data.splitlines():
            definition = DEFINITION.match(line)
            task = TASK.match(line)
            if path.endswith("/spec.md") and definition:
                key = definition[1].decode()
                require(key not in declarations, "Duplicate declaration " + key)
                declarations[key] = (path, line)
            if path.endswith("/tasks.md") and task:
                key = task[2].decode()
                require(key not in tasks, "Duplicate task " + key)
                tasks[key] = (path, line)
                if task[1] == b"~" or task[3].startswith(b"~~"):
                    cancelled.add(key)
    counts = collections.Counter(key.split("-")[0] for key in declarations)
    require(counts == {"FR": 35, "RNF": 7, "SC": 7}, "Unexpected declaration inventory")
    require(len(tasks) == 50 and cancelled == CANCELLED, "Unexpected task inventory")
    return declarations, tasks


def examine(pages, original, measure, limit, complete):
    declarations, tasks = inventory(original)
    cursor = collections.Counter()
    seen, lines = set(), set()
    token_counts = []
    for page in pages:
        token_counts.append(measure(page))
        require(token_counts[-1] <= limit, "Labeled page exceeds token budget")
        headers = list(HEADER.finditer(page))
        require(headers and not page[:headers[0].start()].strip(), "Missing source header")
        for i, header in enumerate(headers):
            path = header[1].decode()
            require(path in original, "Unexpected source " + path)
            seen.add(path)
            stop = headers[i + 1].start() if i + 1 < len(headers) else len(page)
            body = page[header.end():stop]
            if complete:
                require(header[2] is None, "Expected explicit byte range")
                start, end = int(header[3]), int(header[4])
                require(start == cursor[path] and start < end <= len(original[path]),
                        "Gap, overlap or invalid range in " + path)
                expected = original[path][start:end]
                require(body.startswith(expected) and not body[len(expected):].strip(),
                        "Source bytes changed in " + path)
                cursor[path] = end
                body = expected
            else:
                require(header[2] is not None, "Expected legacy offset")
                start = int(header[2])
                body = body.rstrip(b"\r\n")
                require(original[path][start:].startswith(body), "Legacy offset mismatch in " + path)
            lines.update((path, line) for line in body.splitlines() if line.strip())
    missing = sorted(key for key, item in declarations.items() if item not in lines)
    absent = sorted(key for key, item in tasks.items() if item not in lines)
    omitted = sorted(CANCELLED.intersection(absent))
    if complete:
        require(seen == set(original), "Incomplete file inventory")
        require(all(cursor[k] == len(v) for k, v in original.items()), "Incomplete byte coverage")
        require(not missing and not absent, "Declaration or task line split or missing")
    else:
        require({"T036", "T037"} <= set(omitted), "Legacy cancellation baseline changed")
    return dict(files=len(seen), declarations=len(declarations) - len(missing),
                tasks=len(tasks) - len(absent), missing_cancelled=omitted,
                pages=len(pages), page_tokens=token_counts, total_tokens=sum(token_counts),
                verified_bytes=sum(cursor.values()) if complete else None)


def main():
    require(ROOT.name == "live" and ROOT.parent.name == ".validation", "Run from .validation/live")
    original = sources(ROOT / "base")
    require(len(original) == 10 and sources(WORKSPACE) == original, "Source snapshots differ")
    measure = tokenizer(os.environ["SPEC_SLICES_URL"])
    for window, reserve in PROFILES:
        limit = window - reserve - USED
        old = json.loads((ROOT / f"selected-{window}.json").read_text())
        legacy = examine([text.encode() for text in old], original, measure, limit, False)
        full = examine(review(window, reserve, limit), original, measure, limit, True)
        require(sources(WORKSPACE) == original == sources(ROOT / "base"), "Sources changed")
        print(json.dumps(dict(window=window, reserve=reserve, used=USED, limit=limit,
                              legacy=legacy, review=full), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
