import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.request

import pytest
from typer.testing import CliRunner

from mergemultiverse import github
from mergemultiverse.cli import app


def envelope(payload: dict) -> bytes:
    body = base64.b64encode(json.dumps(payload).encode()).decode()
    return json.dumps({"body": body}).encode()


def test_public_metadata_filters_remote_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"id": 42, "full_name": "Example/Project", "default_branch": "main",
               "archived": False, "clone_url": "https://secret@example.invalid/private"}
    calls: list[dict] = []

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        calls.append({"args": args, **kwargs})
        return subprocess.CompletedProcess(args, 0, envelope(payload))

    monkeypatch.setattr(github.subprocess, "run", fake_run)
    result = CliRunner().invoke(app, ["github-repository", "Example", "Project"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["github_id"] == 42 and data["source_url"] == "https://github.com/Example/Project"
    assert "secret" not in result.output and "clone_url" not in result.output
    assert calls[0]["args"][1:3] == ["-I", "-S"]
    assert calls[0]["timeout"] == 15
    assert all(not key.startswith("GIT_") for key in calls[0]["env"])


@pytest.mark.parametrize("owner,name", [("../bad", "repo"), ("owner", "../bad"),
                                         ("owner", "a/b"), ("owner@host", "repo")])
def test_invalid_names_do_not_start_network(
    owner: str, name: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("network must not be started")

    monkeypatch.setattr(github.subprocess, "run", unexpected)
    with pytest.raises(github.GitHubError):
        github.public_repository(owner, name)


def test_invalid_metadata_and_rate_limit_are_explicit() -> None:
    with pytest.raises(github.GitHubError, match="rate limit"):
        github._decode_response("owner", "repo", b'{"error":"rate_limited"}')
    with pytest.raises(github.GitHubError, match="invalid"):
        github._decode_response("owner", "repo", envelope({"id": True}))
    payload = {"id": 42, "full_name": "different/repo", "default_branch": "main",
               "archived": False}
    with pytest.raises(github.GitHubError, match="invalid"):
        github._decode_response("owner", "repo", envelope(payload))


def test_timeout_has_safe_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def timed_out(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("hidden-path", 15)

    monkeypatch.setattr(github.subprocess, "run", timed_out)
    result = CliRunner().invoke(app, ["github-repository", "owner", "repo"])
    assert result.exit_code == 1
    assert "timed out" in result.output
    assert "hidden-path" not in result.output


@pytest.mark.skipif(os.environ.get("MM_OFFLINE_NETWORK_TEST") != "1",
                    reason="requires verified network-disabled container")
def test_real_fetch_process_reports_network_failure_offline() -> None:
    with pytest.raises(github.GitHubError, match="request failed"):
        github.public_repository("octocat", "Hello-World")


@pytest.mark.parametrize("oversized", [False, True])
def test_fetch_program_disables_redirects_and_bounds_body(
    oversized: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    class Response:
        headers = {"Link": '<https://api.github.com/anything>; rel="next"'}

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, maximum: int) -> bytes:
            return b"x" * maximum if oversized else b"{}"

    class Opener:
        def open(self, request: urllib.request.Request, timeout: int) -> Response:
            assert request.full_url == "https://api.github.com/repos/owner/repo"
            assert timeout == 10
            assert request.get_header("Authorization") is None
            return Response()

    def build(proxy: urllib.request.ProxyHandler, redirect: object) -> Opener:
        assert proxy.proxies == {}
        assert isinstance(redirect, urllib.request.HTTPRedirectHandler)
        assert redirect.redirect_request(None, None, 302, "Found", {}, "https://invalid") is None
        return Opener()

    monkeypatch.setattr(urllib.request, "build_opener", build)
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"owner":"owner","name":"repo"}'))
    exec(github._FETCH, {})  # Fixed first-party fetch program; the opener is a fixture.
    result = json.loads(capsys.readouterr().out)
    if oversized:
        assert result == {"error": "oversized"}
    else:
        assert base64.b64decode(result["body"]) == b"{}"
        assert result["has_next"] is True


def test_recorded_public_api_fields_are_accepted() -> None:
    # Selected fields from the public octocat/Hello-World API response, 2026-12-28.
    payload = {"id": 1296269, "full_name": "octocat/Hello-World",
               "default_branch": "master", "archived": False}
    result = github._decode_response("octocat", "Hello-World", envelope(payload))
    assert result.github_id == 1296269
    assert result.default_branch == "master"


def test_public_history_is_pinned_bounded_and_conservative(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sha = "a" * 40
    parent = "b" * 40
    payload = [{"sha": sha, "parents": [{"sha": parent}],
                "commit": {"committer": {"date": "2026-01-01T00:00:00Z"}}}]
    calls: list[dict] = []

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        request = json.loads(kwargs["input"])
        calls.append(request)
        body = payload if request["page"] == 1 else []
        return subprocess.CompletedProcess(args, 0, envelope(body))

    monkeypatch.setattr(github.subprocess, "run", fake_run)
    first = github.public_history("owner", "repo", sha, limit=1)
    assert first.commits[0].parents == (parent,)
    assert first.coverage == "partial" and first.next_page == 2
    assert calls[0]["sha"] == sha and calls[0]["operation"] == "history"
    second = github.public_history("owner", "repo", sha, page=2, limit=1)
    assert second.coverage == "end_of_history" and second.next_page is None
    assert second.commits == ()
    cli = CliRunner().invoke(app, ["github-history", "owner", "repo", sha, "--limit", "1"])
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.output)["next_page"] == 2


def test_public_history_rejects_invalid_or_unpinned_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("network must not be started")

    monkeypatch.setattr(github.subprocess, "run", unexpected)
    with pytest.raises(github.GitHubError, match="full lowercase"):
        github.public_history("owner", "repo", "main")
    sha = "a" * 40
    invalid = [{"sha": "b" * 40, "parents": [],
                "commit": {"committer": {"date": "2026-01-01T00:00:00Z"}}}]
    with pytest.raises(github.GitHubError, match="invalid commit history"):
        github._decode_history("owner", "repo", sha, 1, 30, envelope(invalid))
    invalid[0]["sha"] = sha
    invalid[0]["commit"] = {"committer": {"date": "2026-01-01T00:00:00"}}
    with pytest.raises(github.GitHubError, match="invalid commit history"):
        github._decode_history("owner", "repo", sha, 1, 30, envelope(invalid))


def test_public_history_reports_page_cap() -> None:
    sha = "a" * 40
    item = {"sha": sha, "parents": [],
            "commit": {"committer": {"date": "2026-01-01T00:00:00Z"}}}
    result = github._decode_history("owner", "repo", sha, 1000, 1, envelope([item]))
    assert result.coverage == "page_limit" and result.next_page is None


def test_fetch_program_builds_only_fixed_host_history_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    class Response:
        headers = {"Link": '<https://untrusted.invalid/>; rel="next"'}

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, maximum: int) -> bytes:
            return b"[]"

    class Opener:
        def open(self, request: urllib.request.Request, timeout: int) -> Response:
            expected = "https://api.github.com/repos/owner/repo/commits?"
            assert request.full_url.startswith(expected)
            assert "sha=" + "a" * 40 in request.full_url
            assert "page=2" in request.full_url and "per_page=10" in request.full_url
            return Response()

    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: Opener())
    request = {"operation": "history", "owner": "owner", "name": "repo",
               "sha": "a" * 40, "page": 2, "limit": 10}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    exec(github._FETCH, {})  # Fixed first-party fetch program; the opener is a fixture.
    result = json.loads(capsys.readouterr().out)
    assert result["has_next"] is True
    assert "untrusted.invalid" not in json.dumps(result)


def test_default_branch_resolution_pins_observed_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[dict] = []
    metadata = {"id": 42, "full_name": "owner/repo", "default_branch": "release/2026",
                "archived": False}

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        request = json.loads(kwargs["input"])
        requests.append(request)
        response = {"sha": "c" * 40} if request.get("operation") == "resolve" else metadata
        return subprocess.CompletedProcess(args, 0, envelope(response))

    monkeypatch.setattr(github.subprocess, "run", fake_run)
    result = CliRunner().invoke(app, ["github-default", "owner", "repo"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["branch"] == "release/2026" and data["commit"] == "c" * 40
    assert data["source_url"].endswith("/commits/release%2F2026")
    assert requests[1]["ref"] == "release/2026"


def test_default_branch_invalid_name_never_resolves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []
    metadata = {"id": 42, "full_name": "owner/repo", "default_branch": "main/../secret",
                "archived": False}

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, envelope(metadata))

    monkeypatch.setattr(github.subprocess, "run", fake_run)
    with pytest.raises(github.GitHubError, match="not supported"):
        github.public_default_commit("owner", "repo")
    assert len(calls) == 1


def test_fetch_program_encodes_default_branch_as_one_segment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    class Response:
        headers: dict[str, str] = {}

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, maximum: int) -> bytes:
            return b"{}"

    class Opener:
        def open(self, request: urllib.request.Request, timeout: int) -> Response:
            assert request.full_url == (
                "https://api.github.com/repos/owner/repo/commits/release%2F2026"
            )
            return Response()

    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: Opener())
    request = {"operation": "resolve", "owner": "owner", "name": "repo",
               "ref": "release/2026"}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    exec(github._FETCH, {})  # Fixed first-party fetch program; the opener is a fixture.
    assert base64.b64decode(json.loads(capsys.readouterr().out)["body"]) == b"{}"


