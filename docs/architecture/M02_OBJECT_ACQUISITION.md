# M02 object acquisition

Local repository inspection uses a private bounded object snapshot and real Git
integrity checks. Source repositories are not modified. Unsupported repository
layouts and incomplete history are reported rather than silently repaired.

Remote acquisition uses the fixed GitHub API host. Pinned metadata, bounded
ancestry observations and verified canonical object bytes are distinct evidence
types. Blob and complete tree identities are checked against canonical Git SHA-1.
Supported commit representations are reconstructed and accepted only on an exact
hash match. General Git transport and complete remote cloning are not provided.

## Persistent cache

The optional SQLite cache is keyed by object kind and full object ID. Every
retrieved object is hash checked. Corrupt entries are discarded. The cache is
shared across acquisitions but does not establish repository membership,
signature validity or fresh remote provenance. Use a trusted local directory.
The main database page budget does not cover temporary journal storage.
Path checks are not a defense against concurrent hostile directory modification.

Snapshot traversal counts cached and fetched objects toward the same 32-object
budget. Blob payloads are limited to 8 MiB, and the elapsed-time budget is
60 seconds with checks between operations and before return. Individual
requests have separate timeouts. Gitlinks are not acquired. A failure does not
return a partial snapshot, although previously verified cache entries can remain.

## Verification boundary

The maintainer reported green CI through checkpoint c433cf1. Offline cache
regressions do not establish live network behavior or container isolation.
The earlier successful live API test and network-disabled execution are recorded
in PROGRESS.md. Unsupported raw commit representations fail closed.
