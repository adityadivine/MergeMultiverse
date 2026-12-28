# Prior art and differentiation

Research date: 2026-12-28. This is an initial survey, not an exhaustive originality determination.

## Method

Searched the web, GitHub-indexed repositories, academic publications and official documentation for: `semantic merge conflicts speculative analysis Crystal`, `SafeMerge semantic merge verification`, `git merge-tree replay`, `GitHub merge queue merge groups`, `patch commutativity darcs`, `delta debugging failure inducing input`, `historical build reproduction`, `merge conflict prediction`, `metamorphic testing differential testing mutation testing`, and `variational execution software product line`. Sources below were selected for direct relevance. Tool capabilities and availability change; recheck before relying on a comparison in a release.

## Comparison

| Work | Overlap | Difference and limitation of this comparison |
|---|---|---|
| [Crystal / speculative analysis](https://homes.cs.washington.edu/~mernst/pubs/vc-conflicts-tse2013-abstract.html) | Proactively builds and tests speculative merges; identifies textual, build and test conflicts. | Closest conceptual prior art; this proposal emphasizes explicit bounded alternative histories, references and reproducible investigations. No claim that Crystal lacks every proposed capability. |
| [SafeMerge](https://arxiv.org/abs/1802.06551) | Semantic conflict-freedom using relational verification. | Proof-oriented analysis of supported programs; finite tests in this project cannot substitute for a proof. |
| [Darcs patch theory](https://darcs.net/Theory/Motivation) | Patch commutation and dependencies. | Formal patch relationships do not by themselves identify all behavioral dependencies; Git replay semantics differ. |
| [Git bisect](https://git-scm.com/docs/git-bisect), [cherry-pick](https://git-scm.com/docs/git-cherry-pick), [replay](https://git-scm.com/docs/git-replay), [merge-tree](https://git-scm.com/docs/git-merge-tree), [rerere](https://git-scm.com/docs/git-rerere), [rebase](https://git-scm.com/docs/git-rebase) | Real revision traversal, replay, merge and regression isolation primitives. | Primitives do not themselves define this project's full evidence and experiment workflow. Replay operations have distinct semantics; merge commits need explicit mainline selection. |
| [GitHub merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue), [Graphite](https://graphite.com/docs/merge-queue-optimizations), [Mergify](https://docs.mergify.com/merge-queue/queue-modes/) | Test speculative combinations and queue order; some use parallel speculation or failure isolation. | Primarily integrate pending changes into a protected branch. Historical counterfactual investigation is the proposed focus; vendors may offer overlapping features. |
| [Mergiraf](https://mergiraf.org/) | Syntax-aware merging. | Conflict resolution is not equivalent to reproducible observation of alternative histories. |
| [Delta debugging](https://arxiv.org/abs/cs/0012009) | Systematic reduction of failure-inducing circumstances. | Minimality is conditional on the oracle, search and unresolved outcomes, not necessarily global. |
| [BugSwarm](https://github.com/BugSwarm/bugswarm) and [ActionsRemaker](https://web.cs.ucdavis.edu/~rubio/includes/icse23-demo.pdf) | Historical build reproduction and mined CI evidence. | Historical environments and dependencies can disappear; successful reproduction must be measured, not assumed. |
| [Merge conflict prediction](https://ieeexplore.ieee.org/abstract/document/8870173) | Prioritizes likely merge scenarios. | Predictions are heuristics, not evidence that omitted scenarios are safe. |

## Design conclusion and open questions

The proposed differentiation is the combination of pinned alternative operation sequences, an explicitly qualified reference, bounded construction and execution, comparisons and minimization with portable evidence. Each component has substantial prior art. A search cannot establish novelty; investigate additional repository-mining, mutation/metamorphic testing, variational execution, product-line, automated repair and higher-order interaction literature before publication. In particular, compare experimental scope and reproducibility with Crystal and other speculative-merging research; do not market the project as the first of its kind. Historical experiments cannot establish the human decisions that would have occurred in an alternate past.

## Additional evidence and terminology

[Higher-order merge conflict detection](https://conf.researchr.org/details/icst-2020/icst-2020-Industry/8/Detecting-Higher-Order-Merge-Conflicts-in-Large-Software-Projects) uses static analysis to find potential build-breaking interactions in changes that do not textually conflict. In this literature “higher-order conflict” can mean a build or behavioral conflict between two changes; this project must distinguish that term from an interaction that requires three or more changes. [A characterization of Java merge conflicts](https://people.cs.vt.edu/nm8247/publications/Bowen-TOSEM-2022.pdf) studies textual, build and test conflicts. A negative static result cannot establish behavioral independence.

[Metamorphic testing](https://eprints.whiterose.ac.uk/110335/1/segura16-tse.pdf) checks relations across transformed inputs when a direct oracle is difficult. Such relations must be justified for each investigation; the mere act of reordering commits is not a correctness oracle. [Automated repair overfitting research](https://people.cs.umass.edu/~brun/pubs.php?bib=pubs%2Fbrun.bib&key=Smith15fse) demonstrates why passing the same tests used to select a change cannot establish general correctness. Independent tests and explicit observation coverage matter. These works motivate experiment design, not claims that this project implements repair or verification.

## Related methods and reproducibility

[Mutation testing](https://kelloggm.github.io/martinjkellogg.com/teaching/cs684-sp24/assets/mutation-testing.pdf) evaluates tests against injected changes; a historic change is not necessarily a deliberately seeded fault. [Differential testing](https://dblp.org/rec/journals/dtj/McKeeman98.html) compares implementations or outcomes, but a difference alone does not identify which result is correct. [VarexJ](https://meinicke.github.io/VarexJ/) shares execution across configurations, whereas this proposed design constructs separate histories and does not yet implement variational execution. A [repository-mining review](https://arxiv.org/abs/2204.08108) identifies threats around dataset selection and reproducibility; report sampling, unavailable artifacts and selection bias. Neither a passing test suite nor matching finite outputs establishes full semantic equivalence.
