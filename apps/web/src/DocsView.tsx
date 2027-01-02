interface DocSection {
  id: string;
  title: string;
  plain: string;
  steps: string[];
  command?: string;
}

const DOC_SECTIONS: DocSection[] = [
  {
    id: 'getting-started',
    title: '1. Getting Started',
    plain:
      'Think of MergeMultiverse like a safe time-machine for Git. It lets you try "what if" orders of commits without ever touching your real repository.',
    steps: [
      'Use this website (Static Mode) to explore the clearly labeled synthetic demo or open a saved JSON investigation file.',
      'To test your own real Git repository, run the local engine (`mergemultiverse`) on your computer.',
      'No paid accounts, cloud servers, or tracking are needed.',
    ],
    command: 'uv run --directory engine mergemultiverse status',
  },
  {
    id: 'history',
    title: '2. Reading Git History & Changes',
    plain:
      'First, see which commits happened in your repo and which files each commit touched. Your original folder is never changed.',
    steps: [
      'Pick a local Git repository folder.',
      'List recent commits with a safe cap (for example, 50 commits).',
      'Inspect a single commit to see which files it added, edited, or deleted.',
    ],
    command: 'mergemultiverse history ./repo --limit 50\nmergemultiverse changes ./repo <COMMIT_SHA>',
  },
  {
    id: 'universes',
    title: '3. Alternative Universes',
    plain:
      'A "universe" is one possible timeline: start at a base commit, then apply a chosen list of changes in a chosen order.',
    steps: [
      'Choose a starting commit (your base B).',
      'Pick the commits you want to replay (for example A, C, and D).',
      'Try a different order (like B → C → A) or leave one out (B → C) to see if it still builds cleanly or hits a conflict.',
    ],
    command: 'mergemultiverse universe-build ./repo <BASE> <A> <B>',
  },
  {
    id: 'commutativity',
    title: '4. Commutativity (Does order matter?)',
    plain:
      'Checks whether applying A then B gives the exact same result as applying B then A.',
    steps: [
      'Pick a base commit and two commits A and B.',
      'MergeMultiverse builds both B → A and A → B automatically.',
      'Read the plain result: SAME (identical Git trees), DIFF (both applied cleanly, different final files), or CONFLICT (at least one order clashed).',
      'Remember: identical trees only check files, not whether tests pass.',
    ],
    command: 'mergemultiverse commutativity ./repo <BASE> <A> <B>',
  },
  {
    id: 'dependencies',
    title: '5. Finding Hidden Dependencies',
    plain:
      'Sometimes two commits look unrelated, yet one secretly needs the other. This tool spots both overlapping files and order-dependent conflicts.',
    steps: [
      'Give the base commit and a list of commits to compare.',
      'MergeMultiverse compares pairs within your safety budget (`--max-pairs`).',
      'Each link is clearly labeled: STATIC_INFERENCE (just touched the same file) vs. DETERMINISTIC_FINDING (actually conflicted or diverged when reordered).',
    ],
    command: 'mergemultiverse dependencies ./repo <BASE> <A> <B> <C> --max-pairs 20',
  },
  {
    id: 'interactions',
    title: '6. Higher-Order Interactions (3+ changes)',
    plain:
      'Sometimes A works, B works, C works, and every pair works—but putting A + B + C together breaks.',
    steps: [
      'Provide a list of changes and a test check (oracle).',
      'The engine tests single changes, pairs, and triples within your evaluation budget.',
      'It only marks an interaction as verified if every smaller combination passed while the bigger group failed.',
    ],
  },
  {
    id: 'minimization',
    title: '7. Failure Minimization (Find the smallest culprit)',
    plain:
      'If a chain of 10 changes breaks something, minimization automatically shrinks the list to the smallest group that still triggers the exact same error.',
    steps: [
      'Start with a failing sequence and its normalized failure fingerprint.',
      'The tool removes chunks and re-tests while keeping the original order.',
      'It stops with an honest label: ONE_MINIMAL (every single removal was tested), LOCALLY_MINIMAL, or BEST_OBSERVED_CANDIDATE (if the budget ran out).',
    ],
  },
  {
    id: 'counterfactual',
    title: '8. Historical Omission & Abandoned Branches',
    plain:
      'Answer two everyday questions: "What if we had never merged change X?" and "Can this old unmerged branch still fit onto today\'s code?"',
    steps: [
      'Use omission mode to replay history without a specific commit.',
      'Compare omission with the full sequence to see how the final tree changes.',
      'Use branch transplantation to replay an abandoned branch onto a newer base commit and see if it applies cleanly.',
    ],
  },
  {
    id: 'experiments',
    title: '9. Safe Isolated Experiments & Approval',
    plain:
      'Code from a repository is never run directly on your main computer. It runs inside a locked-down container with no internet access.',
    steps: [
      'Check that Docker or Podman is ready with the preflight command.',
      'Create an experiment plan (it gets a unique SHA-256 fingerprint).',
      'A human must approve that exact fingerprint. If anything in the plan changes, approval is wiped automatically. AI cannot approve experiments.',
    ],
    command: 'mergemultiverse experiment-preflight --runtime docker',
  },
  {
    id: 'reports',
    title: '10. Reports & Evidence Import/Export',
    plain:
      'Every finding can be saved or shared as a clean file so anyone else can inspect the exact evidence behind it.',
    steps: [
      'Export investigations as JSON, CSV (protected against spreadsheet formula tricks), Markdown, or HTML (protected against script injection).',
      'Open the Evidence tab in this website to load a saved JSON artifact locally in your browser. Nothing is uploaded anywhere.',
    ],
  },
  {
    id: 'connect',
    title: '11. Connecting the Local Engine to the Website',
    plain:
      'Want the browser UI to talk to your local engine? Start the loopback server on your own machine—only your computer can reach it.',
    steps: [
      'Run `mergemultiverse serve` in your terminal.',
      'Copy the temporary session token printed in the terminal.',
      'Paste the token into "Connect local engine" on the Overview tab and click Connect. The token stays strictly in memory and disappears when you refresh.',
    ],
    command: 'mergemultiverse serve --allowed-origin https://adityadivine.github.io',
  },
  {
    id: 'ai',
    title: '12. Optional Local AI (Ollama)',
    plain:
      'You never need AI to use MergeMultiverse. If you already have Ollama running locally, you can ask questions grounded in your evidence.',
    steps: [
      'Start your existing local Ollama app at `http://127.0.0.1:11434`.',
      'No models are downloaded automatically, and there is zero fallback to paid cloud APIs.',
      'Every AI answer must cite real evidence IDs and cannot pretend a guess is a verified fact.',
    ],
  },
];

