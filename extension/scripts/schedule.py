"""Pull admission control for independent tasks in task order."""
from graphlib import TopologicalSorter
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from markdown_it import MarkdownIt

if __package__:
    from . import layout, units, task_order, leases, verification, recovery
else:
    import layout, units, task_order, leases, verification, recovery


def _scope(name):
    """Compare literal repository paths, including on case-insensitive hosts."""
    path = Path(name)
    if (path.is_absolute() or not path.parts or ".." in path.parts
            or name.rstrip("/") != path.as_posix() or any(c in name for c in "\\:*?[]\x00")
            or any(part.casefold() == ".git" for part in path.parts)):
        raise ValueError(f"Unsafe story path: {name!r}")
    layout.safe(path)
    return Path(path.as_posix().casefold())


_SCOPE_FIELDS = {"paths", "reads", "resources", "priority", "exclusive"}


def _validate_scope(row, key):
    for field in ("paths", "reads", "resources"):
        names = task_order.ids(row.get(field, []), f"{key}/{field}")
        for name in names:
            if field != "resources":
                _scope(name)
            elif name != name.strip() or not name.isprintable():
                raise ValueError(f"Invalid resource for {key}")
    if type(row.get("priority", 0)) is not int or type(row.get("exclusive", False)) is not bool:
        raise ValueError(f"Expected integer priority and boolean exclusive for {key}")


def _policy(config, tasks):
    if not isinstance(config, dict) or type(config.get("enabled")) is not bool:
        raise ValueError("Expected a boolean enabled flag")
    if set(config) - {"enabled", "max_workers", "stories"}:
        raise ValueError("Unknown scheduling option")
    if not config["enabled"]:
        return {}, 1
    limit = config.get("max_workers")
    if "max_workers" in config and (type(limit) is not int or limit < 1):
        raise ValueError("Expected a positive max_workers")
    if not isinstance(config.get("stories"), list):
        raise ValueError("Expected a list of stories")
    stories = {}
    owners = {}
    required = {"story", "tasks", "depends_on", "paths"}
    for row in config["stories"]:
        if (not isinstance(row, dict) or not required <= row.keys()
                or set(row) - required - _SCOPE_FIELDS - {"task_scopes"}):
            raise ValueError("Expected story, tasks, depends_on, paths and optional scope fields")
        key = row["story"]
        if not isinstance(key, str) or not re.fullmatch(r"[\w.-]+", key) or key in stories:
            raise ValueError("Missing or duplicate story ID")
        if not task_order.ids(row["tasks"], key + "/tasks"):
            raise ValueError(f"Empty task list for {key}")
        task_order.ids(row["depends_on"], key + "/depends_on")
        _validate_scope(row, key)
        overrides = row.get("task_scopes", {})
        if not isinstance(overrides, dict) or not overrides.keys() <= set(row["tasks"]):
            raise ValueError(f"Expected task_scopes for tasks in {key}")
        for task in row["tasks"]:
            if task not in tasks or task in owners:
                raise ValueError(f"Unknown or duplicate scheduled task: {task}")
            override = overrides.get(task, {})
            if not isinstance(override, dict) or set(override) - _SCOPE_FIELDS:
                raise ValueError(f"Invalid task scope for {task}")
            _validate_scope(override, task)
            item = dict(story=key, paths=override.get("paths", row["paths"]),
                        priority=override.get("priority", row.get("priority", 0)),
                        exclusive=row.get("exclusive", False) or override.get("exclusive", False))
            for field in ("reads", "resources"):
                item[field] = list(dict.fromkeys(row.get(field, []) + override.get(field, [])))
            owners[task] = item
        stories[key] = row

    incomplete = set()
    graph = {key: row["depends_on"] for key, row in stories.items()}
    for key in TopologicalSorter(graph).static_order():
        if key not in stories:
            raise ValueError(f"Unknown predecessor: {key}")
        row = stories[key]
        predecessors = [dep for dep in row["depends_on"] if dep in incomplete]
        if predecessors:
            for task in row["tasks"]:
                owners[task]["blocked"] = "Complete predecessor " + ", ".join(predecessors)
        if predecessors or any(tasks[t] == " " for t in row["tasks"]):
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


