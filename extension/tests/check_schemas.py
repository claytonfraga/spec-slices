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


verify("context",
       [dict(model="remote", window=8192, used=0),
        dict(model="local", window=32768, used=None, reserve=2048, output=1024, harness="host")],
       [dict(model="remote", window=0), dict(model="remote", window=8192, used=-1),
        dict(model=" ", window=8192), dict(model="remote", window=8192, unknown=1)])
