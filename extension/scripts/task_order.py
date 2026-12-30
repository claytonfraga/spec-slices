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
    if set(policy) - {"version", "requires", "gates", "flexible", "final"} or (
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
    return sources, policy.get("flexible", [])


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
        explicit = next((t for t in tags if re.fullmatch(r"US\d+(?:[.-]\d+)*", t, re.IGNORECASE)), None)
        stories[key] = (explicit or (headings[positions[h-1]] if h else None), tags)
    return locations, stories, states


def check(path, raw=None, records=None):
    sources, flexible = policies(path.parent)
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

    graph = {t: {} for t, status in states.items() if status == " "}
    gates, finals = {}, set()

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
        for task in releases:
            require(task, [gate], origin + "/release")
        story = rule.get("story")
        if "story" in rule:
            if not isinstance(story, str) or not story.strip():
                raise ValueError(f"Invalid story at {origin}")
            for key, (owner, tags) in stories.items():
                if key in gates or key in finals or key in releases:
                    continue
                if (owner or "").casefold() == story.casefold() or story in tags:
                    require(gate, [key], origin + "/story " + story)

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
    ready = [t for t, deps in graph.items() if not deps]
    return dict(next=ready[0] if ready else None, eligible=[t for t in ready if rank[t] == rank[ready[0]]],
                policies=[str(p) for p in sources], open=len(graph))


def queue_state(path):
    """Inspect the effective queue without running checks or allocating model context."""
    raw = layout.read(path)
    records = list(units.items(raw, MarkdownIt("commonmark").enable("table"), path))
    order = check(path, raw, records)
    if not records:
        raise ValueError("No recognized tasks in " + str(path))
    if order is None:
        _, _, states = inventory(path, raw, records)
        opened = [key for key, status in states.items() if status == " "]
        order = dict(open=len(opened), next=next(iter(opened), None), eligible=opened[:1])
    status = "ready" if order["eligible"] else "blocked" if order["open"] else "complete"
    return dict(status=status, scope=str(path), open=order["open"],
                next=order["next"], eligible=order["eligible"], evidence="not-evaluated")
