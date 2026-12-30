"""Typed gate evaluation shared by unit verification and the offline CI entry point."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET

if __package__:
    from . import layout
else:
    import layout

SCHEMA = "spec-slices/gate-receipt/v1"
JUNIT_ENV = "SPEC_SLICES_GATE_JUNIT"
MAX_XML = 2 * 1024 * 1024
MAX_RECEIPT = 256 * 1024
ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,79}")
RECEIPT_ID = re.compile(r"verify-[a-z0-9_]{8}")


def exit_code(status):
    """Stable gate-only exit codes. Legacy commands retain their exits."""
    return {
        "passed": 0,
        "invalid_plan": 2,
        "unapproved_plan": 2,
        "invalid_receipt": 2,
        "incomplete": 3,
        "stale": 4,
        "changed_inputs": 4,
    }.get(status, 1)


class CriterionMismatch(ValueError):
    """The approved criterion no longer identifies one line of its source."""


def path(name):
    p = Path(name)
    if p.is_absolute() or not p.parts or ".." in p.parts:
        raise ValueError("Criterion source must be project-relative")
    return layout.safe(p)


def typed(commands):
    return any("criterion" in command for command in commands)


def validate(command):
    if "criterion" not in command and "junit" not in command:
        return
    criterion, junit = command.get("criterion"), command.get("junit")
    if not isinstance(criterion, dict) or set(criterion) != {"id", "source", "text"}:
        raise ValueError("Typed checks require criterion id, source and text")
    key, source, text = (criterion[k] for k in ("id", "source", "text"))
    if (not isinstance(key, str) or not ID.fullmatch(key)
            or not isinstance(source, str) or not source.endswith(".md")
            or not isinstance(text, str) or not 1 <= len(text) <= 4096
            or any(c in text for c in ("\r", "\n", "\0"))
            or not re.search(r"(?<![\w.-])" + re.escape(key) + r"(?![\w.-])", text)):
        raise ValueError("Invalid typed criterion")
    path(source)
    if not command.get("inputs"):
        raise ValueError("Typed checks require declared verification inputs")
    if not isinstance(junit, dict) or set(junit) != {"required_cases", "min_passed"}:
        raise ValueError("Typed checks require junit required_cases and min_passed")
    cases, minimum = junit["required_cases"], junit["min_passed"]
    if (type(minimum) is not int or not 1 <= minimum <= 10000
            or not isinstance(cases, list) or not 1 <= len(cases) <= 256
            or any(not isinstance(case, str) or not 1 <= len(case) <= 255
                   or not all(case.split("#")) or case.count("#") != 1
                   or any(ord(c) < 32 for c in case) for case in cases)
            or len(set(cases)) != len(cases)):
        raise ValueError("Invalid JUnit case requirements")


def bindings(commands):
    matched = {}
    for command in commands:
        criterion = command.get("criterion")
        if criterion is None:
            continue
        source = path(criterion["source"])
        try:
            lines = layout.read(source).decode().splitlines()
        except (OSError, UnicodeError) as error:
            raise CriterionMismatch("Unavailable criterion source") from error
        text = criterion["text"]
        if lines.count(text) != 1:
            raise CriterionMismatch(f"Criterion {criterion['id']} is missing, changed or ambiguous")
        matched[command["id"]] = {
            "id": criterion["id"], "source": criterion["source"],
            "sha256": sha256(text.encode()).hexdigest(),
        }
    return matched


def bound_state(unit, snapshot):
    _, plan, selected, inputs, criteria, _ = snapshot
    _, _, task, steps = selected
    # Checkbox state is tracked by the host. A subsequent checkbox-only edit
    # does not invalidate the verification of the same underlying task.
    definition = re.sub(r"(\[)[ xX](\])", r"\1 \2", task["original"], count=1)
    serial = json.dumps({"task": task["task"], "text": definition, "steps": steps},
                        ensure_ascii=False, sort_keys=True).encode()
    return {
        "unit": unit,
        "plan_sha256": plan["sha256"],
        "definition_sha256": sha256(serial).hexdigest(),
        "criteria": criteria,
        "inputs": inputs,
    }


def read_bounded(file, maximum):
    # Refuse symlinks, devices and FIFOs. The private attempt directory is
    # required independently by the caller.
    if not stat.S_ISREG(file.lstat().st_mode):
        raise ValueError("Expected a regular file")
    fd = os.open(file, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Expected a regular file")
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Verification artifact exceeds size limit")
    return data


def _auxiliary(element):
    if element.tag in ("system-out", "system-err") and len(element) == 0:
        return
    if element.tag == "properties" and all(child.tag == "property" and len(child) == 0
                                           for child in element):
        return
    raise ValueError("Unexpected JUnit structure")


def _testcase(element, cases):
    namespace, name = element.get("classname"), element.get("name")
    if not namespace or not name or "#" in namespace or "#" in name:
        raise ValueError("JUnit testcase requires an unambiguous classname and name")
    identity = namespace + "#" + name
    if identity in cases:
        raise ValueError("Duplicate JUnit testcase identity")
    if (element.get("status") not in (None, "run", "passed", "success")
            or element.get("result") not in (None, "completed", "passed", "success")):
        raise ValueError("Ambiguous JUnit testcase outcome attributes")
    outcomes = []
    for child in element:
        if child.tag in ("failure", "error", "skipped") and len(child) == 0:
            outcomes.append(child.tag)
        else:
            _auxiliary(child)
    if len(outcomes) > 1:
        raise ValueError("Conflicting JUnit testcase outcomes")
    outcome = outcomes[0] if outcomes else "passed"
    cases[identity] = outcome
    return outcome


def _suite(element, cases, depth=0):
    if depth > 32 or element.tag not in ("testsuite", "testsuites"):
        raise ValueError("Invalid JUnit suite structure")
    totals = dict(tests=0, failures=0, errors=0, skipped=0)
    for child in element:
        if child.tag == "testsuite":
            for key, count in _suite(child, cases, depth + 1).items():
                totals[key] += count
        elif child.tag == "testcase" and element.tag == "testsuite":
            outcome = _testcase(child, cases)
            totals["tests"] += 1
            if outcome != "passed":
                totals[{"failure": "failures", "error": "errors", "skipped": "skipped"}[outcome]] += 1
        else:
            _auxiliary(child)
    for key, count in totals.items():
        declared = element.get(key)
        if declared is not None and (not re.fullmatch(r"[0-9]{1,8}", declared) or int(declared) != count):
            raise ValueError("JUnit suite totals disagree with testcase outcomes")
    return totals


def evaluate_junit(file, contract):
    """Evaluate a fresh report using an explicit JUnit subset."""
    try:
        data = read_bounded(file, MAX_XML)
        xml = data.decode("utf-8-sig")
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.IGNORECASE):
            raise ValueError("DTD and entities are prohibited")
        document = ET.fromstring(xml)
        cases = {}
        totals = _suite(document, cases)
    except FileNotFoundError:
        return {"status": "incomplete", "reason": "missing_report"}
    except (OSError, ValueError, ET.ParseError):
        return {"status": "incomplete", "reason": "invalid_report"}

    required = {case: cases.get(case, "missing") for case in contract["required_cases"]}
    failed = totals["failures"] + totals["errors"]
    skipped = totals["skipped"]
    passed = totals["tests"] - failed - skipped
    status = ("failed" if failed else "incomplete" if passed < contract["min_passed"] or
              any(value != "passed" for value in required.values()) else "passed")
    return {
        "status": status, "format": "junit", "name": file.name,
        "sha256": sha256(data).hexdigest(), "required": required,
        "passed": passed, "failed": failed, "skipped": skipped,
    }


def result(unit, status, **fields):
    return {"schema": SCHEMA, "unit": unit, "status": status, **fields}


def read_receipt(root, token, unit):
    if not RECEIPT_ID.fullmatch(token):
        raise ValueError("Invalid receipt ID")
    folder = root / token
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected a private receipt directory")
    if os.name == "posix" and folder.stat().st_mode & 0o077:
        raise ValueError("Receipt directory must be private")
    receipt = json.loads(read_bounded(folder / "result.json", MAX_RECEIPT))
    if (not isinstance(receipt, dict) or receipt.get("schema") != SCHEMA
            or receipt.get("receipt_id") != token or receipt.get("unit") != unit):
        raise ValueError("Invalid receipt identity")
    return receipt


def reuse(root, token, current, commands, receipt=None):
    """Reconfirm a successful local receipt without repeating any command."""
    unit = current["unit"]
    if not RECEIPT_ID.fullmatch(token):
        return result(unit, "invalid_receipt", reason="invalid_receipt_id")
    folder = root / token
    try:
        if receipt is None:
            receipt = read_receipt(root, token, unit)
        if receipt.get("status") != "passed":
            return result(unit, "invalid_receipt", reason="not_a_successful_receipt")
        if receipt.get("binding") != current:
            return result(unit, "stale", reason="changed_binding", receipt_id=token,
                          verified_revision=receipt.get("revision"))
        checks = receipt["checks"]
        if (not isinstance(checks, list) or len(checks) != len(commands)
                or any(not isinstance(check, dict) or check.get("id") != command["id"]
                       or check.get("status") != "passed" or check.get("exit_code") != 0
                       for command, check in zip(commands, checks))):
            raise ValueError("Receipt does not describe passed commands")
        for command, check in zip(commands, checks):
            if "junit" not in command:
                continue
            expected = check.get("evidence")
            actual = evaluate_junit(folder / (command["id"] + ".junit.xml"), command["junit"])
            if actual["status"] != "passed" or actual != expected:
                return result(unit, "stale", reason="changed_artifact", receipt_id=token)
        return dict(receipt, reused=True, executed=0)
    except (OSError, ValueError, KeyError, TypeError):
        return result(unit, "invalid_receipt", reason="unavailable_or_malformed_receipt")


def _index(root, unit):
    # Hash IDs so that differently cased IDs stay distinct on every filesystem.
    return root / ("latest-" + sha256(unit.encode()).hexdigest() + ".json")


def remember(root, unit, token, receipt=None):
    """Invalidate an earlier pass before launch, including on interruption."""
    path = _index(root, unit)
    digest = _digest(receipt) if receipt is not None else None
    with NamedTemporaryFile(mode="w", dir=root, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump({"receipt_id": token, "sha256": digest}, stream)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _digest(receipt):
    return sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()


def enroll(root, receipt):
    """Only an explicit --gate-unit --receipt may enroll a pre-index receipt."""
    unit, token = receipt["unit"], receipt["receipt_id"]
    path = _index(root, unit)
    if path.exists() or path.is_symlink():
        if latest(root, unit) != receipt:
            raise ValueError("A later verification supersedes this receipt")
        return

    # Legacy receipts lack a per-unit index. Require a uniquely latest result,
    # including failed attempts. Do not write during a migration preview.
    timestamp = (root / token / "result.json").stat().st_mtime_ns
    for candidate in root.glob("verify-*"):
        if candidate.name == token or candidate.is_symlink() or not RECEIPT_ID.fullmatch(candidate.name):
            continue
        report = candidate / "result.json"
        if report.is_file() and report.stat().st_mtime_ns >= timestamp:
            previous = json.loads(read_bounded(report, MAX_RECEIPT))
            if not isinstance(previous, dict) or previous.get("unit") == unit:
                raise ValueError("Cannot establish the latest verification")
    remember(root, unit, token, receipt)


def latest(root, unit):
    path = _index(root, unit)
    index = json.loads(read_bounded(path, 512))
    if not isinstance(index, dict) or not isinstance(index.get("receipt_id"), str):
        raise ValueError("Invalid verification index")
    receipt = read_receipt(root, index["receipt_id"], unit)
    if index.get("sha256") != _digest(receipt):
        raise ValueError("Interrupted verification or changed receipt")
    return receipt


def corresponding_revision(receipt, head):
    """A disjoint descendant is acceptable only alongside an exact binding."""
    base = receipt.get("revision")
    if "revision" not in receipt:
        return False
    if base is None or head is None:
        # Standalone (non-Git) projects still have the complete content binding.
        cwd = Path.cwd()
        return base is head and not any((d / ".git").is_file() or (d / ".git/HEAD").exists()
                                        for d in (cwd, *cwd.parents))
    if not isinstance(base, str) or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", base):
        return False
    if head == base:
        return True
    try:
        process = subprocess.run(["git", "merge-base", "--is-ancestor", base, head],
                                 capture_output=True, timeout=5)
        return process.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
