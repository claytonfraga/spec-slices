"""Versioned Markdown indexes and byte-preserving adjacent source parts."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import quote

if __package__:
    from .units import TASK
else:
    from units import TASK

PREFIX = b"<!-- spec-slices:v1 "
OWNER = ".spec-slices"


@contextmanager
def workspace_lock():
    # Advisory locking prevents two local writers from swapping the same parts.
    if os.name == "posix":
        import fcntl
        fd = os.open(".", os.O_RDONLY)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another Spec Slices operation is active. Retry shortly.")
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


def index(path, blocks):
    lines = [f"# {path.name}", "", "Edit the linked parts in order. This index is generated.", ""]
    for i, block in enumerate(blocks, 1):
        title = next((line.strip().lstrip("# ") for line in block.decode().splitlines()
                      if line.strip().startswith("#")), "")
        title = re.sub(r"[^\w .-]", "", title)[:52].strip()
        if path.name == "tasks.md":
            match = TASK.match(block)
            if match and match[1] == b" ":
                title = match[2].decode()
        suffix = f" — {title}" if title else ""
        link = quote(f"slices/{path.stem}/{i:03}.md")
        lines.append(f"- [Part {i:03}{suffix}]({link})")
    body = ("\n".join(lines) + "\n").encode()
    return PREFIX + hashlib.sha256(body).hexdigest().encode() + b" -->\n" + body


def parts(path):
    raw = safe(path).read_bytes()
    folder = directory(path)
    if not raw.startswith(PREFIX):
        if (folder / OWNER).exists():
            raise ValueError(f"Index was overwritten: {path}. Recover the index before continuing.")
        return None
    header, _, body = raw.partition(b"\n")
    if header != PREFIX + hashlib.sha256(body).hexdigest().encode() + b" -->":
        raise ValueError(f"Modified index: {path}. Edit the linked parts instead.")
    if not safe(folder).is_dir() or safe(folder / OWNER).read_text() != path.name:
        raise ValueError(f"Missing slice directory for {path}")
    count = body.count(b"\n- [Part ")
    names = [f"{i:03}.md" for i in range(1, count + 1)]
    if count < 2 or {p.name for p in folder.iterdir()} != set(names) | {OWNER}:
        raise ValueError(f"Missing or unexpected parts: {folder}")
    return [safe(folder / name).read_bytes() for name in names]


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


def replace(path, original, blocks):
    """Stage a verified replacement and keep the previous parts until publication."""
    old = parts(path)
    folder = safe(directory(path))
    if old is None and not blocks:
        return
    if old is None and folder.exists():
        raise ValueError(f"Existing directory, refusing to overwrite: {folder}")
    before = path.read_bytes()
    if (b"".join(old) if old else before) != original:
        raise ValueError(f"Concurrent edit: {path}")
    after = index(path, blocks) if blocks else original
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
            files = []
            for i, block in enumerate(blocks, 1):
                target = new / f"{i:03}.md"
                write(target, block, mode)
                files.append(target)
            if b"".join(f.read_bytes() for f in files) != original:
                raise ValueError("Staged parts differ from the source")
        if (work / "entry").read_bytes() != after or read(path) != original:
            raise ValueError(f"Verification failed: {path}")
        if old:
            folder.rename(previous)
        try:
            if old and (set(f.name for f in previous.iterdir()) !=
                        {OWNER, *(f"{i:03}.md" for i in range(1, len(old)+1))}
                        or any((previous / f"{i:03}.md").read_bytes() != block
                               for i, block in enumerate(old, 1))):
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
        blocks = [Path(p["path"]).read_bytes() for p in entry["parts"]]
        if len(blocks) < 2 and old is None:
            continue
        if old is None and safe(directory(path)).exists():
            raise ValueError(f"Existing directory, refusing to overwrite: {directory(path)}")
        if b"".join(blocks) != originals[name]:
            raise ValueError(f"Parts changed: {name}")
        changes.append((path, originals[name], blocks if len(blocks) > 1 else None))
    for path, raw, blocks in changes:
        progress(f"Publishing | {path} | {len(blocks or [])} parts")
        replace(path, raw, blocks)


def restore(paths, progress):
    pending = [(p, read(p)) for p in paths if parts(p)]
    for path, raw in pending:
        progress(f"Restoring | {path}")
        replace(path, raw, None)
    return len(pending)
