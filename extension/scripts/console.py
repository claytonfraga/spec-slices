"""Report activity without mixing diagnostics with machine-readable output."""
import sys


def operation(args):
    if getattr(args, "budget", False):
        return "Resolve budget"
    if getattr(args, "assess", False):
        return "Assess specification size"
    if getattr(args, "task", None):
        return f"Task {args.task}"
    if args.review:
        return "Build review"
    if args.map is not None:
        return "Locate references"
    if args.page is not None:
        return f"Read page {args.page}"
    if args.status:
        return "Check delivery"
    if args.read is not None:
        return "Read matches"
    if args.find is not None:
        return "Find matches"
    return "Sync documents"


class Console:
    def __init__(self, args):
        self.quiet = args.quiet
        if args.restore:
            self("Restore documents | Offline")
            return
        self(f"{operation(args)} | Connecting to context source...")

    def __call__(self, message):
        if not self.quiet:
            safe = "".join(c if c.isprintable() else "?" for c in message)
            print(f"Spec Slices | {safe}", file=sys.stderr, flush=True)

    def done(self, result, hint=None):
        sys.stdout.flush()
        self(f"Done | {result}")
        if hint:
            self(f"Next | {hint}")
