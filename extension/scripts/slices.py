"""Lossless Spec Kit slices. Run at the workspace root."""
import argparse
import subprocess
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import sys
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

# Published archives include pure Python dependencies with their licenses.
vendor = Path(__file__).resolve().parent / "vendor"
if vendor.is_dir():
    sys.path.insert(0, str(vendor))
from markdown_it import MarkdownIt

if __package__:
    from .console import Console
    from . import layout, harness, units, budget, facts, fit, profiles, elements, review
else:
    from console import Console
    import layout, harness, units, budget, facts, fit, profiles, elements, review


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Redirects disabled")


def endpoint(url, requested=None, *, pi_local=False):
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        if not pi_local or harness.local_url(url) != url:
            raise ValueError("Use a loopback llama-server URL")
    client = build_opener(ProxyHandler({}), LocalOnly())

    def call(route, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = Request(url.rstrip("/") + route, data, {"Content-Type": "application/json"})
        with client.open(req, timeout=15) as response:
            return json.load(response)

    models = [item["id"] for item in call("/v1/models")["data"]]
    if len(models) != 1 or requested and models != [requested]:
        raise ValueError("Ambiguous server or different model")
    props = call("/props")
    # llama-server exposes slot_n_ctx here, even with multiple slots.
    window = props["default_generation_settings"]["n_ctx"]
    slots = props.get("total_slots", 1)
    if type(window) is not int or window < 1 or type(slots) is not int or slots < 1:
        raise ValueError("Invalid server slot context")

    def count(raw):
        tokens = call("/tokenize", {"content": raw.decode(), "add_special": False})["tokens"]
        if not isinstance(tokens, list) or (raw and not tokens) or any(
            type(token) is not int or token < 0 for token in tokens
        ):
            raise ValueError("Invalid tokenizer response")
        return len(tokens)

    return models[0], window, count


def split(raw, cap, count):
    for start, end, _, _ in elements.plan(raw, lambda a, b, *_: count(raw[a:b]) <= cap):
        yield start, end


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    base = Path.cwd().resolve()
    for path in profiles.sources():
        if path.is_file() and path.resolve() == base / path and not layout.generated(path):
            yield path


def generate(model, window, count, used=None, reserve=None, query=None, validate=None, inputs=sources, ceiling=None, progress=None, task_pages=False, percent=False, page_label=None):
    if window <= 0 or used is not None and used < 0:
        raise ValueError("Invalid window or usage")
    reserve = reserve if reserve is not None else window // 3
    if not 0 <= reserve < window:
        raise ValueError("Invalid reserve")
    budget = None if used is None else max(0, window - used - reserve)
    cap = ceiling if (percent or page_label) and ceiling else max(1, (window - reserve) // 16)
    if budget and budget >= 128:
        cap = min(cap, budget)
    if ceiling is not None:
        cap = min(cap, ceiling)
    files = list(inputs())
    root = Path(".specify/.spec-slices")
    if root.resolve() != Path.cwd() / root:
        raise ValueError("Unsafe output directory")
    root.mkdir(parents=True, exist_ok=True)
    ignore = root / ".gitignore"
    if ignore.is_symlink():
        raise ValueError("Unsafe ignore file")
    if not ignore.exists():
        ignore.write_text("*\n")
    # Content-addressed objects avoid copying identical parts on each hook.
    out = root / "objects"
    out.mkdir(exist_ok=True)
    if out.is_symlink():
        raise ValueError("Unsafe object directory")
    manifest = dict(model=model, window=window, used=used, reserve=reserve,
                    available=budget, cap=cap, files={})
    matches = []
    page_number = 1
    for index, path in enumerate(files, 1):
        if progress:
            progress(f"Indexing {index}/{len(files)} | {path}")
        raw = layout.read(path)
        sizes = {}
        def measure(block):
            key = digest(block)
            if key not in sizes:
                sizes[key] = count(block)
            return sizes[key]
        parts = []
        forced = []
        if task_pages and path.name == "tasks.md":
            forced = [a for a, _ in units.ranges(raw, MarkdownIt("commonmark").enable("table"), path) if a]

        def fits(a, b, left, right):
            block = raw[a:b]
            if not page_label:
                return measure(block) <= cap
            page = dict(source=str(path), start=a, end=b, continued=left, continues=right)
            return (measure(page_label(page, page_number) + block) <= cap and
                    measure(layout.decorate(block, len(parts)+1, left, right)) <= cap)

        for start, end, left, right in elements.plan(raw, fits, forced, bool(page_label)):
            if page_label and not fits(start, end, left, right):
                raise ValueError(f"Block exceeds budget in {path} at byte {start}")
            block = raw[start:end]
            target = out / (digest(block) + ".md")
            if target.is_symlink():
                raise ValueError("Unsafe object")
            if not target.exists() or target.read_bytes() != block:
                with tempfile.NamedTemporaryFile(dir=out, delete=False) as temp:
                    temp.write(block)
                os.replace(temp.name, target)
            n = measure(block)
            entry = dict(path=str(target), start=start, end=end, tokens=n,
                         oversized=n > cap, sha256=digest(block))
            if left:
                entry["continued"] = True
            if right:
                entry["continues"] = True
            parts.append(entry)
            page_number += 1
            if query and query in block.decode():
                matches.append(dict(source=str(path), **entry))
        if b"".join(Path(p["path"]).read_bytes() for p in parts) != raw:
            raise ValueError(f"Round trip failed: {path}")
        manifest["files"][str(path)] = dict(sha256=digest(raw), parts=parts)
    if validate:
        validate()
    if {str(p): digest(layout.read(p)) for p in inputs()} != {
            k: v["sha256"] for k, v in manifest["files"].items()}:
        raise ValueError("Inputs changed, retry")
    payload = json.dumps(manifest, ensure_ascii=False, indent=2).encode()
    name = root / (digest(payload) + ".json")
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
        temp.write(payload)
    os.replace(temp.name, name)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
        temp.write(str(name).encode())
    os.replace(temp.name, root / "current")
    return dict(model=model, window=window, available=budget, cap=cap,
                manifest=str(name), files=len(manifest["files"]), matches=matches)


def select(result, count, limit, validate=None):
    """Return all matching blocks with source labels, or fail without output."""
    if not result["matches"]:
        raise ValueError("No matching slices")
    if result["available"] is not None:
        limit = min(limit, result["available"])
    if limit <= 0:
        raise ValueError("No available budget")
    index = Path(result["manifest"])
    payload = index.read_bytes()
    if digest(payload) != index.stem:
        raise ValueError("Damaged manifest")
    files = json.loads(payload)["files"]
    chunks = []
    for part in result["matches"]:
        source = part["source"]
        obj = Path(part["path"])
        data = obj.read_bytes()
        if obj.is_symlink() or digest(data) != part["sha256"]:
            raise ValueError("Damaged object")
        links = ""
        if part.get("continued"):
            links += f" prev:end={part['start']}"
        if part.get("continues"):
            links += f" next:start={part['end']}"
        chunks.append(f"--- {source} [{part['start']}:{part['end']}]{links} ---\n{data.decode()}")
    text = "\n".join(chunks)
    if count(text.encode()) > limit:
        raise ValueError("Selection exceeds budget. Narrow the query or start a fresh context.")
    if validate:
        validate()
    if {str(p): digest(layout.read(p)) for p in sources()} != {
            path: entry["sha256"] for path, entry in files.items()}:
        raise ValueError("Stale sources. Run synchronization again.")
    return text


def discover(url, requested):
    if not url:
        raise ValueError("A local tokenizer requires an explicit endpoint")
    return url, endpoint(url, requested)


def main():
    parser = argparse.ArgumentParser(
        description="Index Spec Kit documents and read exact source passages.",
        epilog="Use --assess to inspect document fit. If --review returns a review ID, use it to read pages.")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="hide progress on stderr but keep errors")
    parser.add_argument("--url",
                        help="standalone loopback llama-server URL when no session is active")
    parser.add_argument("--model", default=os.getenv("SPEC_SLICES_MODEL"),
                        help="require this model ID")
    parser.add_argument("--window", type=int, default=os.getenv("SPEC_SLICES_WINDOW"),
                        help="cap the effective context in tokens")
    parser.add_argument("--used", type=int, default=os.getenv("SPEC_SLICES_USED"),
                        help="current conversation usage in tokens, if known")
    parser.add_argument("--reserve", type=int, default=os.getenv("SPEC_SLICES_RESERVE"),
                        help="tokens reserved for other work")
    parser.add_argument("--find",
                        help="locate a literal across all sources")
    parser.add_argument("--read", type=int, metavar="MAX_TOKENS",
                        help="emit matching slices within the given limit")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--assess", action="store_true", help="assess the active specification without writing files")
    parser.add_argument("--force-slices", action="store_true", help="request a page menu even for a short document")
    actions.add_argument("--budget", action="store_true", help="show the resolved per-slot token budget")
    parser.add_argument("--explain", action="store_true", help="explain --budget")
    actions.add_argument("--task", help="Read a specific task or unit by exact ID")
    actions.add_argument("--facts", metavar="ID", help="Read declared links for one ID without selecting work")
    actions.add_argument("--check-plan", action="store_true", help="inspect the unit verification plan offline")
    actions.add_argument("--approve-checks", metavar="SHA256", help="approve the inspected verification plan locally")
    actions.add_argument("--verify-unit", metavar="UNIT", help="run configured checks for a task or unit offline")
    actions.add_argument("--gate-unit", metavar="UNIT", help="evaluate an opt-in typed verification gate offline")
    parser.add_argument("--receipt", metavar="ID", help="revalidate a local typed gate receipt without repeating checks")
    actions.add_argument("--restore", action="store_true", help="restore all indexed Markdown offline")
    parser.add_argument("--keep-originals", action="store_true", help="only build a review, without converting documents")
    actions.add_argument("--review", action="store_true",
                         help="index the active feature and show its page menu")
    actions.add_argument("--page", type=int,
                         help="emit one numbered page with its source label")
    actions.add_argument("--map",
                         help="locate a literal in a review")
    actions.add_argument("--status", action="store_true",
                         help="list emitted and remaining pages")
    parser.add_argument("--feature",
                        help="choose specs/NAME or .specs/features/NAME")
    parser.add_argument("--focus",
                        help="highlight a literal without filtering the menu")
    parser.add_argument("--limit", type=int,
                        help="set an upper bound on tokens per page")
    parser.add_argument("--review-id",
                        help="use the ID returned by --review")
    args = parser.parse_args()
    if any(value is not None and not value.strip() for value in (args.facts, args.task)):
        parser.error("Supply one task ID")
    if args.receipt is not None and args.gate_unit is None:
        parser.error("--receipt requires --gate-unit")
    if args.force_slices and not args.review:
        parser.error("--force-slices requires --review")
    with layout.workspace_lock(shared=bool(args.task or args.facts or args.budget or args.assess)):
        execute(args, parser)


def execute(args, parser):
    if args.facts:
        folder = review.scope(args.feature)
        if not folder:
            raise ValueError("Missing feature")
        print(json.dumps(facts.describe(folder / "tasks.md", args.facts)))
        return
    if args.check_plan or args.approve_checks is not None or args.verify_unit is not None or args.gate_unit is not None:
        if any(v is not None for v in (args.find, args.read, args.focus, args.review_id,
                                        args.limit)) or args.keep_originals:
            parser.error("Verification can select a feature, not review or context options")
        if __package__:
            from . import verification
        else:
            import verification
        result = (verification.evaluate_gate(args, sys.modules[__name__], review) if args.gate_unit is not None else
                  verification.manual(args, sys.modules[__name__], review))
        print(json.dumps(result, ensure_ascii=False))
        if args.gate_unit is not None:
            if __package__:
                from . import gate
            else:
                import gate
            code = gate.exit_code(result["status"])
            if code:
                raise SystemExit(code)
        if args.verify_unit is not None and result["status"] != "passed":
            raise SystemExit(1)
        return
    lookup = args.page is not None or args.map is not None or args.status
    if lookup != (args.review_id is not None):
        parser.error("Use --review-id with --page, --map or --status")
    if not args.review and ((args.feature is not None and not (args.task or args.assess)) or args.focus is not None):
        parser.error("--feature and --focus require --review")
    if (lookup or args.review or args.task or args.assess) and args.find is not None:
        parser.error("Use --map for reviews")
    if args.limit is not None and not (lookup or args.review or args.assess or args.task or args.budget):
        parser.error("--limit requires a review or task")
    if args.read is not None and not args.find:
        parser.error("--read requires --find")
    if args.find and len(args.find.splitlines()) != 1:
        parser.error("--find requires a single line")
    if args.keep_originals and not args.review:
        parser.error("--keep-originals requires --review")
    if args.restore and args.find is not None:
        parser.error("--restore cannot be combined with --find")
    progress = Console(args)
    if args.restore:
        restored = layout.restore(list(sources()), progress)
        print(json.dumps(dict(restored=restored)))
        progress.done(f"Documents restored: {restored}")
        return
    automatic = args.assess or (args.review and not args.force_slices)
    try:
        harness.apply(args)
    except harness.MissingContext as error:
        if not automatic:
            raise
        print(json.dumps(fit.unknown(str(error)), ensure_ascii=False))
        return
    pi_local = args.origin != "llama-server"
    if args.portable:
        model, window, count = args.model, args.capacity, args.count
    elif pi_local:
        url = args.url
        model, window, count = endpoint(url, args.model, pi_local=True)
    else:
        url, (model, window, count) = discover(args.url, args.model)
    initial = (model, window)
    if args.window is not None:
        window = min(window, args.window)
    progress(f"Model | {model} | Source {args.origin} | Context {initial[1]:,} tokens | Counter {args.tokenizer}")
    def validate():
        if args.refresh and args.refresh() != args.snapshot:
            raise ValueError("Host context changed. Retry with a fresh measurement")
        if args.portable:
            return
        new_model, new_window, _ = endpoint(url, model, pi_local=True) if pi_local else endpoint(url, model)
        if (new_model, new_window) != initial:
            raise ValueError("Model or window changed")
    if automatic:
        assessment = fit.assess(args, sys.modules[__name__], review, initial, count, validate)
        if args.assess or assessment["status"] != "slice" or not assessment["slice_budget"]:
            print(json.dumps(assessment, ensure_ascii=False))
            progress.done(assessment["message"])
            return
        args.assessment = assessment
    if lookup or args.review:
        return review.run(args, initial, count, validate, sys.modules[__name__], progress)
    if args.task:
        return units.emit(args, sys.modules[__name__], review, count, initial, validate, progress)
    resolved = budget.report(args, initial[1], progress)
    limit = resolved["slice_budget"]
    reserve = resolved["reserve_budget"]
    if args.budget:
        resolved.update(harness=args.origin, model=model, tokenizer=args.tokenizer)
        if args.explain:
            resolved["explanation"] = dict(policy=args.policy, explicit_reserve=args.reserve,
                usage_known=args.used is not None, strict_gap_tokens=1,
                slot_source=args.origin if args.portable else "/props.default_generation_settings.n_ctx")
        print(json.dumps(resolved))
        return
    ceiling = limit
    if args.read is not None:
        overhead = max((count(f"--- {p} [{n}:{n}] ---\n".encode())
                        for p in sources() for n in [len(layout.read(p))]), default=0)
        ceiling = max(1, min(limit, args.read) - overhead)
    result = generate(model, window, count, args.used, reserve, args.find, validate,
                      progress=progress, ceiling=ceiling, percent=resolved["mode"] == "percent")
    result["budget"] = resolved
    if args.read is None:
        print(json.dumps(result))
        if args.find:
            progress.done(f"Matching slices: {len(result['matches'])}",
                          "Use --find KEY --read MAX_TOKENS to read matching slices.")
        else:
            progress.done(f"Files indexed: {result['files']}", "Run --review to get a page menu.")
    else:
        if result["available"] is None:
            progress("Conversation usage unknown. Check available space before reading.")
        text = select(result, count, min(args.read, limit), validate)
        sys.stdout.write(text)
        progress.done(f"Matching slices emitted: {len(result['matches'])}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Spec Slices | Cancelled", file=sys.stderr)
        sys.exit(130)
    except URLError as error:
        sys.exit(f"Spec Slices | Error | {error}. Check llama-server and SPEC_SLICES_URL.")
    except (ValueError, KeyError, OSError) as error:
        sys.exit(f"Spec Slices | Error | {error}")
