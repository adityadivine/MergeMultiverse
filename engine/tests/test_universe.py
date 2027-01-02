import json
import subprocess
from pathlib import Path
from threading import Event

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

from mergemultiverse.cli import app
from mergemultiverse.history import HistoryError
from mergemultiverse.universe import (
    ApplyCommitDiff,
    ApplyCommitSeries,
    ApplyPatch,
    MergeCommit,
    PullRequestSource,
    RevertCommitDiff,
    UniversePlan,
    UniversePlanV2,
    construct_universe,
    load_universe_plan,
)

REPOSITORY_ID = "f6e2e1c4-93ba-4591-81ca-35c5594beabd"


def check_result_contract(result: object) -> None:
    schema = (Path(__file__).resolve().parents[2] / "packages" / "contracts" / "schemas"
              / "universe-result-v1.json")
    validator = Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")))
    validator.validate(result)


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL).decode().strip()


def init(root: Path) -> str:
    git(root, "init")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    (root / "base.txt").write_text("base\n", encoding="utf-8")
    git(root, "add", "base.txt")
    git(root, "commit", "-m", "base")
    return git(root, "rev-parse", "HEAD")


def test_independent_replays_have_same_tree_and_distinct_history(tmp_path: Path) -> None:
    base = init(tmp_path)
    git(tmp_path, "checkout", "-b", "change-a")
    (tmp_path / "a.txt").write_text("A\n", encoding="utf-8")
    git(tmp_path, "add", "a.txt")
    git(tmp_path, "commit", "-m", "A")
    a = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "-b", "change-b", base)
    (tmp_path / "b.txt").write_text("B\n", encoding="utf-8")
    git(tmp_path, "add", "b.txt")
    git(tmp_path, "commit", "-m", "B")
    b = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "change-a")
    git(tmp_path, "cherry-pick", b)
    expected_tree = git(tmp_path, "rev-parse", "HEAD^{tree}")
    reference = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "change-b")
    (tmp_path / "base.txt").write_text("uncommitted\n", encoding="utf-8")
    before = git(tmp_path, "status", "--porcelain")
    ab = UniversePlan(REPOSITORY_ID, base, (a, b), reference)
    ba = UniversePlan(REPOSITORY_ID, base, (b, a), reference)
    result_ab = construct_universe(tmp_path, ab)
    result_ba = construct_universe(tmp_path, ba)
    check_result_contract(result_ab.to_portable())
    assert result_ab.status == result_ba.status == "constructed"
    assert result_ab.failure_kind is None
    assert result_ab.tree == result_ba.tree == expected_tree
    assert result_ab.commit != result_ba.commit and ab.identity != ba.identity
    assert result_ab.reference_quality == result_ba.reference_quality == "EXACT_TREE_MATCH"
    assert not result_ab.objects_persisted
    mismatch = construct_universe(tmp_path, UniversePlan(REPOSITORY_ID, base, (a, b), a))
    assert mismatch.reference_quality == "RECONSTRUCTED_WITH_LIMITATIONS"
    assert mismatch.limitation and "reference tree differs" in mismatch.limitation
    assert construct_universe(tmp_path, ab) == result_ab
    cli = CliRunner().invoke(
        app, ["universe-build", str(tmp_path), REPOSITORY_ID, base, "--change", a, "--change", b,
              "--reference", reference]
    )
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["tree"] == expected_tree
    assert json.loads(cli.output)["reference_quality"] == "EXACT_TREE_MATCH"
    assert json.loads(cli.output)["objects_persisted"] is False
    assert str(tmp_path) not in cli.output
    assert git(tmp_path, "status", "--porcelain") == before
    assert (tmp_path / "base.txt").read_text(encoding="utf-8") == "uncommitted\n"


