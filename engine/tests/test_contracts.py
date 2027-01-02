import json
from pathlib import Path

from jsonschema import Draft202012Validator

from mergemultiverse.universe import UniversePlan, UniversePlanV2, load_universe_plan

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


def test_universe_plan_contract_matches_engine_encoding() -> None:
    schema = json.loads((ROOT / "schemas/universe-plan-v1.json").read_text(encoding="utf-8"))
    example = json.loads((ROOT / "examples/universe-plan-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid(example)
    operations = example["operations"]
    plan = UniversePlan(example["repository_id"], example["base"],
                        tuple(item["commit"] for item in operations), example["reference"],
                        tuple((item["commit"], item["mainline"]) for item in operations
                              if "mainline" in item))
    assert json.loads(plan.canonical_bytes()) == example
    assert plan.canonical_bytes().decode("ascii") == json.dumps(
        example, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    vector = json.loads((ROOT / "examples/universe-plan-v1-vector.json").read_text(
        encoding="utf-8"
    ))
    assert plan.canonical_bytes().decode("ascii") == vector["canonical"]
    assert plan.identity == vector["sha256"]
    assert UniversePlan.from_json(json.dumps(example).encode()).identity == vector["sha256"]
    assert [(op.kind, op.commit, op.mainline) for op in plan.operations] == [
        ("apply_commit_diff", operations[0]["commit"], None),
        ("apply_commit_diff", operations[1]["commit"], 2),
    ]
    assert not validator.is_valid({**example, "version": "2"})
    assert not validator.is_valid({**example, "base": "A" * 40})
    assert not validator.is_valid({**example, "operations": [{**operations[0], "mainline": 0}]})
    assert not validator.is_valid({**example, "operations": operations * 16})


def test_shared_change_description_contract() -> None:
    schema = json.loads((ROOT / "schemas/change-description-v1.json").read_text(encoding="utf-8"))
    example = json.loads((ROOT / "examples/change-description-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid(example)
    assert not validator.is_valid({**example, "version": "2"})
    assert not validator.is_valid({**example, "patch_sha256": "a" * 63})
    assert not validator.is_valid({**example, "affected_paths": ["a"] * 1001})


def test_shared_universe_result_contract() -> None:
    schema = json.loads((ROOT / "schemas/universe-result-v1.json").read_text(encoding="utf-8"))
    example = json.loads((ROOT / "examples/universe-result-v1.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid(example)
    assert not validator.is_valid({**example, "status": "conflict"})
    assert not validator.is_valid({**example, "commit": None})
    assert not validator.is_valid({**example, "version": "2"})


def test_shared_v2_plan_contract_matches_engine() -> None:
    schema = json.loads((ROOT / "schemas/universe-plan-v2.json").read_text(encoding="utf-8"))
    example = json.loads((ROOT / "examples/universe-plan-v2.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid(example)
    plan = load_universe_plan(json.dumps(example).encode())
    assert isinstance(plan, UniversePlanV2)
    assert json.loads(plan.canonical_bytes()) == example
    assert not validator.is_valid({**example, "version": "1"})
    assert not validator.is_valid({**example, "operations": [{"kind": "apply_patch"}]})
    assert not validator.is_valid({**example, "operations": [{"kind": "apply_patch",
                                                               "patch_base64": "!"}]})
    patch = example["operations"][1]
    source = {"provider": "github", "verification": "user_asserted", "owner": "example",
              "repository": "repo", "number": 1, "base": "a" * 40, "head": "b" * 40}
    operation = {**patch, "kind": "apply_pull_request_patch", "pull_request": source}
    pr_example = {**example, "operations": [operation]}
    assert validator.is_valid(pr_example)
    parsed = load_universe_plan(json.dumps(pr_example).encode())
    assert json.loads(parsed.canonical_bytes()) == pr_example
    source["verification"] = "verified"
    assert not validator.is_valid(pr_example)
    source["verification"] = "user_asserted"
    operation["kind"] = "apply_squashed_pull_request"
    assert validator.is_valid(pr_example)
    squashed = load_universe_plan(json.dumps(pr_example).encode())
    assert json.loads(squashed.canonical_bytes()) == pr_example
    series = {**example, "operations": [{"kind": "apply_commit_series",
                                         "commits": [{"commit": "b" * 40}]}]}
    assert validator.is_valid(series)
    parsed_series = load_universe_plan(json.dumps(series).encode())
    assert json.loads(parsed_series.canonical_bytes()) == series
