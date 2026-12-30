"""Persist one bounded context-recovery attempt per work order and session."""

from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile

if __package__:
    from . import gate, verification
else:
    import gate, verification

EXIT_PRESSURE = 75


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _file_hash(path):
    if not path.is_file():
        raise ValueError(f"Expected a regular recovery input: {path}")
    with path.open("rb") as stream:
        checksum = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
        return checksum.hexdigest()


def _revision():
    try:
        process = subprocess.run(["git", "rev-parse", "--verify", "HEAD"],
                                 capture_output=True, text=True, timeout=5)
        return process.stdout.strip() if process.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


class Recovery:
    def __init__(self, args, api, selected, packet, model):
        feature, raw, _, steps = selected
        config = verification.plan(feature) if args.after else None
        inputs = {}
        for check in (config or {}).get("units", {}).get(args.after, []):
            for name in check.get("inputs", []):
                inputs[name] = _file_hash(api.layout.safe(Path(name)))
        self.identity = {
            "feature": str(feature),
            "task": packet["task"],
            "unit": args.after or packet.get("unit"),
            "evidence": args.evidence,
            "evidence_sha256": _file_hash(api.layout.safe(Path(args.evidence))) if args.evidence else None,
            "revision": _revision(),
            "definition_sha256": digest([sha256(raw).hexdigest(), packet, steps]),
            "verification_plan": config["sha256"] if config else None,
            "approval": verification.approved(feature) if args.after else None,
            "inputs": inputs,
            "model": model,
            "session": args.context_session,
            "policy": args.policy,
        }
        if getattr(args, "worker_id", None):
            self.identity["worker"] = args.worker_id
        criteria = gate.bindings((config or {}).get("units", {}).get(args.after, []))
        if criteria:
            self.identity["criteria"] = criteria
        self.attempt = digest(self.identity)
        self.feature = feature
        self.path = verification.state_directory(feature, create=False) / ("context-" + self.attempt + ".json")
        self.retry = args.retry_context is not None
        if self.retry and (not re.fullmatch(r"[a-f0-9]{64}", args.retry_context)
                           or args.retry_context != self.attempt):
            raise ValueError("The pending recovery belongs to different work, evidence, revision or session")
        self.record = self._load()
        if self.retry and self.record is None:
            raise ValueError("No pending context recovery for this work order")

    def _load(self):
        if self.path.is_symlink():
            raise ValueError("Unsafe context recovery state")
        if not self.path.is_file():
            return None
        with self.path.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            raise ValueError("Invalid context recovery state size")
        record = json.loads(data)
        if record.get("identity") != self.identity:
            raise ValueError("Context recovery identity changed")
        return record

    def _save(self, state, **fields):
        folder = verification.state_directory(self.feature, create=True)
        self.record = dict(identity=self.identity, state=state, **fields)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(self.record, stream, ensure_ascii=False)
        try:
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def wait(self, context):
        """Save the starting pressure once. Polling does not spend the retry."""
        if self.record is None:
            self._save("awaiting_context_recovery", context=context)
        if self.record["state"] == "verification_failed":
            raise ValueError("The saved verification failed. Inspect its result before advancing")
        if self.record["state"] == "interrupted":
            raise ValueError("The recovery verification was interrupted. Inspect its receipt before repeating it")
        return {
            "status": "awaiting_context_recovery",
            "kind": "context_pressure",
            "recoverable": True,
            "operation": "task_resume",
            "attempt": self.attempt,
            "task": self.identity["task"],
            "unit": self.identity["unit"],
            "revision": self.identity["revision"],
            "evidence": self.identity["evidence"],
            "context": context,
        }

    def prepare(self, resolved):
        if self.record is None:
            return False
        state = self.record["state"]
        if state == "passed":
            return True
        if state != "awaiting_context_recovery":
            raise ValueError("Recovery verification did not complete successfully. Inspect the verification result")
        # A known measurement is required only for recovery. Legacy reads with
        # no measurement retain their existing behavior.
        if resolved["used_tokens"] is None:
            return False
        self._save("interrupted", context=resolved)
        return False

    def finish(self, passed, receipt_id=None):
        if self.record is not None:
            fields = {"receipt_id": receipt_id} if passed and receipt_id else {}
            self._save("passed" if passed else "verification_failed", **fields)
