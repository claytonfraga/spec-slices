"""Check packaging contracts in CI. No JSON Schema dependency at runtime."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator


def verify(name, valid, invalid):
    schema = json.loads((Path(__file__).resolve().parents[1] / (name + ".schema.json")).read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for obj in valid:
        validator.validate(obj)
    for obj in invalid:
        if validator.is_valid(obj):
            raise AssertionError(obj)


story = dict(story="US10", tasks=["T101", "T102"], paths=["src/"], depends_on=[])
entry = dict(paths=["a.py"], reads=["model.md"], resources=["db"], priority=3, exclusive=False)
policy = dict(enabled=True, stories=[dict(story, task_scopes={"T101": entry})])
verify("story-schedule", [policy, dict(policy, max_workers=1), dict(enabled=False)],
       [dict(enabled=True), dict(policy, max_workers=0), dict(policy, max_workers=True),
        dict(policy, stories=[dict(story, task_scopes={"T102": {"write": []}})]),
        dict(policy, stories=[dict(story, tasks=["T101", "T101"])])])
verify("context", [dict(model="remote", window=8192, used=0, isolated_workers=3),
                   dict(available_workers=0, occupied_workers=2, infrastructure_workers=2)],
       [dict(isolated_workers=False), dict(available_workers=-1), dict(unknown=1)])
assisted = dict(version=1, mode="pull", selection="assisted")
verify("task-order", [dict(version=1), dict(assisted, requires={"T105": []})],
       [dict(assisted, mode="strict"), dict(assisted, flexible=[]),
        dict(assisted, selection="other"), dict(version=1, selection="assisted")])
