import hashlib
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from mergemultiverse.change import describe_change
from mergemultiverse.cli import app
from mergemultiverse.history import HistoryError

IDENTITY = "f6e2e1c4-93ba-4591-81ca-35c5594beabd"


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)


def test_change_provenance_tracks_exact_selected_diff(tmp_path: Path) -> None:
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "base.txt").write_text("base\n", encoding="utf-8")
    (tmp_path / "other.txt").write_text("other\n", encoding="utf-8")
    git(tmp_path, "add", "base.txt", "other.txt")
    git(tmp_path, "commit", "-m", "base")
    root = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    branch = git(tmp_path, "branch", "--show-current").decode().strip()
    root_info = describe_change(tmp_path, IDENTITY, root)
    schema_path = (Path(__file__).resolve().parents[2] / "packages" / "contracts" / "schemas"
                   / "change-description-v1.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert Draft202012Validator(schema).is_valid(json.loads(json.dumps(asdict(root_info))))
    assert root_info.git_version.startswith("git version ")
    assert root_info.parents == () and root_info.base is None
    assert root_info.affected_paths == ("base.txt", "other.txt")
    limited = describe_change(tmp_path, IDENTITY, root, limit=1)
    assert limited.affected_paths == ("base.txt",) and limited.paths_truncated
    assert limited.change_id == root_info.change_id

    git(tmp_path, "checkout", "-b", "side")
    (tmp_path / "side.txt").write_text("side\n", encoding="utf-8")
    git(tmp_path, "add", "side.txt")
    git(tmp_path, "commit", "-m", "side")
    side = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    git(tmp_path, "checkout", branch)
    (tmp_path / "main.txt").write_text("main\n", encoding="utf-8")
    git(tmp_path, "add", "main.txt")
    git(tmp_path, "commit", "-m", "main")
    first = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    git(tmp_path, "merge", "--no-ff", "--no-edit", "side")
    merge = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    (tmp_path / "base.txt").write_text("uncommitted\n", encoding="utf-8")
    before = git(tmp_path, "status", "--porcelain")
    with pytest.raises(HistoryError, match="mainline"):
        describe_change(tmp_path, IDENTITY, merge)
    identities = []
    for number, parent, name in ((1, first, "side.txt"), (2, side, "main.txt")):
        result = describe_change(tmp_path, IDENTITY, merge, mainline=number)
        patch = git(tmp_path, "diff-tree", "--binary", "--full-index", "--no-renames",
                    "--no-ext-diff", "--no-textconv", "-r", "-p", "--no-commit-id",
                    parent, merge)
        assert result.parents == (first, side) and result.base == parent
        assert result.target == merge and result.affected_paths == (name,)
        assert result.patch_sha256 == hashlib.sha256(patch).hexdigest()
        assert result.kind == "apply_commit_diff" and result.mainline == number
        identities.append(result.change_id)
    assert identities[0] != identities[1]
    cli = CliRunner().invoke(app, ["change-describe", str(tmp_path), IDENTITY, merge,
                                   "--mainline", "1"])
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["base"] == first
    assert str(tmp_path) not in cli.output
    assert git(tmp_path, "status", "--porcelain") == before
    assert (tmp_path / "base.txt").read_text(encoding="utf-8") == "uncommitted\n"


def test_change_description_rejects_invalid_selection(tmp_path: Path) -> None:
    with pytest.raises(HistoryError, match="UUID"):
        describe_change(tmp_path, "invalid", "a" * 40)
    with pytest.raises(HistoryError, match="SHA-1"):
        describe_change(tmp_path, IDENTITY, "HEAD")
    with pytest.raises(HistoryError, match="Path limit"):
        describe_change(tmp_path, IDENTITY, "a" * 40, limit=0)
    with pytest.raises(HistoryError, match="mainline"):
        describe_change(tmp_path, IDENTITY, "a" * 40, mainline=True)
