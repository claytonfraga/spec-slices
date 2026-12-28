"""Unit-scoped work orders. The Markdown queue remains the only completion authority."""
from contextlib import closing
import json
import sys

if __package__:
    from . import harness, memory, retrieval, review, units
else:
    import harness, memory, retrieval, review, units


def current(store, task, steps):
    """Walk the contiguous prefix of verified evidence, stopping at the first gap."""
    for i, step in enumerate(steps or [None], 1):
        packet = dict(task, units=len(steps))
        if step:
            packet.update(unit=f"{task['task']}.{i}", action=step[0], check=step[1])
        checkpoint = store.latest(packet)
        if not checkpoint or not checkpoint["valid"] or checkpoint["status"] != "verified":
            return packet, checkpoint
    packet["review_parent"] = True
    return packet, checkpoint


def context(args, api, folder, packet, checkpoint, store):
    harness.apply(args)
    local = args.origin != "server discovery"
    if local:
        url = args.url
        model, capacity, count = api.endpoint(url, args.model, allow_private_local=True)
    else:
        url, (model, capacity, count) = api.discover(args.url, args.model)
    window = min(capacity, args.window if args.window is not None else capacity)
    reserve = args.reserve if args.reserve is not None else window // 3
    used = args.used or 0
    if used < 0 or not 0 <= reserve < window:
        raise ValueError("Invalid context settings")
    limit = min(args.limit if args.limit is not None else 6000, window - reserve - used)
    # Never treat historical records as current verification.
    history = store.episodes(packet["task"])
    result = retrieval.build(str(folder), packet, count, limit, checkpoint, history)
    if api.endpoint(url, model, allow_private_local=local)[:2] != (model, capacity):
        raise ValueError("Model or window changed")
    return result


def run(args, api):
    if args.compact:
        return memory.compact(sys.stdin.read())
    folder = review.scope(args.feature)
    if folder is None:
        raise ValueError("No feature")
    with closing(memory.Store(str(folder))) as store:
        if args.history is not None:
            return store.search(args.history)
        args.task = "resume"
        selection = units.select(args, api, review, allow_done=args.context)
        _, _, _, task, steps = selection
        if task is None:
            return {"done": True}
        packet, checkpoint = current(store, task, steps)
        key = packet.get("unit", packet["task"])
        if args.context:
            result = context(args, api, folder, packet, checkpoint, store)
            if selection != units.select(args, api, review) or current(store, task, steps) != (packet, checkpoint):
                raise ValueError("Work order changed, retry")
            return result
        if args.expect != key or selection != units.select(args, api, review):
            raise ValueError(f"Queue changed or incorrect ID. Expected {key}. Read --context again.")
        # Parent review is a view of the final unit, not another unit identity.
        packet.pop("review_parent", None)
        if args.episode is not None:
            return store.record(packet, "active", args.episode, kind="episode")
        return store.record(packet, args.checkpoint, args.note, args.evidence, args.source)


def handle(args, parser, api):
    writing = args.checkpoint or args.episode is not None
    if (args.expect is not None) != bool(writing):
        parser.error("Use --expect ID with --checkpoint or --episode")
    if (args.note is not None) != bool(args.checkpoint) or args.source and not args.checkpoint:
        parser.error("Use --note and optional --source with --checkpoint")
    if not (writing or args.context or args.history is not None or args.compact):
        return False
    if any(v is not None for v in (args.find, args.read, args.after, args.focus, args.review_id, args.agent_workers)) or args.keep_originals:
        parser.error("Review, schedule and task selectors cannot be mixed with runtime commands")
    if args.evidence is not None and not args.checkpoint:
        parser.error("Use --evidence with --checkpoint or --task resume --after")
    if args.limit is not None and not args.context:
        parser.error("Use --limit with --context")
    if args.compact and args.feature is not None:
        parser.error("--compact only reads stdin")
    result = run(args, api)
    print(result if args.compact else json.dumps(result, ensure_ascii=False))
    return True
