"""Reconstruct standard unsigned commits, accepting only exact object hashes."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime

from mergemultiverse.github import GitHubError


def reconstruct_unsigned_commit(sha: str, payload: dict[str, object]) -> bytes:
    def oid(value: object) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
            raise GitHubError("Invalid object identity.")
        return value

    oid(sha)
    if payload.get("sha") != sha:
        raise GitHubError("Commit identity mismatch.")
    tree = payload.get("tree")
    parents = payload.get("parents")
    message = payload.get("message")
    if not isinstance(tree, dict):
        raise GitHubError("Invalid commit tree.")
    if not isinstance(parents, list) or len(parents) > 128:
        raise GitHubError("Invalid commit parents.")
    if not isinstance(message, str) or len(message.encode("utf-8")) > 8192:
        raise GitHubError("Invalid or oversized commit message.")
    verification = payload.get("verification")
    if isinstance(verification, dict) and verification.get("signature"):
        raise GitHubError("Signed commit requires signed reconstruction.")
    headers = [f"tree {oid(tree.get('sha'))}"]
    for parent in parents:
        if not isinstance(parent, dict):
            raise GitHubError("Invalid parent.")
        headers.append(f"parent {oid(parent.get('sha'))}")

    def identity(field: str) -> tuple[str, int]:
        value = payload.get(field)
        if not isinstance(value, dict):
            raise GitHubError("Missing commit identity.")
        name, email, date = value.get("name"), value.get("email"), value.get("date")
        if not isinstance(name, str) or not isinstance(email, str):
            raise GitHubError("Invalid identity.")
        if not isinstance(date, str) or len(date) > 64:
            raise GitHubError("Invalid date.")
        if len(name) > 1024 or len(email) > 1024:
            raise GitHubError("Identity exceeds size budget.")
        if any(c in name + email for c in "\r\n\0<>"):
            raise GitHubError("Unsafe commit identity.")
        try:
            parsed = datetime.fromisoformat(date.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.microsecond:
                raise ValueError("Unsupported timestamp.")
            timestamp = int(parsed.timestamp())
        except (ValueError, OverflowError, OSError) as exc:
            raise GitHubError("Invalid commit timestamp.") from exc
        return f"{name} <{email}>", timestamp

    author, at = identity("author")
    committer, ct = identity("committer")
    offsets = ["+0000", "-0000"]
    for minutes in range(-720, 841, 15):
        if minutes:
            sign = "+" if minutes > 0 else "-"
            hours, remainder = divmod(abs(minutes), 60)
            offsets.append(f"{sign}{hours:02d}{remainder:02d}")
    prefix = "\n".join(headers) + "\n"
    messages = [message] if message.endswith("\n") else [message, message + "\n"]
    remaining = 256 * 1024 * 1024
    for ao in offsets:
        for co in offsets:
            for msg in messages:
                raw = (
                    f"{prefix}author {author} {at} {ao}\n"
                    f"committer {committer} {ct} {co}\n\n{msg}"
                ).encode("utf-8")
                remaining -= len(raw)
                if remaining < 0:
                    raise GitHubError("Commit reconstruction budget exhausted.")
                header = f"commit {len(raw)}\0".encode("ascii")
                if hashlib.sha1(header + raw, usedforsecurity=False).hexdigest() == sha:
                    return raw
    raise GitHubError("Exact commit reconstruction unavailable.")