export function DocsView() {
  return (
    <div className="docs-layout">
      <aside className="docs-nav" aria-label="Documentation sections">
        <p className="docs-nav-title">On this page</p>
        {DOC_SECTIONS.map((sec) => (
          <a key={sec.id} href={`#doc-${sec.id}`} className="docs-link">
            {sec.title}
          </a>
        ))}
      </aside>

      <div className="docs-content">
        <div className="panel-header" style={{ marginBottom: '0.75rem' }}>
          <h2>Easy Step-by-Step Guide</h2>
          <span className="tag tag-accent">Plain English · Every Feature</span>
        </div>
        <p className="muted" style={{ marginBottom: '1rem' }}>
          Everything MergeMultiverse can do, explained simply with zero jargon.
        </p>

        {DOC_SECTIONS.map((sec, idx) => (
          <section
            key={sec.id}
            id={`doc-${sec.id}`}
            className="panel doc-card"
            style={{ animationDelay: `${Math.min(idx * 35, 280)}ms` }}
          >
            <h3>{sec.title}</h3>
            <p className="doc-plain">{sec.plain}</p>
            <ol className="doc-steps">
              {sec.steps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
            {sec.command && <pre className="code">{sec.command}</pre>}
          </section>
        ))}
      </div>
    </div>
  );
}
