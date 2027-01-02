# Alternative histories

A plan identifies a base and ordered explicit operations. Cherry-pick, patch application, merge reconstruction and revert are different interventions. A merge requires explicit parent/mainline semantics. Build in a disposable isolated repository with controlled Git settings; preserve conflicts and failures rather than guessing resolutions. Derive plan identity from a documented canonical encoding. Compare resulting tree hashes separately from synthetic history hashes. Reconstruct the historical reference and compare with the actual target tree when possible; classify exact, limited, partial or unavailable and propagate that qualification into conclusions.


## M03 stacked preview

A canonical plan contains a caller-supplied repository UUID, pinned base, ordered commit IDs, optional selected reference, version and the explicit `git-apply-cached-3way-v1` policy. The plan ID is SHA-256 of its compact, sorted-key ASCII JSON encoding. For supported commits, Git generates a binary full-index diff and applies it to a private index with three-way fallback. Synthetic commits use fixed author/committer identities and timestamps; the original worktree and Git metadata are not written. This policy is not semantically identical to cherry-pick, a rebase, or merge reconstruction. Merge commits require an explicit one-based parent. Git takes the difference from that parent to the merge tree, and the selected parent number contributes to the plan ID. A root change uses its diff against the empty tree.

`change-describe` reads a pinned root, single-parent or explicitly selected
merge-parent diff from the isolated metadata snapshot. It returns parent IDs,
selected base and target, SHA-256 of the binary Git diff, bounded affected
paths and truncation, Git version and provenance. The change ID hashes a compact
sorted JSON object containing version `1`, repository UUID, commit, parents,
base, mainline, operation kind and patch digest. Path-list limits do not alter
the change ID. The caller-supplied UUID is not authenticated; paths can reveal
private names, renames are not detected, and patch generation can vary across
Git versions. This is a commit-diff description, not a complete model for PRs,
series, patches or branch transplantation.

The engine represents each ordered item as an `ApplyCommitDiff` operation.
Plan v2 additionally supports explicitly supplied `ApplyPatch` bytes. Neither
operation represents cherry-picks, reverts or merge reconstruction. Mainlines
can be selected by commit or by one-based operation
index. Commit-keyed selection rejects repeated commits; operation-indexed
selection permits an explicit parent for each occurrence. The two forms cannot
be mixed, and applying multiple diffs does not reconstruct the merge operation.

Patch bytes are embedded in the versioned plan and bound to its identity. An
optional GitHub PR source records caller-asserted owner, repository, PR number
and pinned base/head, without claiming those details were verified. Git
applies each patch to the isolated index under the same cached 3-way policy as
commit diffs. A synthetic commit records the patch SHA-256 rather than a claimed
historical commit identity. A patch may contain confidential text, and its source
and authenticity are not established by the plan. No remote patch is fetched.

An explicit commit series can replay a historical branch using the caller's
ordered pinned commits. A three-way merge instead uses Git ancestry and creates
a two-parent synthetic commit. An inverse commit diff reverts a selected change
on the current tree. Cross-repository transplantation and intervention analysis
remain part of M11.

Private objects are deleted at return unless the user explicitly exports a pack. The pack contains the constructed commit and all objects reachable from it, including its base ancestry; it can therefore contain private history and must be reviewed before sharing. Unrelated refs are not intentionally exported. If a user-selected reference commit is supplied, compare its tree to the resulting tree: matching is `EXACT_TREE_MATCH`, differing is `RECONSTRUCTED_WITH_LIMITATIONS`; failure before comparison is `PARTIAL_REFERENCE`. Without a selected reference the quality is `UNAVAILABLE_REFERENCE`. Equality of trees does not prove equality of histories or of all behavior. Global snapshot atomicity, additional operations, arbitrary merge semantics and broad security verification remain open.

An apply timeout or output-limit failure is reported separately from a conflict;
only unmerged index entries establish the latter. Other failed applies without
unmerged entries remain `apply_failure_unknown`, not an inferred software or
infrastructure failure. Failures outside the apply step may still raise a
sanitized error rather than a structured universe result.

The Python construction API accepts a cancellation event. Snapshot traversal
checks it between bounded reads, and a running Git child is polled and reaped
on cancellation. A cancelled result has no tree or commit and conservatively
marks reference quality unavailable. Cancellation is cooperative: filesystem
operations such as an individual read, write or fsync cannot be interrupted by
this mechanism, and a cancellation arriving after a pack has successfully
finished may be too late. This is not a hard wall-clock guarantee or an API job
manager.
