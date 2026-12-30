"""Pull admission control for independent stories in task order."""
from graphlib import TopologicalSorter
import json
from pathlib import Path
import re

from markdown_it import MarkdownIt

if __package__:
    from . import layout, units, task_order, leases
else:
    import layout, units, task_order, leases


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


def _discover(raw, descriptions, definitions, flexible):
    """Only an explicit choice of peers allows looking beyond a missing scope."""
    if _ORDER.search(raw.decode()):
        return {}, 1
    owners = {}
    stories = {}
    for task, description in descriptions.items():
        labels = task_order.story_tags(description.splitlines()[0])
        if len(labels) != 1:
            if flexible:
                continue
            break
        key = labels[0]
        steps = definitions.get(task, [])
        if not isinstance(steps, list) or any(
                not isinstance(step, list) or len(step) != 2 or
                not all(isinstance(part, str) and part.strip() for part in step) for step in steps):
            raise ValueError(f"Invalid units for {task}")
        # A dotted story identifier is neither a filename nor a cross-reference.
        text = "\n".join([description, *(part for step in steps for part in step)])
        text = re.sub(r"\[US\d+[\w.-]*\]", "", text, count=1, flags=re.I)
        references = set(re.findall(r"\b(?:T\d+[a-zA-Z]*(?:-[a-zA-Z0-9]+)*|US\d+)\b", text))
        if _AMBIGUOUS.search(text) or _BARRIER.search(text) or references - {key, task}:
            if flexible:
                continue
            break
        paths = []
        for match in _PATH.finditer(text):
            name = match[0].rstrip(".")
            if "..." in name or ".." in name.split("/") or name.startswith("./"):
                paths = []
                break
            if (name.endswith("/") or Path(name).suffix) and name not in paths:
                paths.append(name)
        if not paths:
            if flexible:
                continue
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


def _read(path):
    return path.read_bytes() if layout.safe(path).exists() else None


def _candidates(folder, raw, records, order, content, definitions, reasons):
    tasks, labels, descriptions = {}, {}, {}
    for task, status, start, end in records:
        if task in tasks:
            raise ValueError(f"Duplicate task: {task}")
        tasks[task] = status
        description = raw[start:end].decode()
        tags = task_order.story_tags(description.splitlines()[0])
        if len(tags) == 1:
            labels[task] = tags[0]
        if status == " ":
            descriptions[task] = description
    if not tasks:
        raise ValueError("No recognized tasks in " + str(folder / "tasks.md"))

    flexible = bool(order and order["flexible"])
    eligible = order["eligible"] if order else list(descriptions)
    if order:
        reasons.extend(f"Blocked {t}: {why[:160]}" for t, why in order["blocked"].items())
    if content is None:
        visible = {t: descriptions[t] for t in eligible}
        owners, limit = _discover(raw, visible, definitions, flexible)
    else:
        owners, limit = _policy(json.loads(content, object_pairs_hook=task_order.unique), tasks)
        for task, row in owners.items():
            label = labels.get(task)
            if label and row["story"] not in (label, label.split(".")[0]):
                raise ValueError("Story conflicts with task label")
    started = {owners[t]["story"] if t in owners else labels.get(t)
               for t, status in tasks.items() if status.lower() == "x"}
    blocked_stories = {row["story"] for row in owners.values() if row["blocked"]}
    seen = set()
    candidates = {}
    identities = {}
    for task in eligible:
        row = owners.get(task)
        story = row["story"] if row else labels.get(task, task)
        if story in blocked_stories:
            reasons.append(f"Incomplete predecessor for {story}")
            if flexible:
                continue
            break
        if flexible and story in seen:
            continue
        seen.add(story)
        exclusive = order and task in order["exclusive"]
        if not row:
            reasons.append(f"Exclusive unmapped task {task}")
        item = dict(story=story,
                    task=task, paths=row["paths"] if row and not exclusive else [])
        candidates[task] = item
        identities[task] = leases.identity(item, descriptions[task], definitions.get(task))
        if not flexible and not item["paths"]:
            break
    if flexible:
        # Stable ties keep the document's priority within each class.
        keys = sorted(candidates, key=lambda t: (not candidates[t]["paths"],
                                                 candidates[t]["story"] not in started))
        candidates = {t: candidates[t] for t in keys}
    return candidates, identities, limit, len(descriptions)


