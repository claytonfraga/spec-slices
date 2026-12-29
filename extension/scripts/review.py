"""Feature-scoped navigation. The caller decides which evidence matters."""
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile

ROOT = Path(".specify/.spec-slices")


def scope(name):
    name = name or os.getenv("SPECIFY_FEATURE_DIRECTORY") or os.getenv("SPECIFY_FEATURE")
    if name and Path(name).is_absolute():
        name = str(Path(name).relative_to(Path.cwd()))
    config = Path(".specify/feature.json")
    if not name and config.is_file():
        name = json.loads(config.read_bytes()).get("feature_directory")
    if name:
        if name.startswith("specs/"):
            name = name[6:]
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError("Invalid feature")
        folder = Path("specs") / name
        if not folder.is_dir() or folder.resolve() != Path.cwd() / folder:
            raise ValueError("Unknown or unsafe feature")
        return folder
    folders = [p for p in Path("specs").glob("*") if p.is_dir() and not p.is_symlink()]
    if len(folders) > 1:
        raise ValueError("Choose --feature NAME")
    return folders[0] if folders else None


def label(page):
    return "--- {source} [{start}:{end}] ---\n".format(**page).encode()


def matches(key, pages, originals):
    if not key.strip() or len(key.splitlines()) != 1 or key.endswith(("\r", "\n")):
        raise ValueError("Expected a single-line literal")
    literal = re.escape(key.encode())
    if re.fullmatch(r"[A-Za-z][\w-]*\d+", key):
        literal = rb"(?<![\w-])" + literal + rb"(?![\w-])"
    hits = set()
    for name, raw in originals.items():
        for match in re.finditer(literal, raw):
            hits.update(i for i, p in enumerate(pages, 1) if p["source"] == name
                        and p["start"] < match.end() and p["end"] > match.start())
    return sorted(hits)


def run(args, server, count, validate, api, progress):
    model, capacity = server
    if ROOT.resolve() != Path.cwd() / ROOT:
        raise ValueError("Unsafe cache")
    if args.review:
        folder = scope(args.feature)
        state = {}
    else:
        rid = args.review_id
        if not re.fullmatch("[a-f0-9]{64}", rid):
            raise ValueError("Invalid review ID")
        path = ROOT / (rid + ".review")
        if path.is_symlink() or api.digest(data := path.read_bytes()) != rid:
            raise ValueError("Damaged review")
        state = json.loads(data)
        if state["server"] != list(server):
            raise ValueError("Model or window changed")
        folder = scope(state["feature"])
    if state.get("mode") == "fixed" and args.limit is None:
        args.policy = dict(args.policy, mode="fixed", limit=state["limit"])
    resolved = api.budget.report(args, capacity, progress, state)
    window, reserve = resolved["effective_ctx"], resolved["reserve_budget"]
    used, limit = resolved["used_tokens"], resolved["slice_budget"]
    available = resolved["available_ctx"]

    balance = "unknown" if available is None else f"{available:,} tokens"
    progress(f"Context | Window {window:,} | Available {balance} | Page limit {limit:,}")

    def inputs():
        return [p for p in api.sources() if folder in p.parents or p.parts[0] == ".specify"]

    if args.review:
        if not inputs():
            raise ValueError("No Markdown sources")
        overhead = max(count(label(dict(source=p, start=len(api.layout.read(p)), end=len(api.layout.read(p)))))
                       for p in inputs())
        result = api.generate(model, window, count, used, reserve, validate=validate,
                              inputs=inputs, percent=resolved["mode"] == "percent", task_pages=args.task_pages, ceiling=max(1, limit - overhead), progress=progress)
        files = json.loads(Path(result["manifest"]).read_bytes())["files"]
        progress("Checking page sizes and source integrity...")
        pages, ranges = [], {}
        for name, entry in files.items():
            first = len(pages) + 1
            for part in entry["parts"]:
                page = dict(source=name, **part)
                if count(label(page) + Path(part["path"]).read_bytes()) > limit:
                    raise ValueError(f"Block exceeds budget in {name} at byte {part['start']}")
                pages.append(page)
            ranges[name] = [first, len(pages)] if entry["parts"] else []
        state = dict(server=server, mode=resolved["mode"], feature=folder.name if folder else None,
                     window=window, reserve=reserve, used=used, limit=limit,
                     hashes={k: v["sha256"] for k, v in files.items()},
                     pages=pages, session=secrets.token_hex(16))
        data = json.dumps(state, sort_keys=True).encode()
        rid = api.digest(data)
    pages = state["pages"]
    originals = {str(p): api.layout.read(p) for p in inputs()}
    if {k: api.digest(v) for k, v in originals.items()} != state["hashes"]:
        raise ValueError("Stale sources. Refresh the review.")
    if args.review:
        response = dict(review_id=rid, model=model, window=window, available=available,
                        limit=limit, files=ranges, pages=len(pages))
        if args.focus is not None:
            response["highlights"] = matches(args.focus, pages, originals)
    elif args.map is not None:
        response = dict(pages=matches(args.map, pages, originals))
    elif args.status:
        emitted, remaining = [], []
        for i in range(1, len(pages) + 1):
            target = emitted if (ROOT / f"{rid}.{i}.sent").is_file() else remaining
            target.append(i)
        response = dict(emitted=emitted, remaining=remaining)
    else:
        if not 1 <= args.page <= len(pages):
            raise ValueError("Invalid page")
        page = pages[args.page - 1]
        obj = Path(page["path"])
        if obj.resolve() != Path.cwd() / obj or api.digest(raw := obj.read_bytes()) != page["sha256"]:
            raise ValueError("Damaged object")
        if raw != originals[page["source"]][page["start"]:page["end"]]:
            raise ValueError("Invalid source range")
        response = label(page) + raw
    if isinstance(response, dict) and resolved["mode"] == "percent":
        response["budget"] = resolved
    output = response if isinstance(response, bytes) else json.dumps(response).encode() + b"\n"
    if count(output) > (limit if args.page is not None else window - reserve - (used or 0)):
        raise ValueError("Response exceeds budget")
    validate()
    if {str(p): api.digest(api.layout.read(p)) for p in inputs()} != state["hashes"]:
        raise ValueError("Inputs changed, retry")
    if args.review:
        if not args.keep_originals:
            if folder and (folder / "tasks.md").is_file():
                api.task_order.check(folder / "tasks.md")
            api.layout.publish(files, originals, progress)
        with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as temp:
            temp.write(data)
        os.replace(temp.name, ROOT / (rid + ".review"))
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(output)
    else:
        sys.stdout.write(output.decode())
    sys.stdout.flush()
    if args.page is not None:
        with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as marker:
            pass
        os.replace(marker.name, ROOT / f"{rid}.{args.page}.sent")

    if args.review:
        progress.done(f"Files: {len(ranges)} | Pages: {len(pages)} | Review ID: {rid}",
                      "Use --map KEY --review-id ID to locate references.")
    elif args.map is not None:
        hits = response["pages"]
        progress.done(f"Matching pages: {len(hits)}",
                      "Use --page N --review-id ID to read a match." if hits
                      else "Try another literal or inspect the file ranges.")
    elif args.status:
        progress.done(f"Emitted: {len(emitted)} | Remaining: {len(remaining)}")
    else:
        progress.done(f"Emitted page {args.page}/{len(pages)} | {page['source']}",
                      "Use --status --review-id ID to check delivery.")