def test_authentication_is_explicit_and_token_is_not_exported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "test_token_" + "a" * 30
    metadata = {"id": 42, "full_name": "owner/repo", "default_branch": "main",
                "archived": False}
    calls: list[dict] = []

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        calls.append({"args": args, **kwargs})
        return subprocess.CompletedProcess(args, 0, envelope(metadata))

    monkeypatch.setenv("MERGEMULTIVERSE_GITHUB_TOKEN", token)
    monkeypatch.setattr(github.subprocess, "run", fake_run)
    runner = CliRunner()
    anonymous = runner.invoke(app, ["github-repository", "owner", "repo"])
    assert anonymous.exit_code == 0
    assert "token" not in json.loads(calls[-1]["input"])
    authenticated = runner.invoke(app, ["github-repository", "owner", "repo", "--authenticated"])
    assert authenticated.exit_code == 0, authenticated.output
    assert token not in authenticated.output and token not in str(calls[-1]["args"])
    assert json.loads(calls[-1]["input"])["token"] == token
    assert "MERGEMULTIVERSE_GITHUB_TOKEN" not in calls[-1]["env"]


def test_token_in_remote_metadata_is_rejected_without_disclosure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "test_token_" + "b" * 30
    metadata = {"id": 42, "full_name": "owner/repo", "default_branch": token,
                "archived": False}

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args, 0, envelope(metadata))

    monkeypatch.setenv("MERGEMULTIVERSE_GITHUB_TOKEN", token)
    monkeypatch.setattr(github.subprocess, "run", fake_run)
    result = CliRunner().invoke(app, ["github-repository", "owner", "repo", "--authenticated"])
    assert result.exit_code == 1
    assert "sensitive" in result.output and token not in result.output


