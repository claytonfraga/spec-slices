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
    if set(policy) - {"version", "requires", "gates", "flexible", "final", "mode", "blocked", "selection"} or (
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


def _story_schedule(path, states, stories, loc):
    """Resolve membership and predecessor edges from one validated manifest."""
    if __package__:
        from . import schedule
    else:
        import schedule
    file = layout.safe(path.with_name("story-schedule.json"))
    if not file.exists():
        return {}, []
    policy = load(file)
    try:
        schedule._policy(policy, states)
    except ValueError as exc:
        raise ValueError(f"{file}: {exc}") from exc
    if not policy["enabled"]:
        return {}, []
    members = {s["story"]: s["tasks"] for s in policy["stories"]}
    assignments, edges = {}, []
    for index, row in enumerate(policy["stories"]):
        origin = f"{file}#/stories/{index}"
        story = row["story"]
        for offset, task in enumerate(row["tasks"]):
            source = f"{origin}/tasks/{offset}"
            owner = stories[task][0]
            # As in schedule._candidates, a dotted child may use its root scope.
            if owner and story not in (owner, owner.split(".")[0]):
                raise ValueError(f"Story {owner} at {loc[task]} conflicts with {story} at {source}")
            assignments[task] = story, source
            for predecessor in row["depends_on"]:
                edges.append((task, members[predecessor], origin + "/depends_on"))
    return assignments, edges


def check(path, raw=None, records=None):
    sources, config = policies(path.parent)
    return evaluate(path, raw, records, sources, config)


def evaluate(path, raw, records, sources, config, *, trace=None):
    """Evaluate either a loaded policy or a read-only projection of the same sources."""
    policy_path = path.with_name("task-order.json")
    flexible = config.get("flexible", [])
    mode = config.get("mode", "strict")
    if mode not in ("strict", "pull") or (mode == "pull" and "flexible" in config):
        raise ValueError("Use strict order with optional flexible groups or pull mode")
    assisted = "selection" in config
    if assisted and (mode != "pull" or config["selection"] != "assisted"):
        raise ValueError("Expected selection 'assisted' with mode 'pull'")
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
    # In assisted mode even a checked milestone must satisfy its own prerequisites.
    graph = {t: {} for t, status in states.items() if status == " " or assisted and status != "~"}
    declared, origins, unmet = set(), {}, {}
    if trace is not None:
        trace.update(origins=origins, pending=graph)

    def hold(task, reason, origin, *, review=False):
        unmet.setdefault(task, []).append(reason)
        origins.setdefault(task, []).append(dict(reason=reason, origin=origin))
        if trace is not None and review:
            trace.setdefault("review", []).append(dict(task=task, reason=reason, origin=origin))

    gates, finals, releases_set = {}, {}, set()

    def known(task, origin):
        if not isinstance(task, str) or task not in states:
            raise ValueError(f"Missing task {task} at {origin}. Ask the user which ID is intended.")

    def require(task, deps, origin, *, declares_start=True):
        known(task, origin)
        if declares_start:
            declared.add(task)
        for dep in ids(deps, origin):
            if dep not in states:
                hold(task, "Missing prerequisite " + dep, origin, review=True)
            known(dep, origin)
            if task in graph and dep in graph:
                graph[task].setdefault(dep, []).append(origin)
            elif assisted and task in graph and states[dep] == "~":
                hold(task, "Review cancelled prerequisite " + dep, origin, review=True)

    for file, policy in sources.items():
        for field in ("requires", "gates"):
            if not isinstance(policy.get(field, {}), dict):
                raise ValueError(f"Expected mapping {file}#/{field}")
        for task, deps in policy.get("requires", {}).items():
            origin = f"{loc[task]} Depends on" if file == path else f"{file}#/requires/{task}"
            require(task, deps, origin)
        for gate, rule in policy.get("gates", {}).items():
            origin = f"{file}#/gates/{gate}"
            known(gate, origin)
            if gate in gates or not isinstance(rule, dict) or set(rule) - {"story", "after", "release"}:
                raise ValueError(f"Duplicate or invalid gate {origin}")
            gates[gate] = rule, origin
        if "final" in policy:
            known(policy["final"], file)
            finals[policy["final"]] = f"{file}#/final"
            require(policy["final"], list(policy.get("gates", {})), f"{file}#/final")

    assignments, story_edges = _story_schedule(path, states, stories, loc) if assisted else ({}, [])
    for gate, (rule, origin) in gates.items():
        if "after" in rule:
            require(gate, rule["after"], origin + "/after")
        releases = ids(rule.get("release", []), origin + "/release")
        releases_set.update(releases)
        for task in releases:
            require(task, [gate], origin + "/release")
        story = rule.get("story")
        if "story" in rule:
            if not isinstance(story, str) or not story.strip():
                raise ValueError(f"Invalid story at {origin}")
            matched = False
            for key, (owner, tags) in stories.items():
                if key in gates or key in finals or key in releases:
                    continue
                scheduled, source = assignments.get(key, ("", None))
                names = [owner or "", *tags, scheduled]
                if any(name.casefold() == story.casefold() or
                       (re.fullmatch(r"US\d+(?:\.\d+)*", story, re.I) and
                        name.casefold().startswith(story.casefold() + ".")) for name in names):
                    matched = True
                    via = f"{source} ({loc[key]})" if source else loc[key]
                    rule_origin = origin + "/story " + story
                    require(gate, [key], f"{rule_origin} via {via}" if assisted else rule_origin)
            if assisted and not matched and gate in graph:
                hold(gate, "Review unmatched gate story " + story, origin + "/story", review=True)

    for task, deps, origin in story_edges:
        # A story constraint says nothing about dependencies within that story.
        require(task, deps, origin, declares_start=False)

    if mode == "pull":
        for final, origin in finals.items():
            require(final, [t for t in graph if t not in finals], origin + " (pull final)")
    for task in graph:
        if task in blocked:
            hold(task, "Clear external block: " + blocked[task], f"{policy_path}#/blocked/{task}")
        if assisted:
            names = sorted({m[1].upper() for tag in stories[task][1] if (m := STORY.fullmatch(tag))})
            if len(names) > 1:
                hold(task, "Review ambiguous stories " + ", ".join(names), loc[task], review=True)
            if task not in declared:
                hold(task, "Declare start prerequisites ([] if independent)",
                     f"{policy_path}#/requires/{task}", review=True)

    try:
        ordered = list(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        cycle = exc.args[1]
        edges = [f"{loc[a]} -> {loc[b]} via {', '.join(graph[b][a])}" for a, b in zip(cycle, cycle[1:])]
        raise ValueError("Dependency cycle: " + " | ".join(edges) +
                         ". Ask the user which prerequisite to correct.") from exc
    errors = []
    for task, deps in graph.items():
        for dep, via in deps.items():
            if rank[dep] > rank[task]:
                errors.append(f"Strict queue {loc[task]} -> {loc[dep]} conflicts with "
                              f"{dep} -> {task} via {', '.join(via)}")
    if errors:
        raise ValueError("Forward prerequisite creates a closure cycle: " + " | ".join(errors) +
                         ". Ask the user: should the prerequisite move before its dependent "
                         "or should the policy classify a post-acceptance release?")
    if assisted:
        if __package__:
            from . import verification
        else:
            import verification
        verified, invalid = verification.completions(path.parent, raw, records)
        # Fold evidence in topological order so a premature check mark never
        # satisfies a transitive dependency, even with a valid local receipt.
        completed = set()
        for task in ordered:
            if task in invalid:
                hold(task, invalid[task], loc[task])
            if task in verified:
                if task in unmet or not completed.issuperset(graph[task]):
                    invalid[task] = "Checked before satisfying start conditions"
                else:
                    completed.add(task)
        graph = {t: {dep: via for dep, via in deps.items() if dep not in completed}
                 for t, deps in graph.items() if t not in completed}
    if trace is not None:
        trace.pop("pending")
    # An external wait does not remove the pending edge or advance a strict rank.
    first_rank = min((rank[t] for t in graph), default=None)
    current = [t for t in graph if rank[t] == first_rank]
    ready = [t for t in current if not graph[t] and t not in unmet]
    dependents = {t: [] for t in graph}
    waiting = {}
    for task, predecessors in graph.items():
        conditions = unmet.get(task, [])
        if predecessors:
            conditions.append("Complete prerequisites: " + ", ".join(predecessors))
            for dep, via in predecessors.items():
                dependents[dep].append(task)
                for origin in via:
                    origins.setdefault(task, []).append(dict(
                        reason="Complete prerequisite " + dep, origin=origin, prerequisite=dep))
        if rank[task] != first_rank:
            reason = "Finish earlier rank starting at " + current[0]
            conditions.append(reason)
            origins.setdefault(task, []).append(dict(reason=reason, origin=loc[current[0]]))
        if conditions:
            waiting[task] = ". ".join(conditions)
    extra = {}
    if assisted:
        extra.update(selection="assisted", verified=verified, invalid=invalid,
                     dependents=dependents, origins=origins)
    return dict(next=next(iter(ready), None), eligible=ready, mode=mode, **extra,
                completed=[t for t, status in states.items() if status.lower() == "x" and t not in graph],
                waiting=waiting,
                flexible=mode == "pull" or any(t in seen for t in current),
                blocked={t: blocked[t] for t in current if t in blocked},
                exclusive=sorted((gates.keys() | finals.keys() | releases_set) & graph.keys()),
                policies=[str(p) for p in sources], open=len(graph))


def queue_state(path):
    """Use the same admission policy as resume, with one offline reader."""
    if __package__:
        from . import schedule
    else:
        import schedule
    decision = schedule.single(path.parent)
    extra = {}
    if decision.get("selection") == "assisted":
        extra.update(selection="assisted", origins=decision.get("origins", {}))
    return dict(status=decision["status"], scope=str(path), open=decision["open"],
                next=decision["next"], eligible=decision["eligible"],
                selected=decision["selected"], active=decision["active"],
                waiting=decision["waiting"], completed=decision["completed"],
                reasons=decision["reasons"][:6], evidence="receipts" if extra else "not-evaluated", **extra)


def preview_migration(path):
    if __package__:
        from . import migration
    else:
        import migration
    return migration.preview(path)
