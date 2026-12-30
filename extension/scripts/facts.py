"""Literal declarations for one task. Absence of data implies nothing about eligibility."""
import json
import re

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


_DEPENDENCY = re.compile(r"^\s*(?:Depends on|Depende de)\s*:\s*(.*)$", re.I)
_TASK_ID = re.compile(r"T\d+[a-zA-Z]*(?:-[a-zA-Z0-9]+)*")


def _field_ids(line):
    field = _DEPENDENCY.fullmatch(line)
    return [s.strip() for s in field[1].split(",")] if field else []


def _markdown_dependencies(raw, records):
    """Read explicit Spec Kit fields only."""
    edges = {}
    parser = MarkdownIt("commonmark")
    for task, _, start, end in records:
        text = raw[start:end].decode()
        if not re.search(r"depends on|depende de", text, re.I):
            continue
        tokens = parser.parse(text)
        for i, token in enumerate(tokens):
            if (token.type != "inline" or token.level != 3 or tokens[i-1].type != "paragraph_open"):
                continue
            # Markdown's inline tokens keep literal examples (even multiline
            # code spans) separate from hard and soft paragraph breaks.
            lines = [""]
            for child in token.children:
                if child.type in ("softbreak", "hardbreak"):
                    lines.append("")
                elif child.type == "text":
                    lines[-1] += child.content
                elif child.type not in ("strong_open", "strong_close", "em_open", "em_close"):
                    lines[-1] += "\0"
            for line in lines:
                values = _field_ids(line)
                if values:
                    if all(_TASK_ID.fullmatch(value) for value in values):
                        ids(values, f"{task} in tasks.md")
                    elif _TASK_ID.search(line):
                        raise ValueError(f"Expected comma-separated dependency IDs for {task} in tasks.md")
                    else:
                        continue
                for value in values:
                    if value not in edges.setdefault(task, []):
                        edges[task].append(value)
    return edges


def ids(values, origin):
    if (not isinstance(values, list) or any(not isinstance(v, str) or not v.strip()
                                           for v in values) or len(set(values)) != len(values)):
        raise ValueError(f"Expected distinct task IDs at {origin}")
    return values



def describe(path, key):
    raw = layout.read(path)
    rows = list(units.items(raw, MarkdownIt("commonmark").enable("table"), path))
    match = [r for r in rows if r[0] == key]
    if len(match) != 1:
        raise ValueError("Supply one unambiguous task ID")
    reader = profiles.reader(path)
    links = reader.dependencies(raw, match) if reader else _markdown_dependencies(raw, match)
    result = dict(task=key, marker=match[0][1], sources={})
    if key in links:
        result["sources"][str(path)] = {"requires": links[key]}
    folder = path.parent
    files = {folder / "task-order.json", folder / "story-schedule.json",
             *folder.glob("guardrail-*.json"), *folder.glob("*gates.json")}
    for file in sorted(files):
        if not file.exists():
            continue
        config = load(file)
        record = {}
        for field in ("requires", "gates", "blocked"):
            declarations = config.get(field, {})
            if not isinstance(declarations, dict):
                raise ValueError(f"Expected a mapping at {file}#/{field}")
            if key in declarations:
                record[field] = declarations[key]
        if config.get("final") == key:
            record["final"] = True
        for other, gate in config.get("gates", {}).items():
            if not isinstance(gate, dict):
                raise ValueError(f"Invalid gate at {file}#/gates/{other}")
            if key in ids(gate.get("release", []), str(file)):
                record.setdefault("released_by", []).append(other)
        if config.get("enabled") is True:
            stories = config.get("stories", [])
            if not isinstance(stories, list):
                raise ValueError(f"Expected a list of stories in {file}")
            for story in stories:
                if not isinstance(story, dict):
                    raise ValueError(f"Invalid story in {file}")
                if key in ids(story.get("tasks", []), str(file)):
                    if "story" in record or not isinstance(story.get("story"), str):
                        raise ValueError(f"Ambiguous or missing story in {file}")
                    record["story"] = story["story"]
                    if "depends_on" in story:
                        record["depends_on"] = ids(story["depends_on"], str(file))
        if record:
            result["sources"][str(file)] = record
    return result
