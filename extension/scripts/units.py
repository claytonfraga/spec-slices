"""Bounded work orders derived from complete top-level Markdown task items."""
import json
from pathlib import Path
import re
import sys

TASK = re.compile(rb"^[-+*][ \t]+\[([ xX~])\][ \t]+(?:\*\*)?(T[0-9]+[A-Za-z]*(?:-[A-Za-z0-9]+)*)(?=[ \t\r\n*:]|$)")


if __package__:
    from . import profiles
else:
    import profiles


def items(raw, parser, path=None):
    reader = profiles.reader(path) if path else None
    if reader:
        yield from reader.items(raw, parser)
        return
    offsets = [0] + [m.end() for m in re.finditer(rb"\r\n?|\n", raw)]
    if offsets[-1] != len(raw):
        offsets.append(len(raw))
    for token in parser.parse(raw.decode()):
        if token.type == "list_item_open" and token.level == 1:
            start, end = (offsets[i] for i in token.map)
            match = TASK.match(raw[start:end])
            if match:
                yield match[2].decode(), match[1].decode(), start, end


def ranges(raw, parser, path=None):
    # Force boundaries on both sides of each open item, leaving nested content intact.
    ends = {0, len(raw)}
    for _, status, start, end in items(raw, parser, path):
        if status == " ":
            ends.update((start, end))
    points = sorted(ends)
    return zip(points, points[1:])


def scenarios(folder, task):
    """Derive one check per tagged scenario for a story's acceptance task."""
    story = re.search(r"\[(US\d+)\]", task)
    if not story or not re.search(r"\b(?:E2E|BDD)\b", task, re.I):
        return []
    name = story[1]
    steps = []
    for source in sorted(folder.rglob("*.feature")):
        if not source.is_file() or source.resolve() != Path.cwd() / source:
            continue
        tag = None
        for line in source.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("@"):
                found = re.search(rf"@({name}(?:-[\w-]+)?)(?=\s|$)", line)
                if found:
                    tag = found[1]
            elif re.match(r"^\s*(?:Cenário|Scenario|Esquema do Cenário|Scenario Outline):", line):
                if tag:
                    check = f"Verify all expectations in {source} @{tag}."
                    if Path("acceptance/README.md").is_file():
                        check += (" Reuse acceptance/steps. Run npm --prefix acceptance run check"
                                  f" then npm --prefix acceptance test -- --grep '@{tag}(?![\\w-])'.")
                    steps.append([f"{tag} {line.strip()}", check])
                tag = None
            elif line.strip() and not line.lstrip().startswith("#"):
                tag = None
    if steps:
        steps.append([f"Full acceptance for {name}", "Run the complete suite and check every required artifact."])
    return steps


def resume(packet, steps, args, layout):
    """Advance only at the caller's explicit request. Never close a task here."""
    task = packet["task"]
    completed = 0
    if args.after:
        match = re.fullmatch(rf"{re.escape(task)}\.([1-9][0-9]*)", args.after)
        if not match or int(match[1]) > len(steps):
            raise ValueError("Expected a unit of the first open task")
        completed = int(match[1])
        proof = Path(args.evidence)
        if proof.is_absolute() or ".." in proof.parts:
            raise ValueError("Evidence must be a project-relative file")
        layout.safe(proof)
        if not proof.is_file() or not proof.stat().st_size:
            raise ValueError("Missing or empty evidence")
        packet.update(after=args.after, evidence=str(proof))
    if not steps:
        packet["units"] = {}
    elif completed == len(steps):
        packet.update(units=len(steps), review_parent=True)
    else:
        action, check = steps[completed]
        packet.update(unit=f"{task}.{completed+1}", action=action, check=check, units=len(steps))


def select(args, api, review):
    folder = review.scope(args.feature)
    if folder is None:
        raise ValueError("No feature")
    path = folder / "tasks.md"
    raw = api.layout.read(path)
    records = list(items(raw, api.MarkdownIt("commonmark").enable("table"), path))
    order = api.task_order.check(path, raw, records)
    key, dot, number = args.task.partition(".")
    first_open = key == "next" or args.task == "resume"
    selected = [item for item in records if (item[1] == " " if first_open else item[0] == key)]
    if not selected or (not first_open and len(selected) != 1):
        raise ValueError("Missing or ambiguous task")
    if order and first_open:
        selected = [r for r in selected if r[0] == order["next"]]
    task, status, start, end = selected[0]
    if sum(row[0] == task for row in records) != 1:
        raise ValueError("Duplicate task ID")
    parts = api.layout.parts(path)
    sources, offset = [], 0
    for i, part in enumerate(parts or [raw], 1):
        if offset < end and offset + len(part) > start:
            sources.append(str(api.layout.directory(path)/f"{i:03}.md" if parts else path))
        offset += len(part)
    file = folder/"task-units.json"
    if file.is_symlink():
        raise ValueError("Unsafe unit definitions")
    definitions = json.loads(file.read_bytes()) if file.exists() else {}
    if not isinstance(definitions, dict):
        raise ValueError("Expected a mapping from task IDs to units")
    steps = definitions[task] if task in definitions else scenarios(folder, raw[start:end].decode())
    if not isinstance(steps, list) or any(not isinstance(step, list) or len(step) != 2 or
            any(not isinstance(x, str) or not x.strip() for x in step) for step in steps):
        raise ValueError("Expected [action, check] pairs")
    packet = dict(task=task, status=status, sources=sources, original=raw[start:end].decode(),
                  requirements_policy={"acceptance_automation": getattr(args, "acceptance_automation", "required"),
                                       "guidance": str(Path(__file__).resolve().parents[1] / "guidance" / "requirements.md")})
    reader = profiles.reader(path)
    if reader:
        packet[reader.NAME] = reader.context(packet["original"], raw)
    return folder, raw, packet, steps


def emit(args, api, review, count, resolved, validate):
    selected = select(args, api, review)
    _, _, original, steps = selected
    packet = dict(original)
    task = packet["task"]
    _, dot, number = args.task.partition(".")
    if args.task == "resume":
        resume(packet, steps, args, api.layout)
    elif dot:
        if not number.isdecimal() or not 1 <= int(number) <= len(steps):
            raise ValueError("Invalid unit number")
        action, check = steps[int(number)-1]
        packet.update(unit=f"{task}.{number}", action=action, check=check, units=len(steps))
    else:
        packet["units"] = {f"{task}.{i}": action for i, (action, _) in enumerate(steps, 1)}
    limit = resolved["slice_budget"]
    if resolved["mode"] == "percent":
        packet["budget"] = resolved
    output = json.dumps(packet, ensure_ascii=False) + "\n"
    if count(output.encode()) > limit:
        raise ValueError("Task exceeds budget. Select a single unit or adjust --limit")
    validate()
    if select(args, api, review) != selected:
        raise ValueError("Task changed, retry")
    if args.after:
        if __package__:
            from . import verification
        else:
            import verification
        result = verification.automatic(args, api, review, selected)
        if result is not None:
            if result["status"] != "passed":
                print(json.dumps(result, ensure_ascii=False))
                raise SystemExit(1)
            # Keep the work order's context budget intact. The complete receipt
            # is available independently of the stdout packet.
            print("Spec Slices | Verification passed | " + result["report"], file=sys.stderr)
    print(output, end="")