def _discover(raw, descriptions, definitions, flexible, pull):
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
        row = stories.setdefault(task if pull else key, dict(story=key, paths=[]))
        for path in paths:
            if path not in row["paths"]:
                _scope(path)
                row["paths"].append(path)
        owners[task] = row
    return owners, None


def local_capacity(slots, metrics, hardware, required, reasons):
    """Return a total ceiling, observed occupancy and free memory headroom."""
    if (not isinstance(metrics, dict) or any(type(metrics.get(k)) is not int or metrics[k] < 0
                                             for k in ("processing", "deferred"))
            or metrics["deferred"]):
        reasons.append("Wait for valid processing metrics and an empty server queue")
        return None
    if not isinstance(slots, list) or not slots or any(
            not isinstance(s, dict) or type(s.get("is_processing")) is not bool
            or type(s.get("n_ctx")) is not int for s in slots):
        reasons.append("No verified server slots")
        return None
    busy = sum(s["is_processing"] for s in slots)
    if busy != metrics["processing"]:
        reasons.append("Inconsistent server occupancy. Refresh slots and metrics")
        return None
    # Without explicit pinning, each worker must fit the smallest idle slot.
    if any(s["n_ctx"] <= required for s in slots if not s["is_processing"]):
        reasons.append("Insufficient idle slot context. Reduce usage or slice size")
        return None
    if not isinstance(hardware, dict) or any(
            type(hardware.get(k)) is not int or hardware[k] <= 0
            for k in ("cpu", "available_mib", "gpu_free_mib")):
        reasons.append("Verify CPU, RAM and GPU headroom")
        return None
    if hardware["gpu_free_mib"] < 1024:
        reasons.append("Wait for at least 1024 MiB of GPU headroom")
        return None
    return min(len(slots), hardware["cpu"] // 2), busy, hardware["available_mib"] // 2048


def _capacity(capacity, used, reserve, slice_budget, model, slots, metrics, hardware,
              local, isolated, available, occupied, infrastructure, caller, limit, active, granted, reasons):
    """Totals include workers already running. Free observations exclude them."""
    for n in (isolated, available, occupied, infrastructure, caller):
        if n is not None and (type(n) is not int or n < 0):
            raise ValueError("Expected nonnegative worker counts")
    ceilings = {"caller": caller, "infrastructure": infrastructure, "isolated_workers": isolated}
    local = local or bool(slots or metrics or hardware)
    missing = [key for key, value in (("window", capacity), ("used", used), ("reserve", reserve),
                                      ("slice_budget", slice_budget))
               if type(value) is not int or value < (0 if key == "used" else 1)]
    if not isinstance(model, str) or not model.strip():
        missing.append("model")
    if isolated is None and available is None and not (local and caller is not None):
        missing.append("isolated_workers or available_workers")
    if missing:
        reasons.append("Provide valid " + ", ".join(missing))
        return 0, 0
    required = used + reserve + slice_budget
    if capacity <= required:
        reasons.append("Insufficient per-worker context. Reduce usage or slice size")
        return 0, 0
    # An unchanged host report cannot prove another free slot. Only subtract
    # leases granted against that report; refreshed counts already include them.
    busy = max(active, (occupied or 0) + granted)
    if available is not None:
        available = max(0, available - granted)
    free_limits = {"available_workers": available}
    if limit is not None:
        # Other projects can occupy the host without consuming this feature's WIP.
        free_limits["max_workers"] = max(0, limit - active)
    if local:
        observed = local_capacity(slots, metrics, hardware, required, reasons)
        if observed is None:
            return 0, 0
        ceilings["server slots / CPU"], processing, ram = observed
        free_limits["available RAM"] = max(0, ram - granted)
        busy = max(busy, processing + granted)
    # A free-only report proves exactly that many additional slots.
    if isolated is None and available is not None:
        ceilings["observed isolated workers"] = busy + available
    total = min(n for n in ceilings.values() if n is not None)
    free = min([max(0, total - busy)] + [n for n in free_limits.values() if n is not None])
    bounds = [name for name, n in ceilings.items() if n == total and free == max(0, total - busy)]
    bounds.extend(name for name, n in free_limits.items() if n == free)
    reasons.append(f"{free} free workers ({busy} occupied on host), limited by " + ", ".join(bounds))
    return min(total, limit) if limit is not None else total, free


def _read(path):
    return path.read_bytes() if layout.safe(path).exists() else None


def _candidates(folder, raw, records, order, content, definitions, reasons, waiting):
    tasks, labels, descriptions = {}, {}, {}
    invalid = (order or {}).get("invalid", {})
    for task, status, start, end in records:
        if task in tasks:
            raise ValueError(f"Duplicate task: {task}")
        tasks[task] = " " if task in invalid else status
        description = raw[start:end].decode()
        tags = task_order.story_tags(description.splitlines()[0])
        if len(tags) == 1:
            labels[task] = tags[0]
        if tasks[task] == " ":
            descriptions[task] = description
    if not tasks:
        raise ValueError("No recognized tasks in " + str(folder / "tasks.md"))

    flexible = bool(order and order["flexible"])
    pull = bool(order and order["mode"] == "pull")
    eligible = order["eligible"] if order else list(descriptions)
    if order:
        waiting.update(order.get("waiting", order["blocked"]))
    if content is None:
        visible = {t: descriptions[t] for t in eligible}
        owners, limit = _discover(raw, visible, definitions, flexible, pull)
    else:
        owners, limit = _policy(json.loads(content, object_pairs_hook=task_order.unique), tasks)
        for task, row in owners.items():
            label = labels.get(task)
            if label and row["story"] not in (label, label.split(".")[0]):
                raise ValueError("Story conflicts with task label")
    started = {owners[t]["story"] if t in owners else labels.get(t)
               for t, status in tasks.items() if status.lower() == "x"}
    blocked = {row["story"]: row["blocked"] for row in owners.values() if row.get("blocked")}
    candidates, identities, ranks = {}, {}, {}
    first_unknown = {}
    for task in eligible:
        row = owners.get(task, {})
        story = row.get("story", labels.get(task, task))
        if story in blocked:
            waiting[task] = blocked[story]
            if flexible:
                continue
            break
        item = dict(story=story, task=task, paths=row.get("paths", []))
        for field in ("reads", "resources", "exclusive"):
            if row.get(field):
                item[field] = row[field]
        if order and task in order["exclusive"]:
            item["exclusive"] = True
        if not item["paths"]:
            reasons.append(f"Exclusive task {task}: unknown write scope")
        candidates[task] = item
        identities[task] = leases.identity(item, descriptions[task], definitions.get(task))
        # Keep an earlier unknown scope ahead of later work from its own story.
        unknown = first_unknown.setdefault(story, not item["paths"])
        ranks[task] = (-row.get("priority", 0), unknown, story not in started)
        if not flexible and not item["paths"]:
            break
    if flexible:
        candidates = {t: candidates[t] for t in sorted(candidates, key=ranks.get)}
    for task in descriptions:
        if task not in candidates:
            waiting.setdefault(task, "Wait for earlier work in queue order")
    stories = {t: owners.get(t, {}).get("story", labels.get(t)) for t in descriptions}
    return candidates, identities, limit, tasks, stories


def _conflict(item, other, pull, paths):
    if not pull and item["story"] == other["story"]:
        return "same story outside pull mode"
    if any(x.get("exclusive") or not x["paths"] for x in (item, other)):
        return "exclusive operation or unknown write scope"
    shared = {r.casefold() for r in other.get("resources", [])}
    for resource in item.get("resources", []):
        if resource.casefold() in shared:
            return f"resource {resource}"
    for left, right in ((item, other), (other, item)):
        for path in left["paths"]:
            a = paths[path]
            for name in [*right["paths"], *right.get("reads", [])]:
                b = paths[name]
                if a == b or a in b.parents or b in a.parents:
                    return f"overlapping paths {path} and {name}"
    return None


def _admit(candidates, live, free, order, waiting, exclude, take, choose):
    """Check active reservations first, then build a mutually compatible batch."""
    pull = bool(order and order["mode"] == "pull")
    flexible = bool(order and order["flexible"])
    # Resolve each path once per snapshot, independently of the number of pairs.
    names = {name for item in candidates.values() for field in ("paths", "reads")
             for name in item.get(field, [])}
    paths = {name: _scope(name) for name in names}
    eligible, selected, capacity_waiting = [], [], []
    barrier = None
    # Consider a requested ID first so waits for every alternative reflect
    # this reservation, even for peers earlier in the deterministic order.
    tasks = list(candidates)
    if choose in candidates:
        tasks.remove(choose)
        tasks.insert(0, choose)
    for task in tasks:
        item = candidates[task]
        if task in live:
            continue
        if barrier:
            waiting[task] = f"Wait for {barrier} in queue order"
            continue
        if task in exclude:
            waiting[task] = "Excluded for this run. Retry after review"
            if not flexible:
                barrier = task
            continue
        for other in [*live, *selected]:
            reason = _conflict(item, candidates[other], pull, paths)
            if reason:
                waiting[task] = f"Wait for {other}: {reason}"
                if other in selected:
                    eligible.append(task)
                if not flexible and item["story"] != candidates[other]["story"]:
                    barrier = task
                break
        else:
            eligible.append(task)
            if len(selected) >= free:
                waiting[task] = "Pull again when worker capacity is available"
                capacity_waiting.append(task)
            elif len(selected) < take and choose in (None, task):
                selected.append(task)
    return eligible, selected, capacity_waiting


def _tree(path):
    """Detect edits inside directory scopes without reading every file's contents."""
    entries, stack = {}, [path]
    while stack:
        with os.scandir(stack.pop()) as children:
            for child in children:
                if child.is_dir(follow_symlinks=False):
                    if child.name in (".git", "node_modules", "target"):
                        continue
                    stack.append(child.path)
                stat = child.stat(follow_symlinks=False)
                entries[child.path] = (stat.st_mode, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return recovery.digest(entries)


def _inputs(folder, candidates, order):
    """Bind declared files, including uncommitted changes, without storing their contents."""
    checks = verification.plan(folder)
    paths = {Path(".specify/spec-slices.json"), folder / "task-order.json"}
    criteria = set()
    paths.update(Path(p) for p in (order or {}).get("policies", []))
    for item in candidates.values():
        paths.update(Path(p) for field in ("paths", "reads") for p in item.get(field, []))
    for commands in (checks or {}).get("units", {}).values():
        for command in commands:
            paths.update(Path(p) for p in command.get("inputs", []))
            if "criterion" in command:
                criteria.add(Path(command["criterion"]["source"]))
    files = {}
    for path in paths | criteria:
        layout.safe(path)
        if path in criteria and path.is_file():
            files[str(path)] = sha256(layout.read(path)).hexdigest()
        elif path.is_file():
            files[str(path)] = recovery._file_hash(path)
        elif path.is_dir():
            files[str(path)] = _tree(path)
        else:
            files[str(path)] = None
    return files, checks and checks["sha256"], verification.approved(folder)


def _explain(records, raw, stories, order, eligible, live, waiting):
    """Expose operational reasons separately from untrusted Markdown titles."""
    details = []
    ready = set(eligible)
    for task, _, start, end in records:
        if task not in stories:
            continue
        title = raw[start:end].decode().splitlines()[0].partition(task)[2].lstrip("*: ")
        title = "".join(c for c in title[:120] if c.isprintable())
        if task in ready:
            why = "Prerequisites met and compatible with active reservations"
            if task in waiting:
                why += ". For the suggested batch: " + waiting[task]
        else:
            why = "Already reserved" if task in live else waiting[task]
        details.append(dict(task=task, story=stories[task], title=title, eligible=task in ready,
                            reason=why, dependents=(order or {}).get("dependents", {}).get(task, [])))
    return details


def plan(folder: Path, capacity: int, used: int | None, reserve: int | None,
         slots: list, metrics: dict, hardware: dict, model: str, *, slice_budget=1800,
         caller=None, isolated=None, available=None, occupied=None, infrastructure=None,
         local=False, worker=None, claim=False, snapshot=None, validate=None,
         exclude=(), preview=False, projected_order=None, inspect=False,
         choose=None, queue_version=None, reason=None, current_session=False) -> dict:
    """Run order, readiness, isolation, WIP and optional reservation as one operation."""
    if claim and (not worker or preview):
        raise ValueError("A reservation requires a worker and live capacity")
    if projected_order is not None and (not preview or worker):
        raise ValueError("Projected orders are for offline migration previews only")
    if inspect and (claim or worker):
        raise ValueError("Candidate inspection cannot reserve work")
    if any(v is not None for v in (choose, queue_version, reason)):
        if not claim or not choose or not queue_version:
            raise ValueError("Choose one task with a worker and a fresh queue version")
        if not isinstance(reason, str) or not reason.strip() or not reason.isprintable() or len(reason) > 240:
            raise ValueError("Supply a brief public reason (1-240 printable characters)")
    path = folder / "tasks.md"
    if snapshot is None:
        raw = layout.read(path)
        records = list(units.items(raw, MarkdownIt("commonmark").enable("table"), path))
    else:
        raw, records = snapshot
    order = projected_order if projected_order is not None else task_order.check(path, raw, records)
    selection = (order or {}).get("selection", "deterministic")
    if current_session:
        if selection != "assisted" or not (inspect or claim) or preview:
            raise ValueError("Current-session selection requires assisted pull mode")
        # One existing execution context. Neither infer a pool nor advertise
        # isolated workers. Preserve explicit zeroes and local resource checks.
        isolated = 1 if isolated is None else min(1, isolated)
    if choose and selection != "assisted":
        raise ValueError("Explicit choice requires assisted pull mode")
    policy, units_file = folder / "story-schedule.json", folder / "task-units.json"
    content, unit_data = _read(policy), _read(units_file)
    definitions = json.loads(unit_data, object_pairs_hook=task_order.unique) if unit_data is not None else {}
    if not isinstance(definitions, dict):
        raise ValueError("Expected a mapping from task IDs to units")

    def derived_units():
        # Resume can derive work from tagged scenarios without task-units.json.
        if selection != "assisted":
            return {}
        ready = set(order["eligible"])
        return {task: steps for task, _, start, end in records
                if task in ready and task not in definitions
                and (steps := units.scenarios(folder, raw[start:end].decode()))}

    derived = derived_units()
    reasons, waiting = [], {}
    candidates, identities, limit, states, stories = _candidates(
        folder, raw, records, order, content, definitions | derived, reasons, waiting)
    opened = sum(status == " " for status in states.values())
    owners, generation = leases.snapshot(folder)
    rows = {k: v for k, v in owners.items()
            if states.get(v["task"]) not in ("x", "X", "~")}
    live = [v["task"] for v in rows.values()]
    if worker and not claim and worker not in rows:
        raise ValueError("Missing or expired worker reservation. Pull again.")
    processing = metrics.get("processing") if isinstance(metrics, dict) else None
    observation = leases.identity(occupied, available, processing)
    granted = sum(row.get("observation") == observation for row in rows.values())
    if preview:
        # An offline reader may inspect one task, never authorize another worker.
        total, free = 1, int(not live)
    else:
        total, free = _capacity(capacity, used, reserve, slice_budget, model, slots, metrics,
                                hardware, local, isolated, available, occupied, infrastructure,
                                caller, limit, len(live), granted, reasons)
    if claim and worker in rows:
        if current_session != (rows[worker].get("execution") == "current-session"):
            raise ValueError("Renew in the original execution mode or reconcile and release")
        if selection == "assisted" and total < len(live):
            raise ValueError("Cannot renew without valid capacity for active reservations")
    revision = leases.revision() if rows or claim or inspect else None
    if inspect or choose:
        # Telemetry changes between turns. Recompute free slots and budget for
        # every claim instead of binding a prompt's transient token usage.
        inputs = _inputs(folder, candidates, order)
        version = recovery.digest([str(folder.resolve()), revision, sha256(raw).hexdigest(),
                                   order, content and sha256(content).hexdigest(),
                                   unit_data and sha256(unit_data).hexdigest(), derived, inputs,
                                   owners, generation, sorted(set(exclude)), caller, current_session])
        if choose and queue_version != version:
            raise ValueError("Stale queue version. Run --candidates again")
        if choose and worker in rows:
            raise ValueError("Worker already reserved a task. Resume or release it first")
    capacity_waiting = []
    if any(identities.get(row["task"]) != row["identity"] or
           not leases.current(folder, row, candidates[row["task"]], revision) for row in rows.values()):
        issue = "Reserved task changed or became ineligible. Reconcile before releasing."
        reasons.append(issue)
        waiting.update(dict.fromkeys(candidates, issue))
        eligible, selected = [], []
    else:
        take = 0 if worker in rows else 1 if claim else free
        eligible, selected, capacity_waiting = _admit(
            candidates, live, free, order, waiting, exclude, take, choose)
        if worker in rows:
            selected = [rows[worker]["task"]]
        if preview and not order:
            eligible = selected
    if not opened:
        reasons.append("No open task")
    if validate:
        validate()
    if (_read(units_file) != unit_data or _read(policy) != content or layout.read(path) != raw
            or derived != derived_units()
            or projected_order is None and task_order.check(path, raw, records) != order):
        raise ValueError("Schedule or tasks changed, retry")
    if (inspect or choose) and (inputs != _inputs(folder, candidates, order)
                               or leases.snapshot(folder) != (owners, generation)
                               or leases.revision() != revision):
        raise ValueError("Queue inputs changed. Run --candidates again")
    first = next(iter(selected), None)
    if choose and first != choose:
        why = waiting.get(choose, "Already reserved" if choose in live else "Unknown or closed task")
        raise ValueError(f"Cannot reserve {choose}: {why}. Run --candidates again")
    status = "ready" if first else "blocked" if opened else "complete"
    reasons.extend(f"{t}: {why[:160]}" for t, why in waiting.items())
    result = dict(mode="parallel" if len(selected) > 1 else "serial", status=status,
                  scope=str(path), open=opened, next=first, eligible=eligible,
                  workers=len(selected), assignments=[candidates[t] for t in selected],
                  active=live, reasons=reasons, selected=selected, waiting=waiting,
                  completed=[t for t, state in states.items() if state.lower() == "x"],
                  capacity=total, available=free)
    if current_session:
        result["execution"] = "current-session"
    if inspect or selection == "assisted":
        result.update(selection=selection, capacity_waiting=capacity_waiting)
    if selection == "assisted":
        result["origins"] = order.get("origins", {})
    if inspect:
        result.update(queue_version=version, revision=revision,
                      candidates=_explain(records, raw, stories, order, eligible, live, waiting))
    if claim and first:
        choice = dict(task=first, worker=worker, revision=revision, reason=reason.strip(),
                      queue_version=version) if choose else None
        result["reservation"] = leases.reserve(folder, rows, worker, first, identities[first],
                                               revision, observation, choice=choice, current_session=current_session)
        if first not in live:
            live.append(first)
    return result


def single(folder, *, snapshot=None, worker=None, projected_order=None):
    """Preview one item or resume an existing lease without claiming capacity."""
    return plan(folder, 0, None, None, [], {}, {}, "", preview=True, snapshot=snapshot,
                worker=worker, projected_order=projected_order)
