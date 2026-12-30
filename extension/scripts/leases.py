"""Local pull reservations. Writers run under the CLI's workspace lock."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import time

if __package__:
    from . import verification
else:
    import verification

TTL = 1800


def identity(assignment, description, steps):
    data = json.dumps([assignment, description, steps], sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def active(folder):
    path = verification.state_directory(folder, create=False) / "workers.json"
    if path.is_symlink():
        raise ValueError("Unsafe reservation file")
    if not path.exists():
        return {}
    rows = json.loads(path.read_bytes())
    if not isinstance(rows, dict) or any(
            not isinstance(row, dict) or type(row.get("expires")) is not int or
            not isinstance(row.get("task"), str) or not isinstance(row.get("identity"), str)
            for row in rows.values()):
        raise ValueError("Invalid reservation data")
    now = time.time()
    return {key: row for key, row in rows.items() if row["expires"] > now}


def save(folder, rows):
    if os.name != "posix":
        raise ValueError("Reservations require workspace locking on this platform")
    path = verification.state_directory(folder, create=True) / "workers.json"
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(json.dumps(rows).encode())
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def release(folder, worker):
    rows = active(folder)
    old = rows.pop(worker, None)
    if old:
        save(folder, rows)
    return dict(released=old["task"] if old else None)


def reserve(folder, rows, worker, task, digest):
    expires = int(time.time()) + TTL
    rows[worker] = dict(task=task, identity=digest, expires=expires)
    save(folder, rows)
    return dict(worker=worker, expires=expires)
