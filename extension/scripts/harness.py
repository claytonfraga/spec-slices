"""Resolve optional client context without depending on a model host."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit


def local_url(url):
    if not isinstance(url, str):
        raise ValueError("Invalid local URL")
    parsed = urlsplit(url)
    host = parsed.hostname
    if (parsed.scheme != "http" or not host or parsed.username is not None or
            parsed.password is not None or parsed.query or parsed.fragment or
            parsed.path.rstrip("/") not in ("", "/v1")):
        raise ValueError("Expected a local HTTP inference endpoint without embedded credentials")
    if host not in ("127.0.0.1", "localhost", "::1"):
        addr = ipaddress.IPv4Address(host)
        if not addr.is_private or addr.is_unspecified or addr.is_link_local:
            raise ValueError("Expected a local or private-network interface")
        # Some local runtimes bind only to a private interface, for example in WSL.
        output = subprocess.check_output(["/usr/bin/ip", "-j", "-4", "addr", "show"], timeout=3)
        if not any(a["local"] == host for dev in json.loads(output) for a in dev["addr_info"]):
            raise ValueError("Endpoint is not bound to this host's interface")
    return f"http://{'[' + host + ']' if ':' in host else host}:{parsed.port or 80}"


def apply(args):
    config = Path(".specify/spec-slices.json")
    options = json.loads(config.read_bytes()) if config.is_file() else {}
    allowed = {"harness", "limit", "task_pages", "requirements"}
    if not isinstance(options, dict) or set(options) - allowed:
        raise ValueError("Invalid .specify/spec-slices.json")
    # `harness` is retained as an ignored legacy setting. Host metadata belongs
    # to the host adapter and enters through the generic context contract below.
    if "harness" in options and not isinstance(options["harness"], str):
        raise ValueError("Legacy harness setting must be a string")
    requirements = options.get("requirements", {})
    if not isinstance(requirements, dict) or set(requirements) - {"acceptance_automation"}:
        raise ValueError("Invalid requirements settings")
    automation = requirements.get("acceptance_automation", "required")
    if automation not in ("required", "preferred", "not-required"):
        raise ValueError("Invalid acceptance_automation")
    args.acceptance_automation = automation
    args.task_pages = options.get("task_pages", False)
    if type(args.task_pages) is not bool:
        raise ValueError("task_pages must be boolean")
    if (args.review or args.task) and args.limit is None:
        args.limit = options.get("limit")
        if args.limit is not None and (type(args.limit) is not int or args.limit <= 0):
            raise ValueError("Invalid page limit")
    active = os.getenv("SPEC_SLICES_CONTEXT")
    args.origin = "server discovery"
    if args.url or not active:
        return
    info = json.loads(active)
    required = ("model", "url", "window", "output")
    if not isinstance(info, dict) or any(key not in info for key in required):
        raise ValueError("Invalid client context metadata")
    if not isinstance(info["model"], str) or not info["model"]:
        raise ValueError("Missing model identity")
    if args.model and args.model != info["model"]:
        raise ValueError("Requested model differs from client metadata")
    window, output = info["window"], info["output"]
    if any(type(n) is not int or n <= 0 for n in (window, output)):
        raise ValueError("Invalid client context limits")
    reserve = info.get("reserve", 0)
    used = info.get("used")
    if type(reserve) is not int or reserve < 0 or (used is not None and (type(used) is not int or used < 0)):
        raise ValueError("Invalid client context usage")
    args.origin = "client metadata"
    args.url, args.model = local_url(info["url"]), info["model"]
    args.window = window if args.window is None else min(window, args.window)
    if args.reserve is None:
        args.reserve = max(output + 2048, reserve)
    if args.used is None and used is not None:
        args.used = used
