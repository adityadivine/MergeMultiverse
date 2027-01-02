# Threat model

Treat repositories, Git metadata and configuration, remote URLs, manifests, patches, artifacts, experiment outputs and model context as hostile. Assets include host files, credentials, original repositories, execution policy and result integrity. Attacks include hooks, filters, submodules, LFS, external helpers, path traversal, symlinks, resource exhaustion, SSRF, rebinding, malicious SQL/HTML/CSV, unsafe deserialization and indirect prompt injection. Disable or isolate Git configuration, hooks and external helpers; never shell-interpolate inputs. Restrict paths, size, time and output. Container policy must be tested against escape and resource abuse and must not receive host credentials. Bind API to loopback, authenticate requests, validate origins/host and defend against rebinding; loopback alone is not authorization. Data exports must not include local secrets. Treat container and AI output as untrusted. These are design requirements, not verified controls.

## Trust boundaries and verification plan

| Entry | Threat | Required control and evidence |
|---|---|---|
| Local or remote Git | Hooks, filters, config, transport helpers, submodules or path escape | Isolate configuration and execution, disable network by default, use argv arrays and bounded operations; adversarial Git integration tests and source-worktree integrity checks. |
| Build/test | Arbitrary commands, resource exhaustion, kernel attack | Explicit digest-bound approval, pinned available image, verified container isolation and budgets; real platform-specific adversarial tests. Containers are not a complete kernel security boundary. |
| Browser → local API | Malicious website or DNS rebinding | Loopback binding plus per-session auth and strict host/origin validation; actual cross-origin and rebinding tests. |
| Import/export | Malicious data, paths, SQL, HTML and CSV injection; secrets | Bounded validation and reference checks, parameterized SQL, safe rendering and CSV encoding, explicit export review; regression tests. |
| AI evidence/tools | Prompt injection and unauthorized actions | Treat retrieved material as data, scope tool capabilities and require deterministic approvals; adversarial tests of the real orchestration path. |

Risk acceptance, operating-system support and actual control effectiveness remain unverified until implementation and independent audit.


## M02 history reader (in progress)

The working-tree reader copies bounded Git metadata and objects into a temporary repository using POSIX descriptor-relative no-follow opens; it does not copy source Git configuration. It rejects alternate stores, symlinks, hard links, filesystem crossings, large snapshots and metadata that changes while being copied. Synthetic tests cover malformed source configuration, packed refs, shallow history, a symlink swap and a file mutation during copying. Windows and platforms lacking these APIs fail closed. The copy is not an atomic snapshot of the whole repository; concurrently changing refs and objects can still yield an incomplete or inconsistent view, and broader adversarial review remains outstanding. A bounded `git fsck --strict --full` now rejects corrupted object stores; a synthetic corrupted-object case is tested, but this does not prove complete safety against all malformed Git data. Do not use this preview with untrusted or concurrently modified repositories. Network safety of future remote acquisition remains unverified.


The in-progress public GitHub metadata adapter uses validated owner/repository components, a fixed HTTPS API host, default TLS verification, disabled proxies and redirects, bounded response size and a 15-second subprocess deadline. Requests are anonymous unless `--authenticated` explicitly selects the local token environment variable; the token is sent via child stdin and the HTTPS authorization header, not arguments or returned fields. Its parser only exports selected metadata fields. Offline tests cover validation, rate-limit/error handling, malicious remote fields and the actual network-disabled failure path. A real GitHub API response and authenticated access have not been tested through the adapter; remote cloning is not implemented.


The public GitHub history preview accepts only a full lowercase SHA-1 anchor and bounded page/size values. It treats pagination header links as a next-page signal only and reconstructs all requests on the fixed API host; it does not follow supplied link targets. A full page without a next link remains potentially incomplete. Fixture and network-disabled tests have passed, but live API behavior, remote acquisition and authenticated access are not verified.


Public default-branch resolution fetches metadata and then resolves the observed branch as a percent-encoded path segment on the same fixed API host. Unsupported branch names fail closed. The two requests are not atomic: a branch may move between them, and both retrieval times are recorded. No live API execution has been verified.


The token is validated before use and selected output fields are checked for accidental token inclusion. Redirects and proxies remain disabled for authenticated requests. These controls have fixture tests, not a live private-repository verification. Repository names, branch names and other selected metadata from an authenticated request may themselves be sensitive.


The M03 preview applies bounded patches to a private bare-repository index, without checkout; source repository configuration is not copied and Git receives a minimal environment and a system executable path. This reduces helper and worktree exposure but has not undergone a complete hostile-repository audit. Synthetic objects are discarded unless explicitly exported, and no build or test from the analyzed repository is executed. Do not use the preview on untrusted or concurrently modified repositories.

An optional pack export includes the constructed commit and everything reachable from it,
including base ancestry and potentially sensitive source content. It is not a sanitized
artifact. The export should exclude unrelated refs; a Git round-trip regression tests that
boundary, but it does not establish protection against all disclosure or filesystem races.

Change descriptions expose repository-relative paths and Git object identifiers;
these may reveal private information even though local filesystem paths and Git
configuration are not exported. A patch digest identifies the observed bytes,
not authorship, repository membership or trusted provenance.

Cooperative cancellation checks metadata copy and Git child execution and reaps
the direct Git child. It does not interrupt an individual filesystem operation,
and cancellation is not evidence of isolation against a malicious kernel or
arbitrary subprocess trees. Pack destination paths still require a trusted,
nonconcurrently modified parent directory.

V2 plans may contain caller-supplied patch bytes. They are bounded and applied
only to the private Git index with isolated Git configuration; malformed and
path-escaping patch fixtures must fail closed. Git processes complex untrusted
patch data, so these checks do not establish safety for hostile repositories or
patches. Base64 is encoding, not redaction: plans and resulting packs can contain
private source material and must be reviewed before sharing.

Three-way merge and inverse diff replay run inside the copied bare Git
repository. They use pinned object IDs, the existing Git time and output caps,
and no checkout. Merge conflict trees stay in the disposable object store.
These controls do not impose a hard aggregate disk quota on Git's temporary
objects. Hostile repositories remain outside the replay trust boundary.
