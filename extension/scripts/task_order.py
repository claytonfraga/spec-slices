"""Offline preflight of declared prerequisites against the effective Markdown queue."""
import json
import re
from bisect import bisect_right
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from markdown_it import MarkdownIt

if __package__:
    from . import layout, profiles, units
else:
    import layout
    import profiles
    import units


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate policy key {key}")
        result[key] = value
    return result


def load(path):
    try:
        obj = json.loads(layout.safe(path).read_bytes(), object_pairs_hook=unique)
        if not isinstance(obj, dict):
            raise ValueError("Expected a JSON object")
        return obj
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def policies(folder):
    config = Path(".specify/spec-slices.json")
    required = load(config).get("require_task_order", False) if config.is_file() else False
    if type(required) is not bool:
        raise ValueError("require_task_order must be boolean")
    path = layout.safe(folder / "task-order.json")
    if required and not path.exists():
        raise ValueError(f"Missing {path}. Ask the user for the required closure policy.")
    policy = load(path) if path.exists() else {}
    if set(policy) - {"version", "requires", "gates", "flexible", "final", "mode", "blocked"} or (
            path.exists() and (type(policy.get("version")) is not int or policy["version"] != 1)):
        raise ValueError(f"Expected version 1 task order fields in {path}")
    if required and not (policy.get("requires") or policy.get("gates")):
        raise ValueError(f"Missing required dependencies in {path}")
    sources = {path: policy} if policy else {}
    # Data-only imports. Never import or execute a project's validator.
    for file in sorted(set(folder.glob("guardrail-*.json")) | set(folder.glob("*gates.json"))):
        obj = load(file)
        if "gates" in obj:
            sources[file] = obj
    return sources, policy


STORY = re.compile(r"(US\d+(?:[.-]\d+)*)(?:-[a-zA-Z][\w.-]*)?", re.I)


def story_tags(text):
    return [match[1].upper() for tag in re.findall(r"\[([\w.-]+)\]", text)
            if (match := STORY.fullmatch(tag))]


def ids(values, origin):
    if (not isinstance(values, list) or any(not isinstance(v, str) or not v.strip()
                                           for v in values) or len(set(values)) != len(values)):
        raise ValueError(f"Expected distinct task IDs at {origin}")
    return values


def inventory(path, raw, records):
    parts = layout.parts(path)
    offsets = [0]
    for block in parts or []:
        offsets.append(offsets[-1] + len(block))
    headings = {}
    lines = re.split(r"\r\n?|\n", raw.decode())
    for token in MarkdownIt("commonmark").parse(raw.decode()):
        if token.type == "heading_open" and token.level == 0 and token.tag in ("h1", "h2", "h3"):
            i = token.map[0]
            match = re.search(r"\b(?:user story|hist[oó]ria de usu[aá]rio|US)\s*(\d+(?:[.-]\d+)*)\b", lines[i], re.IGNORECASE)
            if match or token.tag != "h3" or re.match(r"^###\s+(phase|fase)\b", lines[i], re.IGNORECASE):
                headings[i] = "US" + match[1] if match else None
    positions = list(headings)
    locations, stories, states = {}, {}, {}
    breaks = [m.end() for m in re.finditer(rb"\r\n?|\n", raw)]
    for index, (key, status, start, end) in enumerate(records, 1):
        part = bisect_right(offsets, start) - 1
        source = layout.directory(path) / f"{part+1:03}.md" if parts else path
        line = bisect_right(breaks, start)
        local = line - bisect_right(breaks, offsets[part]) + 1
        if key in states:
            raise ValueError(f"Duplicate {key} at {locations[key]} and {source}:{local}")
        locations[key] = f"{key} ({source}:{local}, #{index})"
        states[key] = status
        h = bisect_right(positions, line)
        tags = re.findall(r"\[([\w.-]+)\]", lines[line].split("]", 1)[-1])
        normalized = story_tags(lines[line])
        tags.extend(normalized)
        explicit = next(iter(normalized), None)
        stories[key] = (explicit or (headings[positions[h-1]] if h else None), tags)
    return locations, stories, states


