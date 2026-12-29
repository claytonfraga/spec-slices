"""Read-only admission control for independent stories in task order."""
from graphlib import TopologicalSorter
import json
from pathlib import Path
import re

from markdown_it import MarkdownIt

if __package__:
    from . import layout, units, task_order
else:
    import layout, units, task_order


def _scope(name):
    """Compare literal repository paths, including on case-insensitive hosts."""
    path = Path(name)
    if (path.is_absolute() or not path.parts or ".." in path.parts
            or name.rstrip("/") != path.as_posix() or any(c in name for c in "\\:*?[]\x00")
            or any(part.casefold() == ".git" for part in path.parts)):
        raise ValueError(f"Unsafe story path: {name!r}")
    layout.safe(path)
    return Path(path.as_posix().casefold())


def _policy(config, tasks):
    if not isinstance(config, dict) or type(config.get("enabled")) is not bool:
        raise ValueError("Expected a boolean enabled flag")
    if set(config) - {"enabled", "max_workers", "stories"}:
        raise ValueError("Unknown scheduling option")
    if not config["enabled"]:
        return {}, 1
    limit = config.get("max_workers")
    if type(limit) is not int or limit < 1 or not isinstance(config.get("stories"), list):
        raise ValueError("Expected a positive max_workers and a list of stories")
    stories = {}
    owners = {}
    for row in config["stories"]:
        if not isinstance(row, dict) or set(row) != {"story", "tasks", "depends_on", "paths"}:
            raise ValueError("Expected story, tasks, depends_on and paths")
        key = row["story"]
        if not isinstance(key, str) or not re.fullmatch(r"[\w.-]+", key) or key in stories:
            raise ValueError("Missing or duplicate story ID")
        for field in ("tasks", "depends_on", "paths"):
            values = row[field]
            if (not isinstance(values, list) or (not values and field != "depends_on")
                    or any(not isinstance(v, str) or not v.strip() for v in values)
                    or len(set(values)) != len(values)):
                raise ValueError(f"Invalid {field} for {key}")
        for task in row["tasks"]:
            if task not in tasks or task in owners:
                raise ValueError(f"Unknown or duplicate scheduled task: {task}")
            owners[task] = row
        row["scope"] = [_scope(name) for name in row["paths"]]
        stories[key] = row

    incomplete = set()
    graph = {key: row["depends_on"] for key, row in stories.items()}
    for key in TopologicalSorter(graph).static_order():
        if key not in stories:
            raise ValueError(f"Unknown predecessor: {key}")
        row = stories[key]
        row["blocked"] = any(dep in incomplete for dep in row["depends_on"])
        if row["blocked"] or any(tasks[t] == " " for t in row["tasks"]):
            incomplete.add(key)
    return owners, limit


# A missing policy can narrow the queue using explicit evidence only. Broad
# instructions, routes, implicit filenames and unknown dependencies stay serial.
_BARRIER = re.compile(
    r"\b(?:QA|E2E|acceptance|aceite|release|deploy\w*|implanta\w*|libera\w*|regress\w*|"
    r"depend\w*|requires?|blocked|bloquead\w*|after|before|após|antes|aguard\w*|"
    r"serial|sequen\w*|shared|compartilhad\w*|global|migration\w*|migraç\w*)\b", re.I)
_ORDER = re.compile(
    r"\b(?:one (?:user )?story at a time|uma (?:user story|história|funcionalidade) por vez|"
    r"US\d+\b[^\n]*?(?:→|->|depende\w*|requires?|after|before|após|antes)[^\n]*?\bUS\d+\b)", re.I)
_PATH = re.compile(r"(?<![\w./:@-])(?:(?:[\w.-]+/)+[\w.-]*|[\w-]+\.[a-zA-Z]\w*)(?![\w./:*?\\-])")
_AMBIGUOUS = re.compile(r"(?<![\w./])(?:/|\.\.?/|[a-zA-Z]:[\\/])|\S+/(?:\*|\.\.\.)")


def _discover(raw, descriptions, definitions):
    """Use only the open prefix before the first serial boundary."""
    if _ORDER.search(raw.decode()):
        return {}, 1
    if not isinstance(definitions, dict):
        raise ValueError("Expected a mapping from task IDs to units")
    owners = {}
    stories = {}
    for task, description in descriptions.items():
        labels = re.findall(r"\[(US\d+)\]", description.splitlines()[0])
        if len(labels) != 1:
            break
        key = labels[0]
        steps = definitions.get(task, [])
        if not isinstance(steps, list) or any(
                not isinstance(step, list) or len(step) != 2 or
                not all(isinstance(part, str) and part.strip() for part in step) for step in steps):
            raise ValueError(f"Invalid units for {task}")
        text = "\n".join([description, *(part for step in steps for part in step)])
        references = set(re.findall(r"\b(?:T\d+[a-zA-Z]*|US\d+)\b", text))
        if _AMBIGUOUS.search(text) or _BARRIER.search(text) or references - {key, task}:
            break
        paths = []
        for match in _PATH.finditer(text):
            name = match[0].rstrip(".")
            if "..." in name or ".." in name.split("/") or name.startswith("./"):
                return owners, max(1, len(stories))
            if (name.endswith("/") or Path(name).suffix) and name not in paths:
                paths.append(name)
        if not paths:
            break
        row = stories.setdefault(key, dict(story=key, paths=[], scope=[], blocked=False))
        for path in paths:
            if path not in row["paths"]:
                row["scope"].append(_scope(path))
                row["paths"].append(path)
        owners[task] = row
    return owners, max(1, len(stories))


