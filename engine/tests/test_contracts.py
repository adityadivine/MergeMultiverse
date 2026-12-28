import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2] / "packages" / "contracts"


def test_shared_capabilities_contract() -> None:
    schema = json.loads((ROOT / "schemas/capabilities-v1.json").read_text(encoding="utf-8"))
    example = json.loads((ROOT / "examples/capabilities-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid(example)
    assert not validator.is_valid({**example, "schemaVersion": "2.0.0"})
    assert not validator.is_valid({**example, "capabilities": ["history", "history"]})
    assert not validator.is_valid({**example, "unexpected": True})
