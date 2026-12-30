"""Read-only policy comparison. Never infer a dependency edit or execute a check."""

from markdown_it import MarkdownIt

if __package__:
    from . import layout, schedule, task_order, units, verification
else:
    import layout, schedule, task_order, units, verification


def _compare(path, snapshot, sources, policy, preserved, review):
    trace = {}
    try:
        order = task_order.evaluate(path, *snapshot, sources.copy(), policy, trace=trace)
        decision = schedule.single(path.parent, snapshot=snapshot, projected_order=order)
    except ValueError as exc:
        # An invalid graph cannot grant work. Still explain the declarations
        # collected before preflight stopped, including both sides of cycles.
        origins = trace.get("origins", {})
        for task, deps in trace.get("pending", {}).items():
            for dep, via in deps.items():
                for origin in via:
                    origins.setdefault(task, []).append(dict(
                        reason="Declared prerequisite " + dep, origin=origin, prerequisite=dep))
        waiting = {t: ". ".join(r["reason"] for r in rows) for t, rows in origins.items()}
        return dict(eligible=[], waiting=waiting, origins=origins, diagnostic=str(exc))
    finally:
        review.extend(trace.get("review", []))
    if order and "verified" in order:
        preserved.update(verified=order["verified"], invalid=order["invalid"])
    origins = trace.get("origins", {})
    # An offline batch is a suggestion. A second candidate waiting only for
    # a worker or conflicting with the suggestion is still individually eligible.
    eligible = set(decision["eligible"])
    waiting = {t: reason for t, reason in decision["waiting"].items() if t not in eligible}
    for task in decision["active"]:
        waiting[task] = "Already reserved"
    for task, reason in waiting.items():
        if task not in origins:
            if reason.startswith("Complete predecessor "):
                source = str(path.with_name("story-schedule.json")) + "#/stories"
            elif decision["active"]:
                source = "workers.json"
            else:
                source = str(path)
            origins[task] = [dict(origin=source, reason=reason)]
    return dict(eligible=decision["eligible"], waiting=waiting, origins=origins)


def _review(sources):
    # Inspect literal edges too, including cycles that stop ordinary admission.
    milestones = set()
    for policy in sources.values():
        gates = policy.get("gates")
        if isinstance(gates, dict):
            milestones.update(gates)
        if isinstance(policy.get("final"), str):
            milestones.add(policy["final"])
    for path, policy in sources.items():
        requires = policy.get("requires")
        if not isinstance(requires, dict):
            continue
        for task, deps in requires.items():
            if task in milestones or not isinstance(deps, list):
                continue
            for dep in deps:
                if isinstance(dep, str) and dep in milestones:
                    yield dict(task=task, prerequisite=dep, origin=f"{path}#/requires/{task}",
                               reason="Confirm milestone is required at start or document a narrower "
                                      "increment check and retain the milestone at acceptance.")


def preview(path):
    sources, original = task_order.policies(path.parent)
    file = path.with_name("task-order.json")
    raw = layout.read(path)
    records = list(units.items(raw, MarkdownIt("commonmark").enable("table"), path))
    snapshot = raw, records
    plan = verification.plan(path.parent)
    checks = {unit: [step["id"] for step in commands]
              for unit, commands in (plan or {}).get("units", {}).items()}
    preserved = dict(checked=[t for t, status, *_ in records if status.lower() == "x"],
                     increment_checks=checks, plan_sha256=plan and plan["sha256"])
    review = list(_review(sources))
    before = _compare(path, snapshot, sources, original, preserved, review)
    proposed = original
    if "flexible" in original or original.get("mode") == "strict":
        field = "flexible" if "flexible" in original else "mode"
        review.append(dict(origin=f"{file}#/{field}",
                           reason="Retain explicit order. Obtain approval before changing it to pull."))
    elif "selection" not in original and original.get("mode", "pull") == "pull":
        proposed = dict(original, version=1, mode="pull", selection="assisted")
    after = before
    if proposed != original:
        projected = sources.copy()
        projected[file] = proposed
        after = _compare(path, snapshot, projected, proposed, preserved, review)
    for state in (before, after):
        if "diagnostic" in state:
            issue = dict(origin=str(path), reason=state["diagnostic"])
            if issue not in review:
                review.append(issue)
    return dict(scope=str(path), before=before, after=after, proposed_policy=proposed,
                preserved=preserved, review=review)