def _admit(candidates, active, limit, flexible, reasons):
    assignments = []
    occupied = []
    seen = set()
    for task in active:
        item = candidates[task]
        if not item["paths"]:
            reasons.append(f"Exclusive task {task} in progress")
            return []
        seen.add(item["story"])
        occupied.extend(_scope(p) for p in item["paths"])
    if len(active) >= limit:
        reasons.append("Worker limit reached")
        return []
    for task, item in candidates.items():
        if item["story"] in seen:
            continue
        if not item["paths"]:
            if not assignments and not active:
                assignments.append(item)
            break
        scope = [_scope(p) for p in item["paths"]]
        if any(a == b or a in b.parents or b in a.parents for a in occupied for b in scope):
            reasons.append(f"Overlapping paths at {item['story']}")
            if flexible:
                continue
            break
        assignments.append(item)
        seen.add(item["story"])
        occupied.extend(scope)
        if len(assignments) + len(active) >= limit:
            break
    return assignments


def plan(folder: Path, capacity: int, used: int | None, reserve: int | None,
         slots: list, metrics: dict, hardware: dict, model: str, *, slice_budget=1800,
         caller=None, isolated=None, worker=None, claim=False, snapshot=None, validate=None) -> dict:
    """Run order, readiness, isolation, WIP and optional reservation as one operation."""
    path = folder / "tasks.md"
    if snapshot is None:
        raw = layout.read(path)
        records = list(units.items(raw, MarkdownIt("commonmark").enable("table"), path))
    else:
        raw, records = snapshot
    order = task_order.check(path, raw, records)
    policy, units_file = folder / "story-schedule.json", folder / "task-units.json"
    content, unit_data = _read(policy), _read(units_file)
    definitions = json.loads(unit_data, object_pairs_hook=task_order.unique) if unit_data is not None else {}
    if not isinstance(definitions, dict):
        raise ValueError("Expected a mapping from task IDs to units")
    reasons = []
    candidates, identities, limit, opened = _candidates(
        folder, raw, records, order, content, definitions, reasons)
    if caller == 1 or limit == 1:
        limit = 1
        reasons.append("Policy, scopes or caller allow one worker")
    elif isolated is not None:
        if used is None or not reserve or capacity <= used + reserve + slice_budget:
            reasons.append("Unknown or insufficient per-worker context")
            limit = 1
        else:
            limit = min(limit, isolated)
    else:
        limit = min(limit, _capacity(capacity, used, reserve, slots, metrics, hardware, model, reasons, slice_budget))
    if caller and caller < limit:
        reasons.append("Limited by caller worker capacity")
        limit = caller

    rows = leases.active(folder)
    states = {t: status for t, status, _, _ in records}
    rows = {k: v for k, v in rows.items() if states.get(v["task"]) not in ("x", "X", "~")}
    live = [v["task"] for v in rows.values()]
    if worker and not claim and worker not in rows:
        raise ValueError("Missing or expired worker reservation. Pull again.")
    if any(identities.get(row["task"]) != row["identity"] for row in rows.values()):
        reasons.append("Reserved task changed or became ineligible. Reconcile before releasing.")
        assignments = []
    elif worker in rows:
        assignments = [candidates[rows[worker]["task"]]]
    else:
        assignments = _admit(candidates, live, limit, bool(order and order["flexible"]), reasons)
    if claim:
        assignments = assignments[:1]
    if not opened:
        reasons.append("No open task")
    if (_read(units_file) != unit_data or _read(policy) != content or layout.read(path) != raw
            or task_order.check(path, raw, records) != order):
        raise ValueError("Schedule or tasks changed, retry")
    if validate:
        validate()
    first = assignments[0]["task"] if assignments else None
    status = "ready" if first else "blocked" if opened else "complete"
    eligible = [item["task"] for item in assignments]
    if not live and not claim and order:
        eligible = list(candidates)
    result = dict(mode="parallel" if len(assignments) > 1 else "serial", status=status,
                  scope=str(path), open=opened, next=first, eligible=eligible,
                  workers=len(assignments), assignments=assignments, active=live, reasons=reasons)
    if claim and first:
        result["reservation"] = leases.reserve(folder, rows, worker, first, identities[first])
    return result


def single(folder, *, snapshot=None, worker=None):
    """An ordinary resume needs one slot and never launches or reserves workers."""
    return plan(folder, 0, None, None, [], {}, {}, "", caller=1, snapshot=snapshot, worker=worker)
