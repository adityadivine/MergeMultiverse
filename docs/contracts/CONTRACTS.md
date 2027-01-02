# Contract design

Status: requirements, not an implemented schema. Version every portable artifact and reject unsupported versions, dangling evidence, invalid IDs and excessive sizes. A repository reference pins object format and revision; exported provenance excludes credentials and host paths. A change records original commits, parents, base, operation kind and limitations. A universe plan records base, ordered operations and policy; canonical JSON encoding must be formally specified before hashing. A constructed universe records status, conflicts, tree and optional synthetic commit separately. An investigation contains reference quality, budgets, coverage, results and evidence links. Result classification separates software failure, infrastructure failure, cancellation and unknown. Experimental approval binds the complete immutable plan digest, image digest, commands and limits; any material change invalidates approval. Validate independently in both runtimes and test cross-runtime examples before declaring contracts complete.

## Planned boundaries and invariants

- Repository identity: a stable locally assigned ID, Git object format and full pinned object IDs. Remote provenance is optional and sanitized. Branch names are labels, never substitutes for missing pinned objects.
- Change: ID, kind, source and ordered original commit IDs, parent IDs, base and target; explicit mainline for merge commits and explicit semantics for revert/patch/replay. A digest identifies bytes, not meaning.
- Universe plan: contract version, repository identity, base commit, ordered operations, explicit replay strategy, reference designation and resource budgets. The ID is derived from a specified canonical encoding of all semantic inputs; timestamps, machine paths and result fields must not be included. Exact encoding, Unicode treatment and domain separation require cross-language test vectors before implementation.
- Construction: complete, conflict, unavailable, cancelled or infrastructure failure; resulting commit/tree only when established. Synthetic commit metadata must be identified as synthetic. Same tree does not mean same history.
- Reference: `EXACT_TREE_MATCH`, `RECONSTRUCTED_WITH_LIMITATIONS`, `PARTIAL_REFERENCE` or `UNAVAILABLE_REFERENCE`, with evidence and gaps. Comparing different observation protocols yields incomparable or unknown, never a confident pass.
- Search: strategy, constraints and their provenance, declared space, seed when applicable, selected candidates, budgets, completion state and observed coverage. Heuristic pruning precludes an unqualified exhaustive label.
- Experiment: immutable approved plan digest, image digest, commands, network policy, resources and observation protocol; result includes execution state and bounded evidence. Unapproved or modified plans cannot execute. A test failure, container failure, cancellation and missing evidence must remain distinct.
- Evidence: unique IDs, content digest, media type, acquisition/provenance, scope and references. Imports validate size, version, structure, referential integrity and path safety before persistence. Local paths and credentials must not be exported. Integrity hashes do not establish truth.
- AI claims: evidence associations and source scope are checked, but citation existence alone does not entail support. Historical cutoffs and proposal approvals are enforced outside the model.

These are design constraints, not a published wire format. M01 must produce actual schemas, examples and cross-runtime checks; no compatibility is claimed until those pass.

## Universe plan v1 preview

`packages/contracts/schemas/universe-plan-v1.json` describes the current
commit-diff-only plan representation, with a shared example and canonical
encoding vector. Serialize the validated plan as compact JSON with object keys
sorted lexicographically, preserving array order, and encode as ASCII. All v1
string fields are restricted to ASCII. The plan ID is SHA-256 of those bytes;
there is no separate domain prefix in v1. This identifier is not an approval
digest or proof that the repository matches the supplied UUID. Structural schema
validation alone cannot check commit existence or merge parent semantics. The
engine rejects repeated commits with commit-keyed mainlines; operation-indexed
mainlines explicitly bind parents to occurrences. Other operation types,
budget inputs and full investigation interchange remain future contracts.
The local `universe-build-plan` command accepts at most 65,536 bytes of v1
JSON, rejects duplicate and unknown fields, and checks engine-specific plan
semantics before construction. Schema validation cannot establish that a
repository UUID corresponds to the selected local repository.

`change-description-v1.json` describes the structural output of
`change-describe`. Its example is synthetic. Structural validation does not
verify the change digest, selected parent, path safety, repository identity or
Git object existence; consumers need semantic checks before trusting imported
descriptions. It is not yet a complete portable change or investigation model.

`universe-result-v1.json` describes CLI construction output. It identifies a
separately retained canonical plan by digest and distinguishes a constructed
tree from conflicts, unsupported operations, cancellation and failure. Result
objects do not embed the input plan. The schema checks basic status consistency,
not Git object existence, conflict-path safety or the truth of reference quality.

## Universe plan v2: supplied patch operations

The v2 schema adds `apply_patch` alongside `apply_commit_diff`. Each patch is
embedded as canonical base64 of 1–32,768 bytes; the complete JSON input and
canonical output are limited to 65,536 bytes and 30 operations. The plan ID is
SHA-256 of compact, sorted-key ASCII JSON including the patch bytes. Identical
content and semantic inputs yield the same ID; changing the patch changes the
ID. The parser rejects duplicate/unknown fields and noncanonical base64 in
addition to structural validation. Structural schema validation alone does not
enforce all base64 and aggregate-byte requirements. Retained plans contain the
actual patch, not merely a digest, and may include confidential source data.

An `apply_patch` operation applies the supplied bytes with Git's cached 3-way
policy. It does not assert authorship, repository membership, pull-request
provenance, cherry-pick equivalence or merge reconstruction. Missing base blob
objects, malformed patches and unsafe paths can cause failure or conflict;
neither should be interpreted as a verified runtime result.

An `apply_pull_request_patch` operation uses the same patch policy but records
user-asserted GitHub owner, repository, PR number and pinned base/head IDs.
Those fields and the patch bytes contribute to the plan identity. They are
not verified against GitHub or proof that the patch came from that PR; this
operation performs no network access. Names and patch contents can be private.

V2 also permits an ordered commit series and a distinct user-asserted squashed
PR patch. Each series member is applied as a separate synthetic commit; the
failure index identifies the enclosing operation. A squashed patch is applied
once and does not prove that a historical GitHub squash took place. The total
number of expanded commit and patch steps is limited to 30.

A `merge_commit` operation merges the current synthetic commit and the pinned
incoming commit with Git's three-way merge. Success creates a synthetic commit
with both parents. Conflicts return `merge_conflict` with available stage entries
and no result tree. Historical manual resolutions require separate evidence.

A top-level `revert_commit_diff` operation applies the inverse of the selected
commit diff to the current tree. A merge commit still needs an explicit mainline.
The operation creates a synthetic commit and preserves intervening history.
