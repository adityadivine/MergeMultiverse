# Agent instructions

Read PLAN.md, PROGRESS.md and relevant architecture and security documents before changes. Preserve user work. Keep progress and exact verification evidence current; distinguish implemented, verified and blocked work. Never invent outcomes or mark a milestone done solely because code exists.

Use dedicated `feat/mNN-description` branches, PRs and squash merges. Never push directly to main or force push. The maintainer has authorized milestone PR creation and squash merging in the current session; follow branch protection and require passing checks on the exact head. Do not merge incomplete milestones. The empty repository requires a base branch before a PR can exist; resolve bootstrap explicitly rather than silently bypassing this rule.

Never run repository-provided code on the host. Git operations must isolate configuration, hooks, helpers and transports; never mutate source repositories. Execution requires explicit approval tied to the exact plan, a verified isolation policy and bounded resources; fail closed. Never download models or images automatically. No paid infrastructure, hidden telemetry, committed secrets or automatic remote modifications.

Use argument arrays, bounded inputs and operations, validated paths and explicit trust boundaries. Record unknowns and incomplete history. Test real paths and adversarial cases, including changes to original worktrees, reference quality and failure classification. A mock is not evidence of actual container isolation or inference. Update contracts and security documents when behavior changes. Definition of done includes implementation, meaningful tests, exact-head CI, documentation and honest limitations.
