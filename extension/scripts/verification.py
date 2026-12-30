"""Run locally approved unit checks without invoking a model or shell."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import subprocess
from tempfile import NamedTemporaryFile, mkdtemp
from time import monotonic

if __package__:
    from . import gate, layout, units, profiles, recovery, task_order
else:
    import gate, layout, units, profiles, recovery, task_order

UNIT = re.compile(r"(?:S[0-9]+|T[0-9]+[A-Za-z]*(?:-[A-Za-z0-9]+)*)(?:\.[1-9][0-9]*)?")
MAX_SECONDS = 300


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key in unit-checks.json")
    return result


def plan(folder):
    path = layout.safe(folder / "unit-checks.json")
    if not path.exists():
        return None
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("unit-checks.json exceeds 64 KiB")
    checks = json.loads(raw, object_pairs_hook=_object)
    if not isinstance(checks, dict) or not checks:
        raise ValueError("Expected a nonempty mapping of unit IDs in unit-checks.json")
    for unit, commands in checks.items():
        if unit.startswith("S") and not profiles.reader(folder):
            raise ValueError(f"Unknown unit format: {unit}")
        if not UNIT.fullmatch(unit) or not isinstance(commands, list) or not 1 <= len(commands) <= 8:
            raise ValueError(f"Expected 1 to 8 checks for a unit ID: {unit}")
        names = set()
        budget = 0
        for command in commands:
            if not isinstance(command, dict) or set(command) - {"id", "argv", "timeout", "cwd", "inputs", "criterion", "junit"}:
                raise ValueError(f"Invalid check fields for {unit}")
            name, argv = command.get("id"), command.get("argv")
            timeout, cwd = command.get("timeout", 30), command.get("cwd", ".")
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name)
                    or name in names or not isinstance(argv, list) or not argv
                    or any(not isinstance(arg, str) or "\0" in arg for arg in argv) or not argv[0]
                    or type(timeout) is not int or not 1 <= timeout <= MAX_SECONDS
                    or not isinstance(cwd, str) or not cwd or "\0" in cwd):
                raise ValueError(f"Invalid check for {unit}")
            _directory(cwd)
            inputs = command.get("inputs", [])
            if not isinstance(inputs, list) or any(not isinstance(path, str) for path in inputs):
                raise ValueError(f"Invalid declared check inputs for {unit}")
            for input_name in inputs:
                _directory(input_name)
            gate.validate(command)
            names.add(name)
            budget += timeout
        if budget > MAX_SECONDS:
            raise ValueError(f"Checks for {unit} exceed the total timeout budget")
    return {"path": str(path), "sha256": sha256(raw).hexdigest(), "units": checks}


def _directory(name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Check cwd must be project-relative")
    return layout.safe(path)


def _cancel(_number, _frame):
    raise KeyboardInterrupt


def _execute(command, log, junit=None):
    cwd = _directory(command.get("cwd", "."))
    env = None if junit is None else dict(os.environ, **{gate.JUNIT_ENV: str(junit)})
    with log.open("xb") as stream:
        try:
            process = subprocess.Popen(command["argv"], cwd=cwd, stdin=subprocess.DEVNULL,
                                       stdout=stream, stderr=subprocess.STDOUT, env=env,
                                       start_new_session=os.name == "posix")
        except OSError as exc:
            stream.write(str(exc).encode(errors="replace"))
            return "launch_error", None
        try:
            code = process.wait(timeout=command.get("timeout", 30))
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait()
            if isinstance(exc, KeyboardInterrupt):
                raise
            return "timeout", None
    return ("passed" if code == 0 else "failed"), code


def state_directory(feature, *, create):
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    if not root.is_absolute():
        raise ValueError("Expected an absolute XDG_STATE_HOME")
    root = root / "spec-slices-verification"
    key = sha256(os.fsencode(Path.cwd()) + b"\0" + os.fsencode(feature)).hexdigest()
    folder = root / key
    for directory in (root, folder):
        if directory.is_symlink():
            raise ValueError("Unsafe verification state path")
        if create:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.exists() and (not directory.is_dir() or
                                   os.name == "posix" and directory.stat().st_mode & 0o077):
            raise ValueError("Expected a private verification state directory (mode 0700)")
    return folder


def approved(feature):
    file = state_directory(feature, create=False) / "approved"
    if file.is_symlink():
        raise ValueError("Unsafe verification approval")
    return file.read_text(encoding="ascii").strip() if file.is_file() else None


def require_approval(config, feature):
    if config["sha256"] != approved(feature):
        raise ValueError("Inspect --check-plan and approve its SHA256 locally with --approve-checks")


def approve(feature, digest):
    folder = state_directory(feature, create=True)
    with NamedTemporaryFile(mode="w", encoding="ascii", dir=folder, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(digest + "\n")
    try:
        temporary.replace(folder / "approved")
    finally:
        temporary.unlink(missing_ok=True)


def _inputs(commands, evidence=None):
    files = {name for step in commands for name in step.get("inputs", [])}
    if evidence is not None:
        files.add(evidence)
    return {name: recovery._file_hash(_directory(name)) for name in sorted(files)}


def snapshot(args, api, review, feature, config, unit, selected, evidence=None):
    def read():
        revision = recovery.revision()
        hashes = _inputs(config["units"][unit], evidence)
        criterion = gate.bindings(config["units"][unit])
        approval = approved(feature)
        return revision, plan(feature), units.select(args, api, review), hashes, criterion, approval

    before = read()
    if before[1:3] != (config, selected) or before[5] != config["sha256"]:
        raise ValueError("Work order or verification plan changed, retry")
    return before, read


def run(config, unit, feature, before, snapshot, *, handoff=None):
    folder = Path(mkdtemp(prefix="verify-", dir=state_directory(feature, create=True)))
    commands = config["units"][unit]
    strict = gate.typed(commands)
    if strict:
        gate.remember(folder.parent, unit, folder.name)
    steps = []
    status = "passed"
    # Pi can send SIGTERM when a verification is cancelled.
    previous = signal.signal(signal.SIGTERM, _cancel)
    try:
        for command in commands:
            if status != "passed":
                steps.append({"id": command["id"], "status": "not_run"})
                continue
            log = folder / (command["id"] + ".log")
            start = monotonic()
            junit = folder / (command["id"] + ".junit.xml") if "junit" in command else None
            status, code = _execute(command, log, junit)
            with log.open("rb") as stream:
                stream.seek(max(0, log.stat().st_size - 32768))
                tail = stream.read().decode(errors="replace")
            pattern = (r"Tests run: \d+, Failures: \d+, Errors: \d+, Skipped: \d+"
                       r"|BUILD (?:SUCCESS|FAILURE)|\b\d+ (?:passed|failed|skipped|errors?)\b")
            summary = list(dict.fromkeys(re.findall(pattern, tail)))[-8:]
            step = dict(id=command["id"], status=status, exit_code=code,
                        seconds=round(monotonic() - start, 3), log=str(log), test_summary=summary)
            if junit is not None and status == "passed":
                evidence = gate.evaluate_junit(junit, command["junit"])
                status = step["status"] = evidence["status"]
                step["evidence"] = evidence
            steps.append(step)
    finally:
        signal.signal(signal.SIGTERM, previous)
    try:
        unchanged = snapshot() == before
    except (ValueError, OSError):
        unchanged = False
    if not unchanged:
        status = "changed_inputs"
    elif strict and status == "passed":
        for command, step in zip(commands, steps):
            if "junit" in command and gate.evaluate_junit(
                    folder / (command["id"] + ".junit.xml"), command["junit"]) != step["evidence"]:
                status = "stale"
                break
    result = dict(unit=unit, status=status, executed=sum("exit_code" in step for step in steps),
                  plan_sha256=config["sha256"], revision=before[0], checks=steps,
                  report=str(folder / "result.json"))
    if strict:
        result.update(schema=gate.SCHEMA, receipt_id=folder.name,
                      binding=gate.bound_state(unit, before), reused=False)
        if handoff is not None:
            result["handoff_evidence"] = handoff
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(result, stream, ensure_ascii=False)
        stream.write("\n")
    try:
        temporary.replace(folder / "result.json")
    finally:
        temporary.unlink(missing_ok=True)
    if strict:
        gate.remember(folder.parent, unit, folder.name, result)
    return result


def _bound_checks(args, api, review, feature, config, key, evidence=None):
    args.task = key
    selected = units.select(args, api, review)
    steps = selected[3]
    _, dot, index = key.partition(".")
    if (dot and int(index) > len(steps)) or (not dot and steps):
        raise ValueError("Expected an existing unit ID or an unsplit task ID")
    return snapshot(args, api, review, feature, config, key, selected, evidence)


def _gate(args, api, review):
    key = args.gate_unit
    feature = review.scope(args.feature)
    if feature is None:
        return gate.result(key, "invalid_plan", reason="missing_feature")
    config = plan(feature)
    commands = config["units"].get(key) if config else None
    if not commands or not gate.typed(commands):
        return gate.result(key, "incomplete", reason="missing_typed_checks")
    if config["sha256"] != approved(feature):
        return gate.result(key, "stale" if args.receipt is not None else "unapproved_plan",
                           reason="verification_plan_needs_approval")
    receipt = None
    evidence = None
    if args.receipt is not None:
        root = state_directory(feature, create=False)
        try:
            receipt = gate.read_receipt(root, args.receipt, key)
            evidence = receipt.get("handoff_evidence")
            if evidence is not None and (not isinstance(evidence, str)
                                         or evidence not in receipt["binding"]["inputs"]):
                raise ValueError("Invalid handoff evidence path")
        except (OSError, ValueError, KeyError, TypeError):
            return gate.result(key, "invalid_receipt", reason="unavailable_or_malformed_receipt")
    try:
        before, read = _bound_checks(args, api, review, feature, config, key, evidence)
    except (OSError, ValueError) as error:
        return gate.result(key, "stale" if args.receipt is not None else "incomplete",
                           reason="verification_binding_unavailable", detail=str(error))
    if receipt is not None:
        outcome = gate.reuse(root, args.receipt, gate.bound_state(key, before), commands, receipt)
        if outcome["status"] == "passed":
            try:
                unchanged = read() == before
            except (OSError, ValueError):
                unchanged = False
            if not unchanged:
                return gate.result(key, "stale", reason="changed_during_receipt_check")
            if task_order.policies(feature)[1].get("selection") == "assisted":
                if not gate.corresponding_revision(receipt, before[0]):
                    return gate.result(key, "stale", reason="wrong_revision")
                try:
                    gate.enroll(root, receipt)
                except (OSError, ValueError, TypeError):
                    return gate.result(key, "stale", reason="superseded_or_changed_receipt")
            outcome["current_revision"] = before[0]
        return outcome
    return run(config, key, feature, before, read)


def evaluate_gate(args, api, review):
    try:
        return _gate(args, api, review)
    except (ValueError, KeyError, OSError) as error:
        return gate.result(args.gate_unit, "invalid_plan", detail=str(error))


def manual(args, api, review):
    feature = review.scope(args.feature)
    if feature is None:
        raise ValueError("No feature")
    config = plan(feature)
    if config is None:
        raise ValueError("No unit-checks.json for this feature")
    if args.check_plan:
        return dict(config, approved=config["sha256"] == approved(feature))
    if args.approve_checks is not None:
        if args.approve_checks != config["sha256"]:
            raise ValueError("Verification plan SHA256 changed or incorrect")
        approve(feature, config["sha256"])
        return {"approved": True, "path": config["path"], "sha256": config["sha256"]}
    require_approval(config, feature)
    key = args.verify_unit
    if key not in config["units"]:
        raise ValueError(f"No configured checks for {key}")
    try:
        before, read = _bound_checks(args, api, review, feature, config, key)
    except gate.CriterionMismatch as error:
        return gate.result(key, "incomplete", reason="criterion_mismatch", detail=str(error))
    return run(config, key, feature, before, read)


def automatic(args, api, review, selected, *, reused=False, receipt_id=None):
    feature = selected[0]
    config = plan(feature)
    previous = approved(feature)
    if task_order.policies(feature)[1].get("selection") == "assisted":
        return _handoff(args, selected, config, receipt_id if reused else None)
    if config is None:
        if previous is not None:
            raise ValueError("The approved verification plan is missing")
        return None
    key = args.after
    if key in config["units"] or previous is not None:
        require_approval(config, feature)
    commands = config["units"].get(key)
    if commands is None or (reused and not gate.typed(commands)):
        return None
    try:
        before, read = snapshot(args, api, review, feature, config, key, selected, args.evidence)
    except gate.CriterionMismatch as error:
        return gate.result(key, "incomplete", reason="criterion_mismatch", detail=str(error))
    if reused:
        if not receipt_id:
            return gate.result(key, "invalid_receipt", reason="missing_typed_recovery_receipt")
        return gate.reuse(state_directory(feature, create=False), receipt_id,
                          gate.bound_state(key, before), commands)
    return run(config, key, feature, before, read, handoff=args.evidence)


def _receipts(selected, config, head, *, through=None):
    """Recheck the whole task or a prefix using the same bindings as --gate-unit."""
    feature, _, task, steps = selected
    key = task["task"]
    if not config or config["sha256"] != approved(feature):
        raise ValueError("Missing or unapproved verification plan")
    root = state_directory(feature, create=False)
    keys = [f"{key}.{i+1}" for i in range(len(steps))] or [key]
    for unit in keys:
        commands = config["units"].get(unit, [])
        if not gate.typed(commands):
            raise ValueError(f"Missing typed checks for {unit}")
        try:
            receipt = gate.latest(root, unit)
        except FileNotFoundError as error:
            raise ValueError(f"Missing verification receipt for {unit}") from error
        if not gate.corresponding_revision(receipt, head):
            raise ValueError(f"Wrong verification revision for {unit}")
        inputs = _inputs(commands, receipt.get("handoff_evidence"))
        snapshot = head, config, selected, inputs, gate.bindings(commands), config["sha256"]
        binding = gate.bound_state(unit, snapshot)
        result = gate.reuse(root, receipt["receipt_id"], binding, commands, receipt)
        if result["status"] != "passed":
            raise ValueError(f"Invalid verification receipt for {unit}: {result['reason']}")
        yield receipt
        if unit == through:
            break


def completions(folder, raw, records):
    """A checkbox alone cannot satisfy a prerequisite in an assisted queue."""
    checked = [(task, start, end) for task, status, start, end in records if status.lower() == "x"]
    verified, invalid = {}, {}
    if not checked:
        return verified, invalid
    config, definitions, head = plan(folder), units.definitions(folder), recovery.revision()
    for task, start, end in checked:
        original = raw[start:end].decode()
        try:
            steps = units.task_steps(folder, task, original, definitions)
            selected = folder, raw, dict(task=task, original=original), steps
            verified[task] = [r["receipt_id"] for r in _receipts(selected, config, head)]
        except (OSError, ValueError, TypeError) as error:
            invalid[task] = f"Verify evidence for {task}: {error}"
    return verified, invalid


def _handoff(args, selected, config, expected):
    """Accept only the supplied unit's current private receipt, never an assertion of success."""
    head = recovery.revision()
    try:
        proof = json.loads(gate.read_bounded(_directory(args.evidence), gate.MAX_RECEIPT),
                           object_pairs_hook=task_order.unique)
        for receipt in _receipts(selected, config, head, through=args.after):
            if receipt["unit"] == args.after:
                token = receipt["receipt_id"]
                reused = dict(receipt, reused=True, executed=0, current_revision=head)
                if (expected is not None and expected != token or
                        proof not in ({"receipt_id": token}, receipt, reused)):
                    break
                return reused
    except (OSError, ValueError, TypeError) as error:
        return gate.result(args.after, "incomplete", reason="invalid_evidence", detail=str(error))
    return gate.result(args.after, "stale", reason="wrong_handoff_receipt")
