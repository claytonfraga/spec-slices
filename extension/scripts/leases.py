"""Local pull reservations. Writers run under the CLI's workspace lock."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
import time

if __package__:
    from . import verification
    from .recovery import revision
else:
    import verification
    from recovery import revision

TTL = 1800


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def identity(assignment, description, steps):
    return _digest([assignment, description, steps])


def _checks(folder, task):
    plan = verification.plan(folder)
    checks = {key: commands for key, commands in (plan or {}).get("units", {}).items()
              if key.partition(".")[0] == task}
    return checks, _digest(checks) if checks else None


def current(folder, row, assignment, head):
    """Allow unrelated commits without silently rebasing work onto a changed input."""
    checks, digest = _checks(folder, row["task"])
    if row.get("checks_sha256") != digest:
        return False
    base = row.get("revision")
    if base == head:
        return True
    if not base or not head or not assignment["paths"]:
        return False
    paths = set(assignment["paths"]) | set(assignment.get("reads", []))
    for commands in checks.values():
        for command in commands:
            paths.update(command.get("inputs", []))
            if "criterion" in command:
                paths.add(command["criterion"]["source"])
    try:
        result = subprocess.run(["git", "diff", "--quiet", "--no-ext-diff", "--no-textconv",
                                 base, head, "--", *(":(literal,icase)" + p.rstrip("/") for p in paths)],
                                capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate reservation key")
    return result


def _valid_choice(choice, worker, task):
    return (isinstance(choice, dict) and
            choice.keys() == {"worker", "task", "revision", "reason", "queue_version"} and
            choice["worker"] == worker and choice["task"] == task and
            isinstance(choice["reason"], str) and choice["reason"].isprintable() and
            1 <= len(choice["reason"]) <= 240 and
            isinstance(choice["queue_version"], str) and
            re.fullmatch(r"[a-f0-9]{64}", choice["queue_version"]) and
            (choice["revision"] is None or isinstance(choice["revision"], str) and
             re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", choice["revision"])))


def _load(folder):
    path = verification.state_directory(folder, create=False) / "workers.json"
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError("Unsafe reservation file")
    if not path.exists():
        return {}, None
    with path.open("rb") as stream:
        rows = json.load(stream, object_pairs_hook=_unique)
        stat = os.fstat(stream.fileno())
    # Even a claim followed by a release returning to {} invalidates a query.
    generation = (stat.st_ino, stat.st_mtime_ns)
    if not isinstance(rows, dict) or any(
            not isinstance(row, dict) or type(row.get("expires")) is not int or
            not isinstance(row.get("task"), str) or not isinstance(row.get("identity"), str) or
            row.get("revision") is not None and (
                not isinstance(row["revision"], str) or
                not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", row["revision"])) or
            "execution" in row and row["execution"] != "current-session" or
            "choice" in row and not _valid_choice(row["choice"], worker, row["task"])
            for worker, row in rows.items()):
        raise ValueError("Invalid reservation data")
    return rows, generation


def snapshot(folder):
    """Filter expired leases in memory. Previews never write or create state."""
    rows, generation = _load(folder)
    now = time.time()
    live = {key: row for key, row in rows.items() if row["expires"] > now}
    if len({row["task"] for row in live.values()}) != len(live):
        raise ValueError("Multiple workers reserved the same task")
    return live, generation


def active(folder):
    return snapshot(folder)[0]


def _write(path, data):
    stream = NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(json.dumps(data).encode())
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def save(folder, rows):
    if os.name != "posix":
        raise ValueError("Reservations require workspace locking on this platform")
    root = verification.state_directory(folder, create=True)
    # A choice is committed atomically with its lease. Archive it before pruning
    # a released, completed or expired owner. Retries use the same filename.
    previous, _ = _load(folder)
    for worker, old in previous.items():
        choice = old.get("choice")
        if choice and rows.get(worker, {}).get("choice") != choice:
            _write(root / f"choice-{choice['queue_version']}.json", choice)
    _write(root / "workers.json", rows)


def release(folder, worker):
    rows, _ = snapshot(folder)
    old = rows.pop(worker, None)
    if old:
        save(folder, rows)
    return dict(released=old["task"] if old else None)


def reserve(folder, rows, worker, task, digest, head=None, observation=None, *, choice=None, current_session=False):
    if any(row["task"] == task and owner != worker for owner, row in rows.items()):
        raise ValueError("Task already reserved")
    previous = rows.get(worker)
    if previous and (previous["task"] != task or previous["identity"] != digest):
        raise ValueError("Reconcile the previous reservation before pulling again")
    _, checks = _checks(folder, task)
    if revision() != head or (previous and previous.get("checks_sha256") != checks):
        raise ValueError("Revision or verification plan changed, retry")
    now = time.time()
    if previous and previous["expires"] <= now:
        raise ValueError("Worker reservation expired, retry")
    expires = int(now) + TTL
    row = dict(task=task, identity=digest, expires=expires, revision=head)
    if current_session:
        row["execution"] = "current-session"
    # Renewal does not consume another free slot in a later observation.
    if previous:
        observation = previous.get("observation")
        choice = previous.get("choice")
    if choice:
        row["choice"] = choice
    if observation is not None:
        row["observation"] = observation
    if checks:
        row["checks_sha256"] = checks
    save(folder, {**rows, worker: row})
    result = dict(worker=worker, expires=expires)
    if choice:
        result["choice"] = choice
    return result
