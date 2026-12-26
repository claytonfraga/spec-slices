"""Local, append-only checkpoint history. Never infer acceptance from a tool log."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess


def compact(text, limit=1200):
    """Retain only recognized aggregate measurements and a content reference."""
    if limit < 96:
        raise ValueError("Tool summary requires at least 96 characters")
    raw = text.encode()
    result = [f"sha256:{sha256(raw).hexdigest()} bytes:{len(raw)}"]
    pattern = (r"Tests run: \d+, Failures: \d+, Errors: \d+, Skipped: \d+|BUILD (?:SUCCESS|FAILURE)"
               r"|(?:Tests|Test Files)\s+\d+ (?:passed|failed)(?: \(\d+\))?"
               r"|\d+ (?:passed|failed|skipped|errors?)\b")
    # Favor final totals over earlier per-suite counters. No free-form log text.
    totals = dict.fromkeys(re.findall(pattern, text))
    size = len(result[0])
    for line in reversed(totals):
        size += len(line) + 1
        if size > limit:
            break
        result.append(line)
    return "\n".join(result)


def _revision():
    try:
        r = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], capture_output=True, timeout=5)
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Git revision unavailable") from exc
    return r.stdout.strip().decode("ascii") if r.returncode == 0 else None


def _hash(name, proof=False):
    path = Path(name)
    if (path.is_absolute() or ".." in path.parts or path.resolve() != Path.cwd() / path
            or not path.is_file() or (proof and not path.stat().st_size)):
        raise ValueError(f"Expected a safe project file: {path}")
    digest = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _identity(packet):
    keys = ("task", "unit", "original", "sources", "action", "check", "units", "review_parent")
    body = json.dumps({k: packet.get(k) for k in keys}, sort_keys=True)
    return sha256(body.encode()).hexdigest()


def _database(feature):
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    if not root.is_absolute():
        raise ValueError("Expected an absolute XDG_STATE_HOME")
    folder = root / "spec-slices"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink() or (os.name == "posix" and folder.stat().st_mode & 0o077):
        raise ValueError("Expected private spec-slices state directory (mode 0700)")
    name = sha256(os.fsencode(Path.cwd()) + b"\0" + str(feature).encode()).hexdigest()
    file = folder / (name + ".sqlite")
    if file.is_symlink():
        raise ValueError("Unsafe checkpoint database")
    file.touch(mode=0o600, exist_ok=True)
    return file


class Store:
    def __init__(self, feature):
        self.db = sqlite3.connect(_database(feature))
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY, task TEXT, unit TEXT, kind TEXT, status TEXT,
                note TEXT, evidence TEXT, revision TEXT, created_at TEXT, files TEXT, identity TEXT
            );
            CREATE INDEX IF NOT EXISTS checkpoints ON events(task, unit, kind, id);
        """)
        try:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(task, unit, kind, note)")
            self.fts = True
        except sqlite3.OperationalError as exc:
            if "no such module: fts5" not in str(exc):
                raise
            self.fts = False

    def close(self):
        self.db.close()

    def record(self, packet, status, note, evidence=None, files=(), kind="checkpoint"):
        if status not in ("active", "blocked", "verified"):
            raise ValueError("Invalid checkpoint status")
        if not note.strip() or len(note) > 2000:
            raise ValueError("Supply a checkpoint note of 1 to 2000 characters")
        if status == "verified" and not evidence:
            raise ValueError("A verified checkpoint requires evidence")
        task = packet["task"]
        unit = packet.get("unit") or task
        paths = {str(p) for p in [*packet.get("sources", []), *files]}
        hashes = {p: _hash(p) for p in sorted(paths)}
        if evidence is not None:
            evidence = str(evidence)
            hashes[evidence] = _hash(evidence, proof=True)
        with self.db:
            row = self.db.execute("""
                INSERT INTO events(task, unit, kind, status, note, evidence, revision, created_at, files, identity)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (task, unit, kind, status, note, evidence, _revision(), datetime.now(timezone.utc).isoformat(),
                 json.dumps(hashes), _identity(packet)))
            if self.fts:
                self.db.execute("INSERT INTO terms(rowid, task, unit, kind, note) VALUES(?, ?, ?, ?, ?)",
                                (row.lastrowid, task, unit, kind, note))
        return self._entry(self.db.execute("SELECT * FROM events WHERE id=?", (row.lastrowid,)).fetchone())

    @staticmethod
    def _entry(row):
        data = dict(row)
        data.pop("identity")
        data["files"] = json.loads(data["files"])
        return data

    def latest(self, packet):
        row = self.db.execute("""
            SELECT * FROM events WHERE task=? AND unit=? AND kind='checkpoint' ORDER BY id DESC LIMIT 1
            """, (packet["task"], packet.get("unit") or packet["task"])).fetchone()
        if row is None:
            return None
        data = self._entry(row)
        try:
            data["valid"] = (row["identity"] == _identity(packet) and row["revision"] == _revision()
                             and all(_hash(p) == h for p, h in data["files"].items()))
        except (OSError, ValueError, RuntimeError):
            data["valid"] = False
        return data

    def episodes(self, task):
        """Select recent episodes by exact task ID, including hyphenated IDs."""
        rows = self.db.execute("""
            SELECT unit, kind, note, created_at, revision FROM events
            WHERE task=? AND kind='episode' ORDER BY id DESC LIMIT 3""", (task,))
        return [dict(row) for row in rows]

    def search(self, query, limit=5):
        """History only. Use latest(packet) to check applicability before resuming."""
        words = re.findall(r"[^\W_]+", query)[:16]
        if not words:
            return []
        if not 1 <= limit <= 100:
            raise ValueError("Expected a result limit of 1 to 100")
        if self.fts:
            expr = " OR ".join('"' + word + '"' for word in words)
            rows = self.db.execute("""
                SELECT events.* FROM terms JOIN events ON events.id=terms.rowid
                WHERE terms MATCH ? ORDER BY rank, events.id DESC LIMIT ?""", (expr, limit))
        else:
            match = " OR ".join(["(task || ' ' || unit || ' ' || kind || ' ' || note) LIKE ?"] * len(words))
            rows = self.db.execute(f"SELECT * FROM events WHERE {match} ORDER BY id DESC LIMIT ?",
                                   [*(f"%{word}%" for word in words), limit])
        return [self._entry(row) for row in rows]