def test_conflict_is_not_reported_as_constructed(tmp_path: Path) -> None:
    base = init(tmp_path)
    git(tmp_path, "checkout", "-b", "change-a")
    (tmp_path / "base.txt").write_text("A\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "A")
    a = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "-b", "change-b", base)
    (tmp_path / "base.txt").write_text("B\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "B")
    b = git(tmp_path, "rev-parse", "HEAD")
    result = construct_universe(tmp_path, UniversePlan(REPOSITORY_ID, base, (a, b)))
    check_result_contract(result.to_portable())
    assert result.status == "conflict"
    assert result.failure_kind == "index_conflict"
    assert result.failed_operation == 1
    assert result.tree is None and result.commit is None
    assert result.reference_quality == "UNAVAILABLE_REFERENCE"
    assert {entry.path for entry in result.conflicts} == {"base.txt"}
    assert {entry.stage for entry in result.conflicts} == {1, 2, 3}
    assert all(entry.mode == "100644" for entry in result.conflicts)
    assert all(len(entry.oid) == 40 for entry in result.conflicts)


@pytest.mark.parametrize("failure_kind", ["git_timeout", "git_output_limit"])
def test_git_resource_failures_are_not_conflicts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure_kind: str,
) -> None:
    from mergemultiverse import universe
    from mergemultiverse.history import GitOutputLimit, GitTimeout

    base = init(tmp_path)
    (tmp_path / "new.txt").write_text("new\n", encoding="utf-8")
    git(tmp_path, "add", "new.txt")
    git(tmp_path, "commit", "-m", "new")
    change = git(tmp_path, "rev-parse", "HEAD")
    actual = universe._git

    def fake_git(root: Path, *args: str, **kwargs: object) -> bytes:
        if args and args[0] == "apply":
            error = GitTimeout if failure_kind == "git_timeout" else GitOutputLimit
            raise error("synthetic failure")
        return actual(root, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(universe, "_git", fake_git)
    result = construct_universe(tmp_path, UniversePlan(REPOSITORY_ID, base, (change,)))
    check_result_contract(result.to_portable())
    assert result.status == "failed" and result.failure_kind == failure_kind
    assert result.conflicts == () and result.tree is None and result.commit is None


def test_cancellation_preserves_source_and_does_not_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mergemultiverse import universe

    repository = tmp_path / "repository"
    repository.mkdir()
    base = init(repository)
    (repository / "base.txt").write_text("dirty\n", encoding="utf-8")
    before = git(repository, "status", "--porcelain")
    cancel = Event()
    actual = universe._git

    def cancel_before_read(root: Path, *args: str, **kwargs: object) -> bytes:
        if args and args[0] == "read-tree":
            cancel.set()
        return actual(root, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(universe, "_git", cancel_before_read)
    destination = tmp_path / "universe.pack"
    result = construct_universe(repository, UniversePlan(REPOSITORY_ID, base, ()),
                                pack_path=destination, cancel=cancel)
    check_result_contract(result.to_portable())
    assert result.status == "cancelled" and result.failure_kind == "cancelled"
    assert result.tree is None and result.commit is None and not destination.exists()
    assert result.reference_quality == "UNAVAILABLE_REFERENCE"
    assert git(repository, "status", "--porcelain") == before
    assert (repository / "base.txt").read_text(encoding="utf-8") == "dirty\n"



def test_invalid_plans_are_explicit(tmp_path: Path) -> None:
    base = init(tmp_path)
    with pytest.raises(HistoryError, match="UUID"):
        UniversePlan("private/path", base, ())
    with pytest.raises(HistoryError, match="SHA-1"):
        UniversePlan(REPOSITORY_ID, "HEAD", ())
    with pytest.raises(HistoryError, match="at most 30"):
        UniversePlan(REPOSITORY_ID, base, (base,) * 31)



def test_merge_changes_are_rejected_without_guessing_a_mainline(tmp_path: Path) -> None:
    base = init(tmp_path)
    branch = git(tmp_path, "branch", "--show-current")
    git(tmp_path, "checkout", "-b", "side")
    (tmp_path / "side").write_text("side", encoding="utf-8")
    git(tmp_path, "add", "side")
    git(tmp_path, "commit", "-m", "side")
    git(tmp_path, "checkout", branch)
    (tmp_path / "main").write_text("main", encoding="utf-8")
    git(tmp_path, "add", "main")
    git(tmp_path, "commit", "-m", "main")
    git(tmp_path, "merge", "--no-ff", "--no-edit", "side")
    merge = git(tmp_path, "rev-parse", "HEAD")
    result = construct_universe(tmp_path, UniversePlan(REPOSITORY_ID, base, (merge,), merge))
    check_result_contract(result.to_portable())
    assert result.status == "unsupported"
    assert result.failure_kind == "unsupported_operation"
    assert result.reference_quality == "PARTIAL_REFERENCE"
    assert result.tree is None and result.commit is None

    first = git(tmp_path, "rev-parse", "HEAD^1")
    second = git(tmp_path, "rev-parse", "HEAD^2")
    expected = git(tmp_path, "rev-parse", "HEAD^{tree}")
    for number, parent in ((1, first), (2, second)):
        selected = UniversePlan(REPOSITORY_ID, parent, (merge,), merge, ((merge, number),))
        assert construct_universe(tmp_path, selected).tree == expected
    invalid = UniversePlan(REPOSITORY_ID, first, (merge,), merge, ((merge, 3),))
    assert construct_universe(tmp_path, invalid).status == "unsupported"
    repeated = UniversePlan(REPOSITORY_ID, base, (merge, merge), merge,
                            operation_mainlines=((1, 1), (2, 2)))
    repeated_result = construct_universe(tmp_path, repeated)
    assert repeated_result.status == "constructed"
    assert repeated_result.tree == expected
    assert repeated_result.reference_quality == "EXACT_TREE_MATCH"
    cli = CliRunner().invoke(app, [
        "universe-build", str(tmp_path), REPOSITORY_ID, base, "--change", merge,
        "--change", merge, "--reference", merge, "--operation-mainline", "1:1",
        "--operation-mainline", "2:2",
    ])
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["tree"] == expected
    plan_file = tmp_path / "plan.json"
    plan_file.write_bytes(repeated.canonical_bytes())
    from_plan = CliRunner().invoke(app, ["universe-build-plan", str(tmp_path), str(plan_file)])
    assert from_plan.exit_code == 0, from_plan.output
    assert json.loads(from_plan.output)["plan_id"] == repeated.identity
    assert json.loads(from_plan.output)["tree"] == expected


@pytest.mark.parametrize("parent", [True, False, 1.0, "1", None])
def test_mainline_rejects_non_integer_parent(parent: int) -> None:
    oid = "a" * 40
    with pytest.raises(HistoryError, match="valid mainline"):
        UniversePlan(REPOSITORY_ID, oid, (oid,), mainlines=((oid, parent),))


def test_repeated_merge_selection_is_not_ambiguous() -> None:
    oid = "a" * 40
    with pytest.raises(HistoryError, match="operation-specific"):
        UniversePlan(REPOSITORY_ID, oid, (oid, oid), mainlines=((oid, 1),))
    for indexed in (((0, 1),), ((3, 1),), ((1, 0),), ((1, 1), (1, 2)), ((True, 1),)):
        with pytest.raises(HistoryError, match="operation index"):
            UniversePlan(REPOSITORY_ID, oid, (oid, oid), operation_mainlines=indexed)
    with pytest.raises(HistoryError, match="mix"):
        UniversePlan(REPOSITORY_ID, oid, (oid,), mainlines=((oid, 1),),
                     operation_mainlines=((1, 1),))


def test_plan_import_rejects_ambiguous_or_invalid_json() -> None:
    oid = "a" * 40
    plan = UniversePlan(REPOSITORY_ID, oid, (oid, oid), operation_mainlines=((1, 1), (2, 2)))
    assert UniversePlan.from_json(plan.canonical_bytes()).identity == plan.identity
    invalid = [
        b"{}", b"{" + b" " * 65536, b'{"version":"1","version":"1"}',
        plan.canonical_bytes().replace(b'"mainline":1', b'"mainline":true'),
        plan.canonical_bytes().replace(b'"apply_commit_diff"', b'"revert"'),
        plan.canonical_bytes().replace(b'"version":"1"', b'"version":"2"'),
    ]
    for payload in invalid:
        with pytest.raises(HistoryError):
            UniversePlan.from_json(payload)


def test_root_change_replays_onto_empty_commit(tmp_path: Path) -> None:
    root = init(tmp_path)
    expected = git(tmp_path, "rev-parse", "HEAD^{tree}")
    git(tmp_path, "checkout", "--orphan", "empty")
    git(tmp_path, "rm", "-rf", ".")
    git(tmp_path, "commit", "--allow-empty", "-m", "empty")
    base = git(tmp_path, "rev-parse", "HEAD")
    result = construct_universe(tmp_path, UniversePlan(REPOSITORY_ID, base, (root,), root))
    assert result.status == "constructed"
    assert result.tree == expected
    assert result.reference_quality == "EXACT_TREE_MATCH"
    invalid = UniversePlan(REPOSITORY_ID, base, (root,), mainlines=((root, 1),))
    assert construct_universe(tmp_path, invalid).status == "unsupported"


def test_pack_contains_constructed_history_but_not_unrelated_refs(tmp_path: Path) -> None:
    repository = tmp_path / "source"
    repository.mkdir()
    base = init(repository)
    git(repository, "checkout", "-b", "selected")
    (repository / "selected.txt").write_text("selected\n", encoding="utf-8")
    git(repository, "add", "selected.txt")
    git(repository, "commit", "-m", "selected")
    change = git(repository, "rev-parse", "HEAD")
    git(repository, "checkout", "-b", "unrelated", base)
    (repository / "private.txt").write_text("unrelated private content\n", encoding="utf-8")
    git(repository, "add", "private.txt")
    git(repository, "commit", "-m", "unrelated")
    unrelated = git(repository, "rev-parse", "HEAD")
    pack = tmp_path / "universe.pack"
    result = construct_universe(repository, UniversePlan(REPOSITORY_ID, base, (change,)),
                                pack_path=pack)
    assert result.objects_persisted and result.commit not in (None, base, change)

    restored = tmp_path / "restored"
    restored.mkdir()
    git(restored, "init")
    subprocess.run(["git", "-C", str(restored), "index-pack", "--stdin"],
                   input=pack.read_bytes(), stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=True)
    assert git(restored, "rev-parse", f"{result.commit}^{{tree}}") == result.tree
    assert git(restored, "rev-parse", f"{result.commit}^1") == base
    assert git(restored, "show", f"{result.commit}:selected.txt") == "selected"
    missing = subprocess.run(["git", "-C", str(restored), "cat-file", "-e", unrelated],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    assert missing.returncode != 0


def test_pack_destination_refuses_overwrites_and_source_writes(tmp_path: Path) -> None:
    repository = tmp_path / "source"
    repository.mkdir()
    base = init(repository)
    plan = UniversePlan(REPOSITORY_ID, base, ())
    before = git(repository, "status", "--porcelain")
    with pytest.raises(HistoryError, match="outside"):
        construct_universe(repository, plan, pack_path=repository / "universe.pack")
    destination = tmp_path / "existing.pack"
    destination.write_bytes(b"unchanged")
    with pytest.raises(HistoryError, match="persist"):
        construct_universe(repository, plan, pack_path=destination)
    assert destination.read_bytes() == b"unchanged"
    link = tmp_path / "link.pack"
    link.symlink_to(destination)
    with pytest.raises(HistoryError, match="outside"):
        construct_universe(repository, plan, pack_path=link)
    assert destination.read_bytes() == b"unchanged"
    assert git(repository, "status", "--porcelain") == before


def test_replay_ignores_source_git_hooks_and_configuration(tmp_path: Path) -> None:
    base = init(tmp_path)
    (tmp_path / "next.txt").write_text("next\n", encoding="utf-8")
    git(tmp_path, "add", "next.txt")
    git(tmp_path, "commit", "-m", "next")
    change = git(tmp_path, "rev-parse", "HEAD")
    sentinel = tmp_path / "hook-ran"
    hook = tmp_path / ".git" / "malicious-fsmonitor"
    hook.write_text(f"#!/bin/sh\ntouch '{sentinel}'\n", encoding="utf-8")
    hook.chmod(0o755)
    git(tmp_path, "config", "core.fsmonitor", str(hook))
    config = (tmp_path / ".git" / "config").read_bytes()
    (tmp_path / "base.txt").write_text("dirty\n", encoding="utf-8")
    result = construct_universe(tmp_path, UniversePlan(REPOSITORY_ID, base, (change,)))
    assert result.status == "constructed"
    assert not sentinel.exists()
    assert (tmp_path / ".git" / "config").read_bytes() == config
    assert (tmp_path / "base.txt").read_text(encoding="utf-8") == "dirty\n"


def test_supplied_patch_and_commit_diff_replay_in_one_plan(tmp_path: Path) -> None:
    base = init(tmp_path)
    git(tmp_path, "checkout", "-b", "commit-change")
    (tmp_path / "commit.txt").write_text("commit\n", encoding="utf-8")
    git(tmp_path, "add", "commit.txt")
    git(tmp_path, "commit", "-m", "commit")
    change = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "-b", "patch-change", base)
    (tmp_path / "patch.txt").write_text("patch\n", encoding="utf-8")
    git(tmp_path, "add", "patch.txt")
    git(tmp_path, "commit", "-m", "patch")
    patch_commit = git(tmp_path, "rev-parse", "HEAD")
    patch = subprocess.check_output([
        "git", "-C", str(tmp_path), "diff-tree", "--binary", "--full-index", "--no-renames",
        "--no-ext-diff", "--no-textconv", "-r", "-p", "--no-commit-id", base, patch_commit,
    ])
    git(tmp_path, "checkout", "commit-change")
    git(tmp_path, "cherry-pick", patch_commit)
    reference = git(tmp_path, "rev-parse", "HEAD")
    expected_tree = git(tmp_path, "rev-parse", "HEAD^{tree}")
    (tmp_path / "base.txt").write_text("dirty\n", encoding="utf-8")
    before = git(tmp_path, "status", "--porcelain")
    plan = UniversePlanV2(REPOSITORY_ID, base, (ApplyCommitDiff(change), ApplyPatch(patch)),
                          reference)
    assert load_universe_plan(plan.canonical_bytes()) == plan
    result = construct_universe(tmp_path, plan)
    assert result.status == "constructed" and result.tree == expected_tree
    assert result.reference_quality == "EXACT_TREE_MATCH"
    assert construct_universe(tmp_path, plan) == result
    source = PullRequestSource("example", "repository", 42, base, patch_commit)
    pr_plan = UniversePlanV2(REPOSITORY_ID, base,
                             (ApplyCommitDiff(change), ApplyPatch(patch, source)), reference)
    assert load_universe_plan(pr_plan.canonical_bytes()) == pr_plan
    assert pr_plan.identity != plan.identity
    assert construct_universe(tmp_path, pr_plan).tree == expected_tree
    assert json.loads(pr_plan.canonical_bytes())["operations"][1]["pull_request"][
        "verification"] == "user_asserted"
    squashed = UniversePlanV2(REPOSITORY_ID, base,
                              (ApplyCommitDiff(change), ApplyPatch(patch, source, squashed=True)),
                              reference)
    assert load_universe_plan(squashed.canonical_bytes()) == squashed
    assert squashed.identity != pr_plan.identity
    assert construct_universe(tmp_path, squashed).tree == expected_tree
    series = UniversePlanV2(REPOSITORY_ID, base, (ApplyCommitSeries((
        ApplyCommitDiff(change), ApplyCommitDiff(patch_commit),
    )),), reference)
    assert load_universe_plan(series.canonical_bytes()) == series
    series_result = construct_universe(tmp_path, series)
    assert series_result.status == "constructed" and series_result.tree == expected_tree
    assert series_result.reference_quality == "EXACT_TREE_MATCH"
    merge_plan = UniversePlanV2(REPOSITORY_ID, change, (MergeCommit(patch_commit),), reference)
    assert load_universe_plan(merge_plan.canonical_bytes()) == merge_plan
    merged = construct_universe(tmp_path, merge_plan)
    assert merged.status == "constructed" and merged.tree == expected_tree
    assert merged == construct_universe(tmp_path, merge_plan)
    revert_plan = UniversePlanV2(REPOSITORY_ID, reference, (RevertCommitDiff(patch_commit),),
                                 change)
    assert load_universe_plan(revert_plan.canonical_bytes()) == revert_plan
    reverted = construct_universe(tmp_path, revert_plan)
    assert reverted.status == "constructed" and reverted.reference_quality == "EXACT_TREE_MATCH"
    assert reverted.commit != change
    plan_file = tmp_path / "plan.json"
    plan_file.write_bytes(plan.canonical_bytes())
    cli = CliRunner().invoke(app, ["universe-build-plan", str(tmp_path), str(plan_file)])
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["plan_id"] == plan.identity
    assert json.loads(cli.output)["tree"] == expected_tree
    plan_file.unlink()
    assert git(tmp_path, "status", "--porcelain") == before
    assert (tmp_path / "base.txt").read_text(encoding="utf-8") == "dirty\n"


def test_supplied_patch_validation_and_path_escape(tmp_path: Path) -> None:
    base = init(tmp_path)
    patch = (b"diff --git a/../escape b/../escape\nnew file mode 100644\n"
             b"--- /dev/null\n+++ b/../escape\n@@ -0,0 +1 @@\n+escape\n")
    plan = UniversePlanV2(REPOSITORY_ID, base, (ApplyPatch(patch),))
    result = construct_universe(tmp_path, plan)
    assert result.status == "failed" and result.failure_kind == "apply_failure_unknown"
    assert not (tmp_path.parent / "escape").exists()
    altered = UniversePlanV2(REPOSITORY_ID, base, (ApplyPatch(patch + b"\n"),))
    assert altered.identity != plan.identity
    with pytest.raises(HistoryError, match="Patch size"):
        UniversePlanV2(REPOSITORY_ID, base, (ApplyPatch(b"x" * 32769),))
    invalid = plan.canonical_bytes().replace(b'"patch_base64":"', b'"patch_base64":"!')
    with pytest.raises(HistoryError, match="encoding"):
        load_universe_plan(invalid)
    with pytest.raises(HistoryError, match="Duplicate"):
        load_universe_plan(plan.canonical_bytes().replace(b'"version":"2"',
                                                         b'"version":"2","version":"2"'))
    with pytest.raises(HistoryError, match="provenance"):
        PullRequestSource("bad/owner", "repository", 1, base, base)
    with pytest.raises(HistoryError, match="provenance"):
        PullRequestSource("owner", "repository", True, base, base)
    with pytest.raises(HistoryError, match="must not be empty"):
        UniversePlanV2(REPOSITORY_ID, base, (ApplyCommitSeries(()),))
    with pytest.raises(HistoryError, match="at most 30"):
        UniversePlanV2(REPOSITORY_ID, base,
                       (ApplyCommitSeries((ApplyCommitDiff(base),) * 31),))
    with pytest.raises(HistoryError, match="requires pull request provenance"):
        UniversePlanV2(REPOSITORY_ID, base, (ApplyPatch(patch, squashed=True),))


def test_series_conflict_reports_enclosing_operation_without_partial_tree(tmp_path: Path) -> None:
    base = init(tmp_path)
    git(tmp_path, "checkout", "-b", "first")
    (tmp_path / "base.txt").write_text("first\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "first")
    first = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "-b", "second", base)
    (tmp_path / "base.txt").write_text("second\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "second")
    second = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "base.txt").write_text("uncommitted\n", encoding="utf-8")
    before = git(tmp_path, "status", "--porcelain")
    plan = UniversePlanV2(REPOSITORY_ID, base, (
        ApplyCommitSeries((ApplyCommitDiff(first), ApplyCommitDiff(second))),
    ), reference=second)
    result = construct_universe(tmp_path, plan)
    assert result.status == "conflict" and result.failed_operation == 0
    assert result.failure_kind == "index_conflict" and result.tree is None and result.commit is None
    assert result.reference_quality == "PARTIAL_REFERENCE"
    assert {entry.stage for entry in result.conflicts} == {1, 2, 3}
    merge_plan = UniversePlanV2(REPOSITORY_ID, first, (MergeCommit(second),))
    merged = construct_universe(tmp_path, merge_plan)
    assert merged.status == "conflict" and merged.failure_kind == "merge_conflict"
    assert {entry.stage for entry in merged.conflicts} == {1, 2, 3}
    assert git(tmp_path, "status", "--porcelain") == before
    assert (tmp_path / "base.txt").read_text(encoding="utf-8") == "uncommitted\n"


def test_conflict_index_parser_rejects_malformed_entries() -> None:
    from mergemultiverse.universe import _conflict_entries

    for raw in (b"missing terminator", b"bad\0", b"100644 " + b"a" * 40 + b" 4\tfile\0",
                b"100644 " + b"a" * 40 + b" 1\t../file\0"):
        with pytest.raises(HistoryError):
            _conflict_entries(raw)