def test_invalid_token_never_starts_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("network must not be started")

    monkeypatch.setattr(github.subprocess, "run", unexpected)
    with pytest.raises(github.GitHubError, match="token format"):
        github.public_repository("owner", "repo", "bad\r\nvalue")


def test_fetch_program_sends_token_only_to_fixed_host(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    token = "test_token_" + "c" * 30

    class Response:
        headers: dict[str, str] = {}

        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self, maximum: int) -> bytes:
            return b"{}"

    class Opener:
        def open(self, request: urllib.request.Request, timeout: int) -> Response:
            assert request.full_url == "https://api.github.com/repos/owner/repo"
            assert request.get_header("Authorization") == "Bearer " + token
            return Response()

    def build(proxy: urllib.request.ProxyHandler, redirect: object) -> Opener:
        assert proxy.proxies == {}
        assert isinstance(redirect, urllib.request.HTTPRedirectHandler)
        assert redirect.redirect_request(None, None, 302, "Found", {}, "https://invalid") is None
        return Opener()

    monkeypatch.setattr(urllib.request, "build_opener", build)
    request = {"owner": "owner", "name": "repo", "token": token}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    exec(github._FETCH, {})  # Fixed first-party fetch program; the opener is a fixture.
    assert token not in capsys.readouterr().out


