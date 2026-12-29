"""Compute one per-slot context budget for a CLI invocation."""
from decimal import Decimal
import json

DEFAULTS = {
    "slice_ratio": 0.03, "min_slice_tokens": 600, "max_slice_tokens": 2400,
    "reserve_ratio": 0.15, "min_reserve_tokens": 1024, "max_reserve_tokens": 4096,
    "safety_margin_tokens": 2048, "respect_harness_reserve": True,
}


def configure(options, override):
    raw = options.get("budget", {})
    if not isinstance(raw, dict) or set(raw) - DEFAULTS.keys() - {"mode"}:
        raise ValueError("Invalid budget fields")
    limit = options.get("limit")
    if "limit" in options and (type(limit) is not int or limit <= 0):
        raise ValueError("Invalid page limit")
    mode = raw.get("mode", "fixed" if limit is not None else "percent")
    if mode not in ("percent", "fixed"):
        raise ValueError("Expected budget mode fixed or percent")
    cfg = dict(DEFAULTS, **raw)
    for name in ("slice", "reserve"):
        ratio = cfg[name + "_ratio"]
        low, high = cfg["min_" + name + "_tokens"], cfg["max_" + name + "_tokens"]
        if type(ratio) not in (float, int) or not 0 < ratio < 1:
            raise ValueError("Expected a ratio strictly between zero and one")
        if type(low) is not int or type(high) is not int or not 0 < low <= high:
            raise ValueError(f"Invalid {name} token bounds")
    if sum(Decimal(str(cfg[key])) for key in ("slice_ratio", "reserve_ratio")) >= 1:
        raise ValueError("Budget ratios must sum to less than one")
    margin = cfg["safety_margin_tokens"]
    if type(margin) is not int or margin < 0 or cfg["respect_harness_reserve"] is not True:
        raise ValueError("Expected a nonnegative safety margin and respect_harness_reserve=true")
    if override is not None:
        if override < 1:
            raise ValueError("Expected positive --limit")
        mode, limit = "fixed", override
    return dict(cfg, mode=mode, limit=limit or 1800)


def proportional(window, cfg, name):
    value = int(window * Decimal(str(cfg[name + "_ratio"])))
    return max(cfg["min_" + name + "_tokens"], min(value, cfg["max_" + name + "_tokens"]))


class ContextPressure(ValueError):
    def __init__(self, context):
        self.context = context
        super().__init__(
            "Insufficient context: effective_ctx={effective_ctx}, used_tokens={used_tokens}, "
            "reserve_budget={reserve_budget}, available={available}, minimum={minimum}".format(**context)
        )


def resolve(args, capacity, previous=None):
    cfg = args.policy
    previous = previous or {}
    used = args.used if args.used is not None else previous.get("used")
    if type(capacity) is not int or capacity <= 0 or (used is not None and (type(used) is not int or used < 0)):
        raise ValueError("Invalid slot context or used tokens")
    client = args.window
    window = min(capacity, previous.get("window", capacity), client if client is not None else capacity)
    if window < 1 or (args.reserve is not None and args.reserve < 0):
        raise ValueError("Invalid context settings")
    fixed = cfg["mode"] == "fixed"
    if fixed:
        target = cfg["limit"]
        reserve = args.reserve if args.reserve is not None else args.harness_floor or window // 3
    else:
        target = proportional(window, cfg, "slice")
        reserve = proportional(window, cfg, "reserve")
        if args.reserve is not None:
            reserve = args.reserve
    reserve = max(reserve, args.harness_floor, previous.get("reserve", 0))
    remaining = window - reserve - (used or 0)
    # Keep a strict one-token gap even when the requested slice fits exactly.
    room = remaining - 1
    minimum = 1 if fixed else cfg["min_slice_tokens"]
    if room < minimum:
        raise ContextPressure(dict(effective_ctx=window, used_tokens=used, reserve_budget=reserve,
                                   available=room, minimum=minimum))
    limit = min(target, room, previous.get("limit", target))
    factor = "fixed" if fixed else "percent"
    if not fixed and target in (cfg["min_slice_tokens"], cfg["max_slice_tokens"]):
        factor = "floor" if target == cfg["min_slice_tokens"] else "ceiling"
    if limit < target:
        factor = "remaining" if limit == room else "review"
    result = dict(mode=cfg["mode"], server_slot_ctx=capacity, client_ctx=client,
                effective_ctx=window, used_tokens=used, reserve_budget=reserve,
                slice_budget=limit, available_ctx=remaining if used is not None else None,
                limiting_factor=factor, harness_reserve=args.harness_floor)
    if getattr(args, "portable", False):
        result.update(server_slot_ctx=None, harness=args.origin, model=args.model, tokenizer=args.tokenizer)
    if getattr(args, "effort", None):
        result["reasoning_effort"] = args.effort
    return result


def report(args, capacity, progress, previous=None):
    result = resolve(args, capacity, previous)
    progress("Budget | " + json.dumps(result, separators=(",", ":")))
    return result
