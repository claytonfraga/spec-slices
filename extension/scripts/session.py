"""Runtime metadata and counting adapters. No provider calls or model catalog."""
import hashlib
import json
import os
from pathlib import Path
import re


class MissingContext(ValueError):
    """No usable measurement from the selected host."""


WORKER_FIELDS = {"isolated_workers", "available_workers", "occupied_workers", "infrastructure_workers"}


def workers(info):
    values = {}
    for key in sorted(WORKER_FIELDS):
        value = info.get(key)
        if value is not None:
            if type(value) is not int or value < 0:
                raise ValueError(f"Expected a nonnegative {key} count")
            values[key] = value
    return values


def codex():
    thread = os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID", "")
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", thread):
        raise ValueError("Missing or invalid Codex thread ID")
    root = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "sessions"
    paths = list(root.glob(f"*/*/*/rollout-*-{thread}.jsonl"))
    if len(paths) != 1 or not paths[0].resolve().is_relative_to(root.resolve()) or paths[0].is_symlink():
        raise MissingContext("Expected one active Codex rollout")
    model = info = effort = None
    with paths[0].open("rb") as stream:
        for raw in stream:
            if not raw.endswith(b"\n"):
                break  # a concurrent append may still be in progress
            if b'"turn_context"' not in raw and b'"token_count"' not in raw and b'"compacted"' not in raw:
                continue
            record = json.loads(raw)
            kind = record.get("type")
            payload = record.get("payload")
            if not isinstance(payload, dict):
                continue
            if kind == "turn_context":
                if payload.get("model") != model:
                    info = None
                model = payload.get("model")
                effort = payload.get("effort")
            elif kind == "compacted":
                info = None
            elif kind == "event_msg" and payload.get("type") == "token_count":
                info = payload.get("info")
    usage = info.get("last_token_usage") if isinstance(info, dict) else None
    if not isinstance(usage, dict) or usage.get("total_tokens") is None:
        raise MissingContext("No current Codex token measurement")
    return dict(harness="Codex", model=model, effort=effort, window=info.get("model_context_window"),
                used=info["last_token_usage"]["total_tokens"])


def snapshot():
    raw = os.getenv("SPEC_SLICES_CONTEXT")
    path = os.environ.get("SPEC_SLICES_CONTEXT_FILE")
    if path is not None:
        if raw is not None or not Path(path).is_absolute():
            raise ValueError("Supply one host context source and use an absolute path")
        try:
            raw = Path(path).read_bytes()
        except OSError as exc:
            raise MissingContext("Cannot read SPEC_SLICES_CONTEXT_FILE") from exc
    info = json.loads(raw)
    fields = {"model", "window", "used", "output", "reserve", "harness", "tokenizer_url", "effort"}
    if not isinstance(info, dict) or set(info) - fields - WORKER_FIELDS:
        raise ValueError("Invalid SPEC_SLICES_CONTEXT")
    workers(info)
    return info


def native(info, name):
    """Supplement native measurements without replacing the host's model or endpoint."""
    if not isinstance(info, dict):
        raise ValueError(f"Invalid {name} session")
    workers(info)
    if not ("SPEC_SLICES_CONTEXT" in os.environ or "SPEC_SLICES_CONTEXT_FILE" in os.environ):
        return info
    extra = snapshot()
    if extra.get("model", info.get("model")) != info.get("model") or (
            str(extra.get("harness", name)).casefold() != name.casefold()):
        return info  # Inherited snapshot for another host or model.
    merged = info.copy()
    for field, value in workers(extra).items():
        combine = max if field == "occupied_workers" else min
        old = merged.get(field)
        merged[field] = value if old is None else combine(old, value)
    for field in ("reserve", "output"):
        if field in extra:
            value = extra[field]
            if field == "output" and value is None:
                continue
            if type(value) is not int or value < (1 if field == "output" else 0):
                raise ValueError(f"Invalid {field} token count")
            old = merged.get(field)
            if old is not None and type(old) is not int:
                raise ValueError(f"Invalid native {field} token count")
            merged[field] = max(old or 0, value)
    return merged


def counter():
    """Optional host-owned tokenizer file. Never fetch model assets."""
    path = os.getenv("SPEC_SLICES_TOKENIZER_FILE")
    if not path:
        return "utf8-bytes-estimate", len
    try:
        from tokenizers import Tokenizer
        data = Path(path).read_bytes()
        tokenizer = Tokenizer.from_str(data.decode())
        if hasattr(tokenizer, "compile"):  # tokenizers 1.x
            tokenizer.padding = tokenizer.truncation = None
            tokenizer = tokenizer.compile()
        else:
            tokenizer.no_padding()
            tokenizer.no_truncation()
    except Exception as exc:
        raise ValueError("Install tokenizers and supply a valid local tokenizer.json") from exc
    identity = hashlib.sha256(data).hexdigest()
    def count(raw):
        try:
            return len(tokenizer.encode(raw.decode(), add_special_tokens=False).ids)
        except Exception as exc:
            raise ValueError("Local tokenizer could not encode the slice") from exc

    return "tokenizer.json:" + identity, count