def test_authenticated_history_does_not_disclose_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "test_token_" + "d" * 30
    sha = "a" * 40
    payload = [{"sha": sha, "parents": [],
                "commit": {"committer": {"date": "2026-01-01T00:00:00Z"}}}]
    requests: list[dict] = []

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        requests.append(json.loads(kwargs["input"]))
        return subprocess.CompletedProcess(args, 0, envelope(payload))

    monkeypatch.setenv("MERGEMULTIVERSE_GITHUB_TOKEN", token)
    monkeypatch.setattr(github.subprocess, "run", fake_run)
    result = CliRunner().invoke(
        app, ["github-history", "owner", "repo", sha, "--authenticated"]
    )
    assert result.exit_code == 0, result.output
    assert requests[0]["token"] == token
    assert token not in result.output


def test_token_matching_exported_history_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "a" * 40
    payload = [{"sha": token, "parents": [],
                "commit": {"committer": {"date": "2026-01-01T00:00:00Z"}}}]

    def fake_run(args: list, **kwargs: object) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args, 0, envelope(payload))

    monkeypatch.setattr(github.subprocess, "run", fake_run)
    with pytest.raises(github.GitHubError, match="sensitive") as error:
        github.public_history("owner", "repo", token, token=token)
    assert token not in str(error.value)


def test_commit_pull_association_preserves_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "b" * 40
    payload = [{"number": 7, "base": {"repo": {"full_name": "example/project"}}}]
    monkeypatch.setattr(github, "_fetch", lambda request, token: envelope(payload))
    output = CliRunner().invoke(app, ["github-pulls", "Example", "Project", sha])
    assert output.exit_code == 0, output.output
    data = json.loads(output.output)
    assert data["numbers"] == [7]
    assert data["source_url"].endswith(f"/commits/{sha}/pulls?per_page=30")
    payload[0]["base"]["repo"]["full_name"] = "different/project"
    with pytest.raises(github.GitHubError, match="invalid pull request"):
        github.commit_pull_requests("Example", "Project", sha)


def test_public_history_cache_is_bounded_and_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    now = [0.0]
    calls: list[int] = []

    def fetch(request: dict, token: str | None) -> bytes:
        assert token is None
        calls.append(request["page"])
        return envelope([{"sha": sha, "parents": [],
                          "commit": {"committer": {"date": "2026-01-01T00:00:00Z"}}}])

    monkeypatch.setattr(github, "monotonic", lambda: now[0])
    monkeypatch.setattr(github, "_fetch", fetch)
    cache = github.PublicHistoryCache(capacity=1, ttl_seconds=10)
    first = cache.history("owner", "repo", sha)
    assert cache.history("owner", "repo", sha) is first
    assert calls == [1]
    now[0] = 10
    assert cache.history("owner", "repo", sha) is not first
    cache.history("owner", "repo", sha, page=2)
    cache.history("owner", "repo", sha)
    assert calls == [1, 1, 2, 1]
    with pytest.raises(github.GitHubError):
        cache.history("owner", "repo", sha, page=True)
    cache.clear()
    cache.history("owner", "repo", sha)
    assert calls == [1, 1, 2, 1, 1]


def test_remote_commit_tree_validates_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    tree = "b" * 40
    parent = "c" * 40
    payload = {"sha": sha, "tree": {"sha": tree}, "parents": [{"sha": parent}]}

    def fetch(request: dict, token: str | None) -> bytes:
        assert request["operation"] == "commit"
        assert request["sha"] == sha
        return envelope(payload)

    monkeypatch.setattr(github, "_fetch", fetch)
    result = CliRunner().invoke(app, ["github-commit-tree", "owner", "repo", sha])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["tree"] == tree and data["parents"] == [parent]
    payload["sha"] = parent
    with pytest.raises(github.GitHubError, match="invalid Git commit"):
        github.public_commit_tree("owner", "repo", sha)


