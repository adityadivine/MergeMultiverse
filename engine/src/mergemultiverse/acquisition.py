"""Cache-aware acquisition of verified Git objects."""
from __future__ import annotations

from dataclasses import dataclass

from mergemultiverse.github import (
    GitHubError,
    public_verified_blob,
    public_verified_commit,
    public_verified_signed_commit,
    public_verified_tree,
    verify_raw_commit,
)
from mergemultiverse.object_cache import ObjectCache, object_id


@dataclass(frozen=True)
class AcquiredObject:
    oid: str
    kind: str
    data: bytes
    from_cache: bool


class VerifiedAcquisition:
    def __init__(
        self, owner: str, repository: str, cache: ObjectCache | None = None,
    ) -> None:
        self.owner = owner
        self.repository = repository
        self.cache = cache

    def blob(self, oid: str) -> AcquiredObject:
        if self.cache is not None:
            cached = self.cache.get("blob", oid)
            if cached is not None:
                return AcquiredObject(oid, "blob", cached, True)
        data = public_verified_blob(self.owner, self.repository, oid)
        if self.cache is not None:
            self.cache.put("blob", oid, data)
        return AcquiredObject(oid, "blob", data, False)

    def tree(self, oid: str) -> AcquiredObject:
        if self.cache is not None:
            cached = self.cache.get("tree", oid)
            if cached is not None:
                return AcquiredObject(oid, "tree", cached, True)
        tree = public_verified_tree(self.owner, self.repository, oid)
        entries = sorted(
            tree.entries,
            key=lambda entry: entry.path.encode("utf-8")
            + (b"/" if entry.kind == "tree" else b""),
        )
        data = b"".join(
            entry.mode.lstrip("0").encode("ascii") + b" "
            + entry.path.encode("utf-8") + b"\0" + bytes.fromhex(entry.oid)
            for entry in entries
        )
        if object_id("tree", data) != oid:
            raise GitHubError("Git tree object identity mismatch.")
        if self.cache is not None:
            self.cache.put("tree", oid, data)
        return AcquiredObject(oid, "tree", data, False)

    def signed_commit(self, oid: str) -> AcquiredObject:
        if self.cache is not None:
            cached = self.cache.get("commit", oid)
            if cached is not None:
                verify_raw_commit(oid, cached)
                return AcquiredObject(oid, "commit", cached, True)
        data = public_verified_signed_commit(self.owner, self.repository, oid)
        if self.cache is not None:
            self.cache.put("commit", oid, data)
        return AcquiredObject(oid, "commit", data, False)

    def commit(self, oid: str) -> AcquiredObject:
        """Retrieve a verified commit; cache hits establish identity, not provenance."""
        if self.cache is not None:
            cached = self.cache.get("commit", oid)
            if cached is not None:
                verify_raw_commit(oid, cached)
                return AcquiredObject(oid, "commit", cached, True)
        data = public_verified_commit(self.owner, self.repository, oid)
        if self.cache is not None:
            self.cache.put("commit", oid, data)
        return AcquiredObject(oid, "commit", data, False)
