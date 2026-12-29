# M02 acquisition security boundaries

## Local inspection

Inspect supported SHA-1 repositories through bounded private object snapshots.
Reject unsupported layouts, symbolic links, alternates, detected source mutations
and integrity failures. Do not modify source repositories or execute their code.
Snapshots are not globally atomic. Unsupported platforms fail closed.

## Remote inspection

Use the fixed GitHub API host with bounded responses and timeouts. Disable
redirects and proxies. Authentication is explicit and restricted to supported
metadata operations. Pass credentials through subprocess stdin, not command
arguments. Anonymous object acquisition does not use credentials.

Verify canonical blob and tree identities and supported reconstructed commit
identities before accepting object bytes. SHA-1 identity is not a signature
verification result or proof of repository membership. Reject unsupported
representations, malformed paths and incomplete tree listings. Never materialize
remote tree paths or follow gitlinks during acquisition.

## Cache boundary

Use a trusted local directory. Reject symbolic links and nonregular database
and SQLite sidecar paths. These checks do not prevent hostile concurrent path
replacement. SQLite transactions protect cache operations; every retrieved
payload is hash checked. Entry, payload and main database page limits apply.
Temporary journal storage is outside the main database page limit. Corrupted
entries are removed or operations fail closed. Cached data may persist after
an unsuccessful acquisition. Do not treat cache hits as fresh remote evidence.

## Verification and residual risks

Regression coverage includes cache corruption, unsafe sidecars, page limits,
shared connections, offline snapshot reuse and traversal limits. Shared
connection tests do not establish concurrent writer stress behavior.
The maintainer confirmed green CI through c433cf1. Prior live and
network-disabled checks are recorded in PROGRESS.md; a rate-limit skip is
not a successful live check. Full disposable container isolation remains
a separate M06 gate. General remote Git transport is not implemented.