def test_remote_tree_inventory_rejects_unsafe_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    entry = {"path": "README.md", "mode": "100644", "type": "blob", "sha": "b" * 40}
    payload = {"sha": sha, "tree": [entry], "truncated": True}
    monkeypatch.setattr(github, "_fetch", lambda request, token: envelope(payload))
    output = CliRunner().invoke(app, ["github-tree", "owner", "repo", sha])
    assert output.exit_code == 0, output.output
    data = json.loads(output.output)
    assert data["truncated"] is True and data["entries"][0]["path"] == "README.md"
    for path in ("../escape", "..", "a/b", "a\\b"):
        entry["path"] = path
        with pytest.raises(github.GitHubError, match="invalid tree"):
            github.public_tree("owner", "repo", sha)
    entry["path"] = "README.md"
    payload["tree"].append(entry)
    with pytest.raises(github.GitHubError, match="invalid tree"):
        github.public_tree("owner", "repo", sha)


def test_verified_blob_rejects_corruption(monkeypatch: pytest.MonkeyPatch) -> None:
    blob = b"hello\n"
    sha = hashlib.sha1(b"blob 6\0" + blob, usedforsecurity=False).hexdigest()
    payload = {"sha": sha, "size": 6, "encoding": "base64",
               "content": base64.b64encode(blob).decode() + "\n"}

    def fetch(request: dict, token: str | None = None) -> bytes:
        assert token is None and request["operation"] == "blob"
        assert request["sha"] == sha
        return envelope(payload)

    monkeypatch.setattr(github, "_fetch", fetch)
    assert github.public_verified_blob("owner", "repo", sha) == blob
    for changes in ({"size": 7}, {"size": 1048577}, {"size": True},
                    {"encoding": "utf8"}, {"content": "!!!!"},
                    {"content": base64.b64encode(b"world\n").decode()},
                    {"sha": "a" * 40}):
        original = payload.copy()
        payload.update(changes)
        with pytest.raises(github.GitHubError, match="invalid or oversized blob"):
            github.public_verified_blob("owner", "repo", sha)
        payload.clear()
        payload.update(original)


