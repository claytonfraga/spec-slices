"""Versioned Markdown indexes and byte-preserving adjacent source parts."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import quote

if __package__:
    from .units import TASK
else:
    from units import TASK

PREFIX = b"<!-- spec-slices:v1 "
NAV_PREFIX = b"<!-- spec-slices:v2 "
OWNER = ".spec-slices"


@contextmanager
def workspace_lock(*, shared=False):
    # Advisory locking prevents two local writers from swapping the same parts.
    if os.name == "posix":
        import fcntl
        fd = os.open(".", os.O_RDONLY)
        try:
            mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            # Bound contention latency. Never repeat an operation after entry.
            for delay in (0.02, 0.04, 0.08, 0.16, 0.32, None):
                try:
                    fcntl.flock(fd, mode | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if delay is None:
                        raise ValueError("Another Spec Slices operation is active. Retry shortly.")
                    time.sleep(delay)
            yield
        finally:
            os.close(fd)
    else:
        yield


def directory(path):
    return path.parent / "slices" / path.stem


def safe(path):
    if path.resolve() != Path.cwd() / path or path.is_symlink():
        raise ValueError(f"Unsafe path: {path}")
    return path


def decorate(block: bytes, number: int, continued: bool, continues: bool) -> bytes:
    """Put links before the content, even when a fence or HTML block stays open."""
    links = []
    if continued:
        links.append(f"[Prev]({number-1:03}.md)<!--ss:p-->")
    if continues:
        links.append(f"[Next]({number+1:03}.md)<!--ss:n-->")
    return (" ".join(links) + "\n\n").encode() + block if links else block


def _edges(parts):
    """One flag per boundary, with matching declarations on both sides."""
    previous = False
    edges = []
    for part in parts:
        left, right = part.get("continued", False), part.get("continues", False)
        if left is not previous or type(right) is not bool:
            raise ValueError("Invalid continuation flags")
        edges.append(right)
        previous = right
    if previous:
        raise ValueError("Continuation beyond last part")
    return edges[:-1]


def index(path, blocks, edges=()):
    lines = [f"# {path.name}", "", "Edit the linked parts in order. This index is generated.", ""]
    prefix = PREFIX
    if any(edges):
        prefix = NAV_PREFIX
        mask = "".join("1" if edge else "0" for edge in edges)
        lines.extend([f"<!-- continuations:{mask} -->", ""])
    for i, block in enumerate(blocks, 1):
        title = next((line.strip().lstrip("# ") for line in block.decode().splitlines()
                      if line.strip().startswith("#")), "")
        title = re.sub(r"[^\w .-]", "", title)[:52].strip()
        if path.name == "tasks.md":
            match = TASK.match(re.sub(rb"\A(?:#{1,6}[ \t]+[^\r\n]*[\r\n]+)+", b"", block))
            if match and match[1] == b" ":
                title = match[2].decode()
        suffix = f" — {title}" if title else ""
        link = quote(f"slices/{path.stem}/{i:03}.md")
        lines.append(f"- [Part {i:03}{suffix}]({link})")
    body = ("\n".join(lines) + "\n").encode()
    return prefix + hashlib.sha256(body).hexdigest().encode() + b" -->\n" + body


def _load(path, raw):
    """Keep the physical snapshot for concurrent edit detection on replacement."""
    folder = directory(path)
    prefix = NAV_PREFIX if raw.startswith(NAV_PREFIX) else PREFIX
    if not raw.startswith(prefix):
        if (folder / OWNER).exists():
            raise ValueError(f"Index was overwritten: {path}. Recover the index before continuing.")
        return None, None
    header, _, body = raw.partition(b"\n")
    if header != prefix + hashlib.sha256(body).hexdigest().encode() + b" -->":
        raise ValueError(f"Modified index: {path}. Edit the linked parts instead.")
    if not safe(folder).is_dir() or safe(folder / OWNER).read_text() != path.name:
        raise ValueError(f"Missing slice directory for {path}")
    count = body.count(b"\n- [Part ")
    names = [f"{i:03}.md" for i in range(1, count + 1)]
    if count < 2 or {p.name for p in folder.iterdir()} != set(names) | {OWNER}:
        raise ValueError(f"Missing or unexpected parts: {folder}")
    physical = [safe(folder / name).read_bytes() for name in names]
    if prefix == PREFIX:
        if b"\n<!-- continuations:" in body:
            raise ValueError(f"Modified index version: {path}")
        return physical, physical
    masks = re.findall(rb"^<!-- continuations:([01]+) -->$", body, re.MULTILINE)
    if len(masks) != 1 or len(masks[0]) != count - 1 or b"1" not in masks[0]:
        raise ValueError(f"Invalid continuation map: {path}")
    flags = [False, *(bit == "1" for bit in masks[0].decode()), False]
    logical = []
    for i, data in enumerate(physical, 1):
        before = decorate(b"", i, flags[i-1], flags[i])
        if not data.startswith(before):
            raise ValueError(f"Missing or modified continuation: {folder / names[i-1]}")
        logical.append(data[len(before):])
    return logical, physical


def parts(path):
    return _load(path, safe(path).read_bytes())[0]


def read(path):
    blocks = parts(path)
    return b"".join(blocks) if blocks else path.read_bytes()


def generated(path):
    if any(x.startswith(".spec-slices-") for x in path.parts[:-1]):
        raise ValueError(f"Interrupted publication. Inspect the staging directory: {path}")
    if path.parent.parent.name != "slices" or not (path.parent / OWNER).is_file():
        return False
    source = path.parent.parent.parent / (path.parent.name + ".md")
    if not safe(source).is_file():
        raise ValueError(f"Missing index: {source}")
    return True


def write(path, raw, mode):
    with path.open("xb") as stream:
        os.chmod(path, mode)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def replace(path, original, blocks, edges=()):
    """Stage a verified replacement and keep the previous parts until publication."""
    before = safe(path).read_bytes()
    old, snapshot = _load(path, before)
    folder = safe(directory(path))
    if old is None and not blocks:
        return
    if old is None and folder.exists():
        raise ValueError(f"Existing directory, refusing to overwrite: {folder}")
    if (b"".join(old) if old else before) != original:
        raise ValueError(f"Concurrent edit: {path}")
    if blocks and (b"".join(blocks) != original or len(blocks) < 2):
        raise ValueError("Staged parts differ from the source")
    if edges and len(edges) != len(blocks) - 1:
        raise ValueError("Invalid continuation count")
    after = index(path, blocks, edges) if blocks else original
    if old == blocks and before == after:
        return
    mode = path.stat().st_mode & 0o777
    work = Path(tempfile.mkdtemp(prefix=".spec-slices-", dir=path.parent))
    new, previous = work / "new", work / "previous"
    try:
        write(work / "entry", after, mode)
        if blocks:
            folder.parent.mkdir(exist_ok=True)
            new.mkdir()
            write(new / OWNER, path.name.encode(), mode)
            flags = [False, *(edges or [False] * (len(blocks)-1)), False]
            for i, block in enumerate(blocks, 1):
                target = new / f"{i:03}.md"
                rendered = decorate(block, i, flags[i-1], flags[i])
                write(target, rendered, mode)
                if target.read_bytes() != rendered:
                    raise ValueError("Staged parts differ from the source")
        if (work / "entry").read_bytes() != after or read(path) != original:
            raise ValueError(f"Verification failed: {path}")
        if old:
            folder.rename(previous)
        try:
            if old and (set(f.name for f in previous.iterdir()) !=
                        {OWNER, *(f"{i:03}.md" for i in range(1, len(old)+1))}
                        or any((previous / f"{i:03}.md").read_bytes() != block
                               for i, block in enumerate(snapshot, 1))):
                raise ValueError(f"Concurrent edit in {folder}")
            if blocks:
                new.rename(folder)
            if path.read_bytes() != before:
                raise ValueError(f"Concurrent edit: {path}")
            os.replace(work / "entry", path)
        except BaseException:
            if blocks and not new.exists():
                folder.rename(new)
            if previous.exists():
                previous.rename(folder)
            raise
        if read(path) != original:
            raise ValueError(f"Verification failed, check {work}")
        if previous.exists():
            shutil.rmtree(previous)
        if not blocks and not any(folder.parent.iterdir()):
            folder.parent.rmdir()
    finally:
        if not previous.exists():
            shutil.rmtree(work)


def publish(files, originals, progress):
    changes = []
    for name, entry in files.items():
        path = Path(name)
        old = parts(path)
        edges = _edges(entry["parts"])
        blocks = [Path(p["path"]).read_bytes() for p in entry["parts"]]
        if len(blocks) < 2 and old is None:
            continue
        if old is None and safe(directory(path)).exists():
            raise ValueError(f"Existing directory, refusing to overwrite: {directory(path)}")
        if b"".join(blocks) != originals[name]:
            raise ValueError(f"Parts changed: {name}")
        changes.append((path, originals[name], blocks if len(blocks) > 1 else None, edges))
    for path, raw, blocks, edges in changes:
        progress(f"Publishing | {path} | {len(blocks or [])} parts")
        replace(path, raw, blocks, edges)


def restore(paths, progress):
    pending = [(p, read(p)) for p in paths if parts(p)]
    for path, raw in pending:
        progress(f"Restoring | {path}")
        replace(path, raw, None)
    return len(pending)
