"""Identify the active local tokenizer without reading Pi session transcripts."""
if __package__:
    from . import budget
else:
    import budget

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
        raise ValueError("Pi requires a local HTTP llama-server with no embedded credentials")
    if host not in ("127.0.0.1", "localhost", "::1"):
        addr = ipaddress.IPv4Address(host)
        if not addr.is_private or addr.is_unspecified or addr.is_link_local:
            raise ValueError("Expected a private local interface")
        # WSL llama-server may listen exclusively on its own eth0 address.
        output = subprocess.check_output(["/usr/bin/ip", "-j", "-4", "addr", "show"], timeout=3)
        if not any(a["local"] == host for dev in json.loads(output) for a in dev["addr_info"]):
            raise ValueError("Pi endpoint is not bound to this host's interface")
    return f"http://{'[' + host + ']' if ':' in host else host}:{parsed.port or 80}"


def configured():
    home = Path(os.environ.get("PI_CODING_AGENT_DIR") or Path.home()/".pi/agent").expanduser()
    settings = json.loads((home/"settings.json").read_bytes())
    project = Path(".pi/settings.json")
    if project.is_file():
        for key, value in json.loads(project.read_bytes()).items():
            if key in ("defaultModel", "defaultProvider", "compaction"):
                settings[key] = value
    provider, model = settings["defaultProvider"], settings["defaultModel"]
    data = json.loads((home/"models.json").read_bytes())["providers"][provider]
    models = [item for item in data["models"] if item["id"] == model]
    if len(models) != 1:
        raise ValueError("Pi default model missing or ambiguous")
    item = models[0]
    return dict(model=model, provider=provider, url=item.get("baseUrl") or data["baseUrl"],
                window=item["contextWindow"], output=item["maxTokens"],
                reserve=settings.get("compaction", {}).get("reserveTokens", 0))


def apply(args):
    config = Path(".specify/spec-slices.json")
    options = json.loads(config.read_bytes()) if config.is_file() else {}
    if not isinstance(options, dict) or set(options) - {"harness", "limit", "task_pages", "budget", "requirements", "require_task_order"}:
        raise ValueError("Invalid .specify/spec-slices.json")
    if options.get("harness") not in (None, "pi"):
        raise ValueError("Unknown harness")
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
    args.policy = budget.configure(options, args.limit)
    args.harness_floor = 0
    active = os.getenv("SPEC_SLICES_PI")
    args.origin = "llama-server"
    if args.url or not (active or options.get("harness") == "pi"):
        return
    info = json.loads(active) if active else configured()
    if not isinstance(info.get("model"), str) or not info["model"]:
        raise ValueError("Missing Pi model")
    if args.model and args.model != info["model"]:
        raise ValueError("Requested model differs from Pi")
    args.origin = "Pi session" if active else "Pi settings"
    args.url, args.model = local_url(info["url"]), info["model"]
    window, output = info["window"], info["output"]
    if any(type(n) is not int or n <= 0 for n in (window, output)):
        raise ValueError("Invalid Pi limits")
    args.window = window if args.window is None else min(window, args.window)
    reserve = info.get("reserve", 0)
    if type(reserve) is not int or reserve < 0:
        raise ValueError("Invalid Pi reserve")
    args.harness_floor = max(output + args.policy["safety_margin_tokens"], reserve)
    if args.used is None and info.get("used") is not None:
        args.used = info["used"]