def _capacity(capacity, used, reserve, slots, metrics, hardware, model, reasons, slice_budget):
    # Conservative headroom for local jobs, not a benchmark or memory reservation.
    values = (capacity, used, reserve)
    if (not isinstance(model, str) or not model.strip() or
            any(type(n) is not int or n < 0 for n in values) or not reserve):
        reasons.append("Unknown model or context budget")
        return 1
    if not isinstance(metrics, dict) or any(
            type(metrics.get(k)) is not int or metrics[k] != 0 for k in ("processing", "deferred")):
        reasons.append("Server activity or queue is nonzero or unknown")
        return 1
    if not isinstance(slots, list) or any(
            not isinstance(s, dict) or s.get("is_processing") is not False
            or type(s.get("n_ctx")) is not int for s in slots):
        reasons.append("Busy or unknown slots")
        return 1
    # Without explicit slot pinning each worker must fit the smallest slot.
    if len(slots) < 2 or min(capacity, min(s["n_ctx"] for s in slots)) <= used + reserve + slice_budget:
        reasons.append("Insufficient idle slots or per-slot context")
        return 1
    if not isinstance(hardware, dict) or any(
            type(hardware.get(k)) is not int or hardware[k] <= 0
            for k in ("cpu", "available_mib", "gpu_free_mib")):
        reasons.append("Unknown or exhausted hardware resources")
        return 1
    if hardware["gpu_free_mib"] < 1024:
        reasons.append("Less than 1024 MiB GPU headroom")
        return 1
    workers = min(len(slots), hardware["cpu"] // 2, hardware["available_mib"] // 2048)
    if workers < 2:
        reasons.append("Insufficient CPU or RAM for parallel workers")
    return max(1, workers)


def plan(folder: Path, capacity: int, used: int | None, reserve: int | None,
         slots: list, metrics: dict, hardware: dict, model: str, *, slice_budget=1800) -> dict:
    """Recommend one open item per independent story. Do not mutate task state."""
    path = folder / "tasks.md"
    raw = layout.read(path)
    order = task_order.check(path, raw)
    tasks = {}
    labels = {}
    descriptions = {}
    for task, status, start, end in units.items(raw, MarkdownIt("commonmark").enable("table"), path):
        if task in tasks:
            raise ValueError(f"Duplicate task: {task}")
        tasks[task] = status
        if status == " ":
            descriptions[task] = raw[start:end].decode()
        label = re.search(rb"\[(US\d+)\]", raw[start:end].splitlines()[0])
        if label:
            labels[task] = label[1].decode()

    policy = layout.safe(folder / "story-schedule.json")
    content = policy.read_bytes() if policy.exists() else None
    units_file = layout.safe(folder / "task-units.json")
    unit_data = None
    if content is None:
        unit_data = units_file.read_bytes() if units_file.exists() else None
        owners, limit = _discover(raw, descriptions, json.loads(unit_data) if unit_data is not None else {})
    else:
        owners, limit = _policy(json.loads(content), tasks)
        if any(labels[t] != row["story"] for t, row in owners.items() if t in labels):
            raise ValueError("Story conflicts with task label")
    reasons = []
    if limit == 1:
        reasons.append("Policy or discovered scopes allow at most one worker")
    else:
        limit = min(limit, _capacity(capacity, used, reserve, slots, metrics, hardware, model, reasons, slice_budget))

    assignments = []
    seen = set()
    occupied = []
    for task, status in tasks.items():
        if status != " ":
            continue
        if order and task not in order["eligible"]:
            continue
        row = owners.get(task)
        if not row:
            reasons.append(f"Serial barrier at unmapped task {task}")
            if not assignments:
                assignments.append(dict(story=labels.get(task, task), task=task, paths=[]))
            break
        story = row["story"]
        if story in seen:
            continue
        if row["blocked"]:
            reasons.append(f"Incomplete predecessor for {story}")
            break
        if any(a == b or a in b.parents or b in a.parents for a in occupied for b in row["scope"]):
            reasons.append(f"Overlapping paths at {story}")
            break
        assignments.append(dict(story=story, task=task, paths=row["paths"]))
        seen.add(story)
        occupied.extend(row["scope"])
        if len(assignments) >= limit:
            break
    if not assignments and " " not in tasks.values():
        reasons.append("No open task")
    if len(assignments) == 1 and not reasons:
        reasons.append("Only one eligible story")
    if content is None:
        current_units = layout.safe(units_file).read_bytes() if units_file.exists() else None
        if current_units != unit_data:
            raise ValueError("Unit definitions changed, retry")
    current = layout.safe(policy).read_bytes() if policy.exists() else None
    if current != content or layout.read(path) != raw:
        raise ValueError("Schedule or tasks changed, retry")
    return dict(mode="parallel" if len(assignments) > 1 else "serial",
                workers=len(assignments), assignments=assignments, reasons=reasons)
