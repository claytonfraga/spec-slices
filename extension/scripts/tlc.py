"""TLC's native work units. No skill imports, project commands or writes."""

import re
from pathlib import Path

from markdown_it import MarkdownIt

NAME = "tlc"
ROOT = Path(".specs/features")
STATE = Path(".specs/STATE.md")
ITEM = re.compile(r"^-\s*\[([ xX~])\]\s*\**\s*(S\d+)\b")
HEADING = re.compile(r"^#{2,4}\s+([ST]\d+)\s*:", re.IGNORECASE)
DEPENDENCY = re.compile(r"^\s*\**Depends on\**\s*:\s*(.*)$", re.IGNORECASE)
REQUIREMENT = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]*)-(\d+)(?:\s*(?:\.\.|–|to)\s*(?:\1-)?(\d+))?")


def items(raw, parser):
    offsets = [0] + [m.end() for m in re.finditer(rb"\r\n?|\n", raw)]
    if offsets[-1] != len(raw):
        offsets.append(len(raw))
    pending = None
    seen = set()
    for token in parser.parse(raw.decode()):
        heading = token.level == 0 and token.type == "heading_open"
        item = token.level == 1 and token.type == "list_item_open"
        if not (heading or item):
            continue
        start, end = (offsets[n] for n in token.map)
        line = raw[start : offsets[token.map[0] + 1]].decode().rstrip()
        match = ITEM.match(line) if item else HEADING.match(line)
        if pending and (match or (heading and token.tag <= pending[2])):
            yield pending[0], " ", pending[1], start
            pending = None
        if not match:
            continue
        key = match[2] if item else match[1].upper()
        if key in seen:
            raise ValueError(f"Duplicate TLC unit {key}")
        seen.add(key)
        if item:
            yield key, match[1], start, end
        else:
            # A heading without an explicit checkbox cannot prove closure.
            pending = key, start, token.tag
    if pending:
        yield pending[0], " ", pending[1], len(raw)
    if not seen:
        raise ValueError("No recognized TLC slices in tasks.md. Check the native format.")


def visible_lines(text):
    # Examples inside literal code blocks are never work orders or checks.
    lines = text.splitlines()
    for token in MarkdownIt("commonmark").parse(text):
        if token.type in ("fence", "code_block", "html_block"):
            for i in range(*token.map):
                lines[i] = ""
    return lines


def dependencies(raw, records):
    edges = {}
    for key, _, start, end in records:
        text = raw[start:end].decode()
        if "depends on" not in text.lower():
            continue
        for line in visible_lines(text):
            match = DEPENDENCY.match(line)
            if match:
                deps = re.findall(r"\b[ST]\d+\b", match[1])
                if deps:
                    edges.setdefault(key, []).extend(deps)
    return edges


def context(original, raw):
    """Keep native IDs and compact links. Command bodies stay in their source."""
    fields = [
        line
        for i, line in enumerate(visible_lines(original))
        if i == 0 or re.match(r"^\s*\**(?:Closes|Requirement)\**\s*:", line, re.IGNORECASE)
    ]
    refs = {}
    for prefix, a, b in REQUIREMENT.findall(" ".join(fields)):
        lo, hi = int(a), int(b or a)
        if hi < lo or hi - lo > 1000:
            raise ValueError("Invalid or excessive TLC requirement range")
        for n in range(lo, hi + 1):
            refs[prefix, n] = f"{prefix}-{n:0{len(a)}d}"
    checks = []
    lines = visible_lines(raw.decode())
    for i, line in enumerate(lines, 1):
        check = re.match(r"^\s*\**(C\d+)\**\s*[-–—:]", line)
        if check and any((prefix, int(n)) in refs for prefix, n, _ in REQUIREMENT.findall(line)):
            proofs = []
            for n in range(i, len(lines)):
                if re.match(r"^\s*(?:#|\**C\d+\b)", lines[n]):
                    break
                if re.match(r"^\s*\**Proof\**\s*:", lines[n], re.IGNORECASE):
                    proofs.append(n + 1)
            checks.append(dict(id=check[1], line=i, proof_lines=proofs))
    return dict(
        requirements=list(refs.values()), checks=checks, approval="not-evaluated", proofs="not-evaluated"
    )