def check(path, raw=None, records=None):
    sources, config = policies(path.parent)
    flexible = config.get("flexible", [])
    mode = config.get("mode", "strict")
    if mode not in ("strict", "pull") or (mode == "pull" and "flexible" in config):
        raise ValueError("Use strict order with optional flexible groups or pull mode")
    reader = profiles.reader(path)
    if not sources and not reader:
        return None
    if raw is None:
        raw = layout.read(path)
    if records is None:
        records = list(units.items(raw, MarkdownIt("commonmark").enable("table"), path))
    if reader:
        edges = reader.dependencies(raw, records)
        if edges:
            sources[path] = {"requires": edges}
        if not sources:
            return None
    loc, stories, states = inventory(path, raw, records)
    order = {key: i for i, key in enumerate(states)}
    rank = order.copy()
    if not isinstance(flexible, list):
        raise ValueError("Expected flexible groups")
    seen = set()
    for group in flexible:
        ids(group, "task-order.json#/flexible")
        if len(group) < 2 or seen.intersection(group) or not set(group) <= order.keys():
            raise ValueError(f"Invalid flexible group {group}")
        indexes = sorted(order[t] for t in group)
        if indexes[-1] - indexes[0] != len(group)-1:
            raise ValueError(f"Noncontiguous flexible group {group}")
        seen.update(group)
        rank.update(dict.fromkeys(group, indexes[0]))

    if mode == "pull":
        rank = dict.fromkeys(states, 0)
    blocked = config.get("blocked", {})
    if not isinstance(blocked, dict) or any(
            task not in states or not isinstance(reason, str) or not reason.strip()
            for task, reason in blocked.items()):
        raise ValueError("Expected blocked to map known tasks to nonempty reasons")
    graph = {t: {} for t, status in states.items() if status == " "}
    gates, finals, releases_set = {}, set(), set()

    def known(task, origin):
        if not isinstance(task, str) or task not in states:
            raise ValueError(f"Missing task {task} at {origin}. Ask the user which ID is intended.")

    def require(task, deps, origin):
        known(task, origin)
        for dep in ids(deps, origin):
            known(dep, origin)
            if task in graph and dep in graph:
                graph[task][dep] = origin

    for file, policy in sources.items():
        for field in ("requires", "gates"):
            if not isinstance(policy.get(field, {}), dict):
                raise ValueError(f"Expected mapping {file}#/{field}")
        for task, deps in policy.get("requires", {}).items():
            require(task, deps, f"{file}#/requires/{task}")
        for gate, rule in policy.get("gates", {}).items():
            origin = f"{file}#/gates/{gate}"
            known(gate, origin)
            if gate in gates or not isinstance(rule, dict) or set(rule) - {"story", "after", "release"}:
                raise ValueError(f"Duplicate or invalid gate {origin}")
            gates[gate] = rule, origin
        if "final" in policy:
            known(policy["final"], file)
            finals.add(policy["final"])
            require(policy["final"], list(policy.get("gates", {})), f"{file}#/final")

    for gate, (rule, origin) in gates.items():
        require(gate, rule.get("after", []), origin + "/after")
        releases = ids(rule.get("release", []), origin + "/release")
        releases_set.update(releases)
        for task in releases:
            require(task, [gate], origin + "/release")
        story = rule.get("story")
        if "story" in rule:
            if not isinstance(story, str) or not story.strip():
                raise ValueError(f"Invalid story at {origin}")
            for key, (owner, tags) in stories.items():
                if key in gates or key in finals or key in releases:
                    continue
                names = [owner or "", *tags]
                if any(name.casefold() == story.casefold() or
                       (re.fullmatch(r"US\d+(?:\.\d+)*", story, re.I) and
                        name.casefold().startswith(story.casefold() + ".")) for name in names):
                    require(gate, [key], origin + "/story " + story)

    if mode == "pull":
        for final in finals:
            require(final, [t for t in graph if t not in finals], "pull final")
    try:
        list(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        cycle = exc.args[1]
        edges = [f"{loc[a]} -> {loc[b]} via {graph[b][a]}" for a, b in zip(cycle, cycle[1:])]
        raise ValueError("Dependency cycle: " + " | ".join(edges) +
                         ". Ask the user which prerequisite to correct.") from exc
    errors = []
    for task, deps in graph.items():
        for dep, origin in deps.items():
            if rank[dep] > rank[task]:
                errors.append(f"Strict queue {loc[task]} -> {loc[dep]} conflicts with "
                              f"{dep} -> {task} via {origin}")
    if errors:
        raise ValueError("Forward prerequisite creates a closure cycle: " + " | ".join(errors) +
                         ". Ask the user: should the prerequisite move before its dependent "
                         "or should the policy classify a post-acceptance release?")
    # An external wait does not remove the pending edge or advance a strict rank.
    first_rank = min((rank[t] for t in graph), default=None)
    current = [t for t in graph if rank[t] == first_rank]
    ready = [t for t in current if not graph[t] and t not in blocked]
    waiting = {}
    for task, predecessors in graph.items():
        conditions = []
        if task in blocked:
            conditions.append("Clear external block: " + blocked[task])
        if predecessors:
            conditions.append("Complete prerequisites: " + ", ".join(predecessors))
        if rank[task] != first_rank:
            conditions.append("Finish earlier rank starting at " + current[0])
        if conditions:
            waiting[task] = ". ".join(conditions)
    return dict(next=next(iter(ready), None), eligible=ready, mode=mode,
                completed=[t for t, status in states.items() if status.lower() == "x"],
                waiting=waiting,
                flexible=mode == "pull" or any(t in seen for t in current),
                blocked={t: blocked[t] for t in current if t in blocked},
                exclusive=sorted((gates.keys() | finals | releases_set) & graph.keys()),
                policies=[str(p) for p in sources], open=len(graph))


def queue_state(path):
    """Use the same admission policy as resume, with one offline reader."""
    if __package__:
        from . import schedule
    else:
        import schedule
    decision = schedule.single(path.parent)
    return dict(status=decision["status"], scope=str(path), open=decision["open"],
                next=decision["next"], eligible=decision["eligible"],
                selected=decision["selected"], active=decision["active"],
                waiting=decision["waiting"], completed=decision["completed"],
                reasons=decision["reasons"][:6], evidence="not-evaluated")
