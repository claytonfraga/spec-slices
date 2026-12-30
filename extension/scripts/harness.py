"""Resolve context and counting strategy for the active harness."""
if __package__:
    from . import budget, session
else:
    import budget, session

import ipaddress
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

MissingContext = session.MissingContext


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
    if options.get("harness") not in (None, "pi", "codex", "llama-server"):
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
    args.portable = False
    args.tokenizer = "llama-server"
    args.refresh = None
    args.workers = {}
    args.effort = None
    target = options.get("harness")
    codex_id = os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID")
    pi = json.loads(active) if active else None
    if active and not isinstance(pi, dict):
        raise ValueError("Invalid Pi session")
    # A nested Codex gets a new thread ID. Pi records the parent it inherited.
    native_pi = active and (not codex_id or pi.get("parentCodex", codex_id) == codex_id)
    if native_pi:
        args.refresh = lambda: session.native(json.loads(os.environ["SPEC_SLICES_PI"]), "Pi")
    elif codex_id:
        args.refresh = lambda: session.native(session.codex(), "Codex")
    elif "SPEC_SLICES_CONTEXT" in os.environ or "SPEC_SLICES_CONTEXT_FILE" in os.environ:
        args.refresh = session.snapshot
    elif target == "pi" and not args.schedule:
        info = configured()
    elif target in ("pi", "codex"):
        raise MissingContext(f"No active {target} session")
    elif args.url:
        return
    elif args.model and args.window is not None and not os.getenv("SPEC_SLICES_URL"):
        info = dict(model=args.model, window=args.window)
        args.origin = "Host parameters"
        args.portable = True
    elif os.getenv("SPEC_SLICES_URL"):
        args.url = os.getenv("SPEC_SLICES_URL")
        return
    else:
        raise MissingContext("No active model context. Supply SPEC_SLICES_CONTEXT, "
                             "SPEC_SLICES_CONTEXT_FILE, --model and --window, or --url")
    if args.refresh:
        info = args.refresh()
        args.snapshot = info
        args.workers = session.workers(info)
    if args.refresh and not native_pi:
        name = info.get("harness", "generic")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Invalid harness name")
        args.origin = name + " session"
        args.portable = "tokenizer_url" not in info
        if not args.portable:
            args.url = local_url(info["tokenizer_url"])
    elif not args.portable:
        if not isinstance(info, dict):
            raise ValueError("Invalid Pi session")
        args.origin = "Pi session" if active else "Pi settings"
        url = info.get("url", "")
        if url == "" or (isinstance(url, str) and url.startswith("https://")):
            args.portable = True
        else:
            args.url = local_url(url)
    args.effort = info.get("effort")
    if args.effort is not None and not isinstance(args.effort, str):
        raise ValueError("Invalid reasoning effort")
    if args.refresh == session.snapshot and args.workers and args.model and args.window is not None:
        info = {"model": args.model, "window": args.window, **info}
    model = info.get("model")
    if model is None or info.get("window") is None:
        raise MissingContext("Missing active harness model or context window")
    if not isinstance(model, str) or not model.strip() or (args.model and args.model != model):
        raise ValueError("Missing or mismatched harness model")
    window, output = info.get("window"), info.get("output")
    reserve, used = info.get("reserve", 0), info.get("used")
    if (type(window) is not int or window <= 0 or type(reserve) is not int or reserve < 0
            or (output is not None and (type(output) is not int or output <= 0))
            or (used is not None and (type(used) is not int or used < 0))):
        raise ValueError("Invalid harness context measurement")
    args.model = model
    args.window = window if args.window is None else min(window, args.window)
    args.capacity = window
    if not args.portable and (native_pi or not args.refresh) and output is None:
        raise MissingContext("Missing Pi output limit")
    args.harness_floor = max((output or 0) + args.policy["safety_margin_tokens"], reserve)
    if args.used is not None and args.used < 0:
        raise ValueError("Invalid usage")
    if used is not None:
        args.used = max(used, args.used or 0)
    if args.portable:
        args.tokenizer, args.count = session.counter()
