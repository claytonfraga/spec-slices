"""Read-only, best-effort capacity snapshot for scheduling local work."""
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

if __package__:
    from . import harness
else:
    import harness


def _get(server, route):
    # Direct connection: no proxy environment, redirect handling or auth headers.
    connection = HTTPConnection(server.hostname, server.port, timeout=2)
    try:
        connection.request("GET", route)
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError("Telemetry unavailable")
            limit = 2 * 1024 * 1024
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("Oversized telemetry")
            return data.decode("utf-8")
    finally:
        connection.close()


def _slots(payload):
    raw = json.loads(payload)
    if not isinstance(raw, list):
        raise ValueError("Invalid slots")
    slots = []
    for slot in raw:
        if (not isinstance(slot, dict) or type(slot.get("is_processing")) is not bool
                or type(slot.get("n_ctx")) is not int or slot["n_ctx"] <= 0):
            raise ValueError("Invalid slot")
        slots.append(dict(is_processing=slot["is_processing"], n_ctx=slot["n_ctx"]))
    return slots


def _metrics(payload):
    keys = {"llamacpp:requests_processing": "processing",
            "llamacpp:requests_deferred": "deferred"}
    result = {}
    for line in payload.splitlines():
        fields = line.split()
        if not fields or fields[0] not in keys:
            continue
        name = keys[fields[0]]
        if name in result or len(fields) != 2:
            raise ValueError("Ambiguous metric")
        value = float(fields[1])
        if not value.is_integer() or value < 0:
            raise ValueError("Invalid count")
        result[name] = int(value)
    if len(result) != len(keys):
        raise ValueError("Incomplete metrics")
    return result


def _available_mib():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                _, kib, unit = line.split()
                if unit == "kB":
                    return max(0, int(kib) // 1024)
    except (OSError, ValueError):
        pass
    return 0


def _capacity():
    cpu = os.cpu_count() or 0
    memory = _available_mib()
    try:
        if hasattr(os, "sched_getaffinity"):
            cpu = min(cpu, len(os.sched_getaffinity(0)))
        root = Path("/sys/fs/cgroup")
        if (root / "cgroup.controllers").exists():
            # Account for parent limits as well as the process's own cgroup.
            path = next(line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines()
                        if line.startswith("0::"))
            if ".." in Path(path).parts or not path.startswith("/"):
                return 0, 0
            group = root / path.lstrip("/")
            while True:
                quota_file = group / "cpu.max"
                if quota_file.exists():
                    quota, period = quota_file.read_text().split()
                    if quota != "max":
                        cpu = min(cpu, int(quota) // int(period))
                maximum = group / "memory.max"
                if maximum.exists():
                    limit = maximum.read_text().strip()
                    if limit != "max":
                        used = int((group / "memory.current").read_text())
                        memory = min(memory, (int(limit) - used) // (1024 ** 2))
                if group == root:
                    break
                group = group.parent
    except (OSError, ValueError, StopIteration, ZeroDivisionError):
        return 0, 0
    return max(cpu, 0), max(memory, 0)


def _gpu_free_mib():
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            timeout=2, stderr=subprocess.DEVNULL, text=True)
        # Without a device mapping, budget for the least free GPU.
        values = [int(line) for line in output.splitlines()]
        if values and min(values) >= 0:
            return min(values)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def collect(url):
    """Return only scheduling signals. Missing telemetry cannot grant capacity."""
    try:
        server = urlsplit(harness.local_url(url))
        slots = _slots(_get(server, "/slots"))
        metrics = _metrics(_get(server, "/metrics"))
    except (OSError, HTTPException, ValueError, subprocess.SubprocessError,
            KeyError, TypeError, RecursionError):
        slots, metrics = [], {}
    cpu, memory = _capacity()
    return slots, metrics, dict(cpu=cpu, available_mib=memory, gpu_free_mib=_gpu_free_mib())
