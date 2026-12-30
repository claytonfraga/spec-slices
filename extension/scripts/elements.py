"""Plan contiguous byte ranges from the Markdown outline, largest fitting subtree first."""
from bisect import bisect_right
import re

from markdown_it import MarkdownIt


def outline(raw):
    offsets = [0] + [m.end() for m in re.finditer(rb"\r\n?|\n", raw)]
    tokens = MarkdownIt("commonmark").enable("table").parse(raw.decode())
    blocks = {0: 0}
    items = set()
    for i, token in enumerate(tokens):
        if not token.map:
            continue
        start = offsets[token.map[0]]
        if token.type == "list_item_open" and token.level == 1:
            items.add(start)
            blocks[start] = 0
        if token.level:
            continue
        rank = 0
        if token.type == "heading_open":
            rank = int(token.tag[1:])
        elif token.type == "paragraph_open":
            text = tokens[i+1].content.strip()
            if "\n" not in text and (re.fullmatch(r"(\*\*|__).+?\1:?", text)
                                      or text.endswith((':', '：'))):
                rank = 7
            if re.match(r"(?i)^(?:\*\*|__)?(?:scenario(?: outline)?|cenário|esquema do cenário)[:： ]", text):
                rank = 8
        blocks[start] = rank
    return blocks, items


def fragments(raw, start, end, fits, body=0):
    # Keep rows, then words, then Unicode scalars. Never split CRLF.
    points = [start]
    rows, words = [], []
    for match in re.finditer(rb"\r\n|[\xc0-\xff][\x80-\xbf]*|.", raw[start:end], re.S):
        pos = start + match.end()
        points.append(pos)
        if match[0].isspace():
            words.append(pos)
            if match[0] in (b"\n", b"\r", b"\r\n"):
                rows.append(pos)
    while start < end:
        base = bisect_right(points, start) - 1
        low, high = base, base + 1
        while high < len(points) and fits(start, points[high]):
            low, high = high, base + 2 * (high - base)
        high = min(high, len(points))
        while high > low + 1:
            mid = (low + high) // 2
            if fits(start, points[mid]):
                low = mid
            else:
                high = mid
        if low == base:
            raise ValueError("Budget too small for continuation and content")
        cut = points[low]
        if cut != end:
            for candidates in (rows, words):
                k = bisect_right(candidates, cut)
                if k and max(start, body) < candidates[k-1] and fits(start, candidates[k-1]):
                    cut = candidates[k-1]
                    break
        yield start, cut
        start = cut


def plan(raw, fits, forced=(), fragment=False):
    if not raw:
        return
    blocks, items = outline(raw)
    stops = set(forced)
    # A task can own its immediately preceding section title. Keep the
    # document preamble and each other open task independently addressable.
    points = sorted(blocks)
    for i, pos in enumerate(points):
        if pos in stops and pos in items and i and blocks[points[i-1]] >= 1:
            stops.remove(pos)
            stops.add(points[i-1])
    for pos in stops:
        blocks.setdefault(pos, 0)
    points = sorted(blocks) + [len(raw)]
    independent = {0, len(raw)}
    for i, pos in enumerate(points[:-1]):
        if blocks[pos] == 1 or (pos in items and i and not blocks[points[i-1]]):
            independent.add(pos)
    independent.update(pos for pos in stops if blocks[pos])

    def linked(pos):
        return pos not in independent

    def ok(a, b):
        return fits(a, b, linked(a), linked(b))

    # Close sections at sibling headings or explicit work-order boundaries.
    ends, stack = {}, []
    for i, pos in enumerate(points):
        rank = blocks.get(pos)
        while stack and (pos in stops or rank is None or
                         rank and blocks[points[stack[-1]]] >= rank):
            ends[stack.pop()] = i
        if rank:
            stack.append(i)

    def units(first, last):
        i = first
        while i < last:
            j = ends.get(i, i+1)
            a, b = points[i], points[j]
            if j > i+1 and not ok(a, b):
                # Reserve space for a chain of introductory headings when
                # even the first body block needs multiple pages.
                body = i+1
                while body < j and blocks[points[body]]:
                    body += 1
                if fragment and body < j and not ok(points[body], points[body+1]):
                    yield from fragments(raw, a, points[body+1], ok, points[body])
                    i = body+1
                    continue
                children = units(i+1, j)
                first_child, child_end = next(children)
                if ok(a, child_end):
                    yield a, child_end
                else:
                    yield from leaf(a, first_child)
                    yield first_child, child_end
                yield from children
            else:
                yield from leaf(a, b)
            i = j

    def leaf(a, b):
        if fragment and not ok(a, b):
            yield from fragments(raw, a, b, ok)
        else:
            yield a, b

    start = 0
    for a, b in units(0, len(points)-1):
        if a > start and (a in stops or not ok(start, b)):
            yield start, a, linked(start), linked(a)
            start = a
    yield start, len(raw), linked(start), False