def test_verified_tree_checks_canonical_order(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = b"100644 a.txt\0" + bytes.fromhex("b" * 40)
    raw += b"40000 a\0" + bytes.fromhex("c" * 40)
    sha = hashlib.sha1(f"tree {len(raw)}\0".encode() + raw,
                       usedforsecurity=False).hexdigest()
    payload = {"sha": sha, "truncated": False, "tree": [
        {"path": "a", "mode": "040000", "type": "tree", "sha": "c" * 40},
        {"path": "a.txt", "mode": "100644", "type": "blob", "sha": "b" * 40},
    ]}
    monkeypatch.setattr(github, "_fetch", lambda request, token=None: envelope(payload))
    assert github.public_verified_tree("owner", "repo", sha).oid == sha
    payload["truncated"] = True
    with pytest.raises(github.GitHubError, match="truncated"):
        github.public_verified_tree("owner", "repo", sha)
    payload["truncated"] = False
    payload["tree"][1]["sha"] = "d" * 40
    with pytest.raises(github.GitHubError, match="hash mismatch"):
        github.public_verified_tree("owner", "repo", sha)


def test_snapshot_deduplicates_and_excludes_gitlinks(monkeypatch: pytest.MonkeyPatch) -> None:
    root, child, blob, external = (c * 40 for c in "abcd")
    calls: list[str] = []

    def tree(owner: str, name: str, sha: str) -> github.RemoteTree:
        calls.append(sha)
        entries = (
            github.RemoteTreeEntry("child", "040000", "tree", child),
            github.RemoteTreeEntry("other", "040000", "tree", child),
            github.RemoteTreeEntry("file", "100644", "blob", blob),
            github.RemoteTreeEntry("external", "160000", "commit", external),
        ) if sha == root else (github.RemoteTreeEntry("file", "100644", "blob", blob),)
        return github.RemoteTree(sha, entries, False, "", "")

    def acquire(owner: str, name: str, sha: str) -> bytes:
        calls.append(sha)
        return b"data"

    monkeypatch.setattr(github, "public_verified_tree", tree)
    monkeypatch.setattr(github, "public_verified_blob", acquire)
    result = github.acquire_verified_snapshot("owner", "repo", root)
    assert result.root_tree == root
    assert len(result.trees) == 2
    assert result.blobs == ((blob, b"data"),)
    assert result.total_blob_bytes == 4
    assert calls == [root, blob, child]


def test_snapshot_request_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def tree(owner: str, name: str, sha: str) -> github.RemoteTree:
        calls.append(sha)
        entries = tuple(github.RemoteTreeEntry(str(i), "100644", "blob", f"{i:040x}")
                        for i in range(40))
        return github.RemoteTree(sha, entries, False, "", "")

    def acquire(owner: str, name: str, sha: str) -> bytes:
        calls.append(sha)
        return b""

    monkeypatch.setattr(github, "public_verified_tree", tree)
    monkeypatch.setattr(github, "public_verified_blob", acquire)
    with pytest.raises(github.GitHubError, match="budget exceeded"):
        github.acquire_verified_snapshot("owner", "repo", "a" * 40)
    assert len(calls) == 32


def test_snapshot_cli_does_not_print_blob_contents(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    snapshot = github.VerifiedSnapshot(sha, (), (("b" * 40, b"private content"),), 15)
    monkeypatch.setattr(github, "acquire_verified_snapshot", lambda *args: snapshot)
    output = CliRunner().invoke(app, ["github-snapshot", "owner", "repo", sha])
    assert output.exit_code == 0, output.output
    assert "private content" not in output.output
    data = json.loads(output.output)
    assert data["blob_count"] == 1
    assert data["total_blob_bytes"] == 15
    assert data["commit_ancestry_acquired"] is False
    assert data["gitlinks_acquired"] is False


def test_remote_ancestry_tracks_merge_and_frontier(monkeypatch: pytest.MonkeyPatch) -> None:
    head, left, right, root = (c * 40 for c in "abcd")
    graph = {head: (left, right), left: (root,), right: (root,), root: ()}

    def fetch(owner: str, name: str, sha: str) -> github.PublicCommitTree:
        return github.PublicCommitTree(sha, "e" * 40, graph[sha], "", "")

    monkeypatch.setattr(github, "public_commit_tree", fetch)
    result = github.acquire_remote_ancestry("owner", "repo", head)
    assert result.complete and not result.unresolved
    assert tuple(c.commit for c in result.commits) == (head, left, right, root)

    def chain(owner: str, name: str, sha: str) -> github.PublicCommitTree:
        parent = f"{int(sha, 16) + 1:040x}"
        return github.PublicCommitTree(sha, "e" * 40, (parent,), "", "")

    monkeypatch.setattr(github, "public_commit_tree", chain)
    result = github.acquire_remote_ancestry("owner", "repo", "0" * 40)
    assert not result.complete and len(result.commits) == 32
    assert result.unresolved == (f"{32:040x}",)


def test_ancestry_cli_labels_unverified_objects(monkeypatch: pytest.MonkeyPatch) -> None:
    sha = "a" * 40
    result = github.RemoteAncestry(sha, (), (sha,), False)
    monkeypatch.setattr(github, "acquire_remote_ancestry", lambda *args: result)
    output = CliRunner().invoke(app, ["github-ancestry", "owner", "repo", sha])
    assert output.exit_code == 0, output.output
    data = json.loads(output.output)
    assert data["complete"] is False
    assert data["unresolved"] == [sha]
    assert data["raw_commit_objects_verified"] is False


@pytest.mark.skipif(os.environ.get("MM_LIVE_GITHUB_TEST") != "1",
                    reason="explicit opt-in to anonymous live GitHub API")
def test_live_public_snapshot_integrity() -> None:
    try:
        head = github.public_default_commit("octocat", "Hello-World")
        commit = github.public_commit_tree("octocat", "Hello-World", head.commit)
        snapshot = github.acquire_verified_snapshot("octocat", "Hello-World", commit.tree)
    except github.GitHubError as exc:
        if str(exc) == "GitHub rate limit reached; retry after the limit resets.":
            pytest.skip("Anonymous GitHub API rate limited; live verification unavailable.")
        raise
    assert snapshot.root_tree == commit.tree
    assert snapshot.trees and snapshot.blobs


def test_raw_commit_identity_verification():
    import hashlib

    from mergemultiverse.github import GitHubError, verify_raw_commit

    raw = b"tree " + b"a" * 40 + b"\n\nmessage\n"
    oid = hashlib.sha1(
        f"commit {len(raw)}\0".encode("ascii") + raw, usedforsecurity=False
    ).hexdigest()
    assert verify_raw_commit(oid, raw) == raw
    with pytest.raises(GitHubError, match="hash mismatch"):
        verify_raw_commit(oid, raw + b"x")
    with pytest.raises(GitHubError, match="size limit"):
        verify_raw_commit(oid, b"x" * (1024 * 1024 + 1))
    with pytest.raises(GitHubError, match="SHA-1"):
        verify_raw_commit("invalid", raw)


def test_snapshot_reopens_from_cache(tmp_path, monkeypatch):
    from mergemultiverse import github
    from mergemultiverse.object_cache import ObjectCache, object_id

    blob = b"snapshot content"
    blob_oid = object_id("blob", blob)
    raw_tree = b"100644 file.txt\0" + bytes.fromhex(blob_oid)
    tree_oid = object_id("tree", raw_tree)
    entry = github.RemoteTreeEntry("file.txt", "100644", "blob", blob_oid)
    tree = github.RemoteTree(tree_oid, (entry,), False, "", "")
    monkeypatch.setattr(github, "public_verified_tree", lambda *args: tree)
    monkeypatch.setattr(github, "public_verified_blob", lambda *args: blob)
    path = tmp_path / "objects.sqlite3"
    with ObjectCache(path) as cache:
        first = github.acquire_verified_snapshot("owner", "repo", tree_oid, cache=cache)
        assert cache.stats()["entries"] == 2

    def unexpected_fetch(*args):
        pytest.fail("A cached snapshot must not fetch remote objects")

    monkeypatch.setattr(github, "public_verified_tree", unexpected_fetch)
    monkeypatch.setattr(github, "public_verified_blob", unexpected_fetch)
    with ObjectCache(path) as cache:
        second = github.acquire_verified_snapshot("owner", "repo", tree_oid, cache=cache)
    assert first == second


def test_cached_snapshot_respects_object_budget(tmp_path, monkeypatch):
    from mergemultiverse.object_cache import ObjectCache, object_id

    entries = []
    with ObjectCache(tmp_path / "objects.sqlite3") as cache:
        for index in range(32):
            data = str(index).encode()
            oid = object_id("blob", data)
            cache.put("blob", oid, data)
            entries.append(f"100644 file{index:02d}\\0".encode().replace(b"\\0", b"\0")
                           + bytes.fromhex(oid))
        raw = b"".join(entries)
        root = object_id("tree", raw)
        cache.put("tree", root, raw)

        def unexpected_fetch(*args):
            pytest.fail("Cached objects must not trigger remote requests")

        monkeypatch.setattr(github, "public_verified_tree", unexpected_fetch)
        monkeypatch.setattr(github, "public_verified_blob", unexpected_fetch)
        with pytest.raises(github.GitHubError, match="budget exceeded"):
            github.acquire_verified_snapshot("owner", "repo", root, cache=cache)


def test_snapshot_cli_cache(tmp_path, monkeypatch):
    from mergemultiverse.object_cache import ObjectCache, object_id

    data = b"private cached payload"
    oid = object_id("blob", data)
    raw = b"100644 file.txt\0" + bytes.fromhex(oid)
    root = object_id("tree", raw)
    path = tmp_path / "objects.sqlite3"
    with ObjectCache(path) as cache:
        cache.put("blob", oid, data)
        cache.put("tree", root, raw)

    def unexpected_fetch(*args):
        pytest.fail("CLI cache hit must not fetch remote objects")

    monkeypatch.setattr(github, "public_verified_tree", unexpected_fetch)
    monkeypatch.setattr(github, "public_verified_blob", unexpected_fetch)
    result = CliRunner().invoke(
        app, ["github-snapshot", "owner", "repo", root, "--cache", str(path)],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["root_tree"] == root
    assert payload["tree_count"] == 1
    assert payload["blob_count"] == 1
    assert payload["total_blob_bytes"] == len(data)
    assert payload["commit_ancestry_acquired"] is False
    assert data.decode() not in result.output
