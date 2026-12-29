import base64
import json
import os
import subprocess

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
