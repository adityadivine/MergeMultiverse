import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { DocsView } from './DocsView';

type TabId =
  | 'overview'
  | 'multiverse'
  | 'commutativity'
  | 'dependencies'
  | 'evidence'
  | 'docs'
  | 'ai';

interface UniverseRow {
  id: string;
  label: string;
  sequence: string;
  status: 'constructed' | 'conflict';
  tree: string;
  epistemic: string;
  y: number;
}

const SYNTHETIC_UNIVERSES: UniverseRow[] = [
  {
    id: 'u-ref',
    label: 'Reference (Actual)',
    sequence: 'B → A → C',
    status: 'constructed',
    tree: 'a1b2c3d4e5f6',
    epistemic: 'SYNTHETIC_DEMO',
    y: 34,
  },
  {
    id: 'u-rev',
    label: 'Reversed Order',
    sequence: 'B → C → A',
    status: 'conflict',
    tree: '—',
    epistemic: 'SYNTHETIC_DEMO',
    y: 84,
  },
  {
    id: 'u-omit-a',
    label: 'Historical Omission (no A)',
    sequence: 'B → C',
    status: 'constructed',
    tree: 'f6e5d4c3b2a1',
    epistemic: 'SYNTHETIC_DEMO',
    y: 134,
  },
  {
    id: 'u-omit-c',
    label: 'Historical Omission (no C)',
    sequence: 'B → A',
    status: 'constructed',
    tree: '998877665544',
    epistemic: 'SYNTHETIC_DEMO',
    y: 184,
  },
];

const MATRIX_NAMES = ['PR A', 'PR B', 'PR C'];
const SYNTHETIC_MATRIX = [
  { name: 'PR A', cells: ['—', 'CONFLICT', 'SAME'] },
  { name: 'PR B', cells: ['CONFLICT', '—', 'DIFF'] },
  { name: 'PR C', cells: ['SAME', 'DIFF', '—'] },
];

const SYNTHETIC_DEPS = [
  {
    from: 'PR C',
    to: 'PR A',
    type: 'TEXTUAL',
    epistemic: 'DETERMINISTIC_FINDING',
    evidence: 'conflict_path:config/schema.json',
  },
  {
    from: 'PR A',
    to: 'PR B',
    type: 'STRUCTURAL',
    epistemic: 'STATIC_INFERENCE',
    evidence: 'shared_path:src/parser.py',
  },
];

const CLI_SNIPPET = [
  'mergemultiverse history ./repo --limit 50',
  'mergemultiverse commutativity ./repo <BASE> <A> <B>',
  'mergemultiverse dependencies ./repo <BASE> <A> <B> <C>',
  'mergemultiverse experiment-preflight --runtime docker',
  'mergemultiverse serve --allowed-origin http://127.0.0.1:5173',
].join('\n');

const TABS: { id: TabId; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'multiverse', label: 'Multiverse' },
  { id: 'commutativity', label: 'Commutativity' },
  { id: 'dependencies', label: 'Dependencies' },
  { id: 'evidence', label: 'Evidence' },
  { id: 'docs', label: 'Docs' },
  { id: 'ai', label: 'Local AI' },
];

export function App() {
  const [tab, setTab] = useState<TabId>('overview');
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [hoveredUniverse, setHoveredUniverse] = useState<string | null>(null);
  const [selectedPair, setSelectedPair] = useState<{
    a: string;
    b: string;
    result: string;
  } | null>(null);
  const [copiedCli, setCopiedCli] = useState(false);
  const [importedName, setImportedName] = useState<string | null>(null);
  const [importedError, setImportedError] = useState<string | null>(null);
  const [engineUrl, setEngineUrl] = useState('http://127.0.0.1:8765');
  const [sessionToken, setSessionToken] = useState('');
  const [engineStatus, setEngineStatus] = useState<string>('Disconnected (Static Mode)');
  const [isConnected, setIsConnected] = useState(false);

  const tablistRef = useRef<HTMLDivElement | null>(null);
  const [indicator, setIndicator] = useState({ left: 0, width: 0, ready: false });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useLayoutEffect(() => {
    const container = tablistRef.current;
    if (!container) return;
    const activeEl = container.querySelector<HTMLButtonElement>('[aria-selected="true"]');
    if (!activeEl) return;
    setIndicator({
      left: activeEl.offsetLeft,
      width: activeEl.offsetWidth,
      ready: true,
    });
  }, [tab]);

  const handleCopyCli = async () => {
    try {
      await navigator.clipboard.writeText(CLI_SNIPPET);
      setCopiedCli(true);
      window.setTimeout(() => setCopiedCli(false), 1600);
    } catch {
      setCopiedCli(false);
    }
  };

  const handleConnect = async () => {
    setEngineStatus('Checking loopback engine...');
    try {
      const parsed = new URL(engineUrl);
      if (!['127.0.0.1', 'localhost', '[::1]'].includes(parsed.hostname)) {
        setIsConnected(false);
        setEngineStatus('Rejected: only loopback engine URLs are allowed.');
        return;
      }
      const res = await fetch(`${parsed.origin}/capabilities`, {
        headers: sessionToken ? { Authorization: `Bearer ${sessionToken}` } : {},
      });
      if (!res.ok) {
        setIsConnected(false);
        setEngineStatus(`Engine responded HTTP ${res.status} (check session token).`);
        return;
      }
      const data = (await res.json()) as { version?: string };
      setIsConnected(true);
      setEngineStatus(`Connected (engine ${data.version ?? 'unknown'})`);
    } catch {
      setIsConnected(false);
      setEngineStatus('Could not reach local engine (is `mergemultiverse serve` running?).');
    }
  };

  const handleImport = async (file: File | undefined) => {
    if (!file) return;
    setImportedError(null);
    if (file.size > 4 * 1024 * 1024) {
      setImportedError('Artifact exceeds 4 MiB browser import limit.');
      return;
    }
    try {
      const text = await file.text();
      const parsed: unknown = JSON.parse(text);
      if (!parsed || typeof parsed !== 'object') {
        setImportedError('Artifact must be a JSON object.');
        return;
      }
      setImportedName(file.name);
    } catch {
      setImportedError('Could not parse JSON investigation artifact.');
    }
  };

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand-row">
          <svg
            className="brand-mark"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <circle cx="6" cy="12" r="2.5" />
            <circle cx="18" cy="6" r="2.5" />
            <circle cx="18" cy="18" r="2.5" />
            <path d="M8.5 11.2 15.5 7.2" />
            <path d="M8.5 12.8 15.5 16.8" />
          </svg>
          <div>
            <p className="eyebrow">MERGEMULTIVERSE</p>
            <span className="mode-pill">
              <span className={isConnected ? 'status-dot connected' : 'status-dot'} />
              {isConnected ? 'Connected Mode · Loopback Engine' : 'Static Mode · Local Engine Disconnected'}
            </span>
          </div>
        </div>

        <div className="topbar-controls">
          <nav aria-label="Workspaces" className="tabs" role="tablist" ref={tablistRef}>
            {indicator.ready && (
              <span
                className="tab-indicator"
                aria-hidden="true"
                style={{
                  width: `${indicator.width}px`,
                  transform: `translateX(${indicator.left}px)`,
                }}
              />
            )}
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={tab === t.id}
                className={tab === t.id ? 'tab active' : 'tab'}
                onClick={() => setTab(t.id)}
              >
                {t.label}
              </button>
            ))}
          </nav>

          <button
            type="button"
            className="theme-btn"
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            onClick={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
          >
            {theme === 'dark' ? 'Light' : 'Dark'}
          </button>
        </div>
      </header>

      <main key={tab} className="panel-stage">
        {tab === 'overview' && (
          <>
            <div className="hero">
              <h1>What if software had evolved differently?</h1>
              <p className="lead">
                A local-first laboratory for constructing, comparing, and investigating alternative
                development histories with reproducible evidence.
              </p>
              <div className="hero-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setTab('multiverse')}
                >
                  Explore Synthetic Demo
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setTab('docs')}
                >
                  Read Easy Docs
                </button>
              </div>
            </div>

            <div className="steps-strip" aria-label="How MergeMultiverse works">
              <div className="step-card" style={{ animationDelay: '0ms' }}>
                <span className="step-num">01 / PICK</span>
                <h3>Choose base & changes</h3>
                <p>Select a pinned commit and the historical changes you want to replay.</p>
              </div>
              <div className="step-card" style={{ animationDelay: '60ms' }}>
                <span className="step-num">02 / REPLAY</span>
                <h3>Build alternative orders</h3>
                <p>Construct universes in isolated private workspaces without touching your repo.</p>
              </div>
              <div className="step-card" style={{ animationDelay: '120ms' }}>
                <span className="step-num">03 / COMPARE</span>
                <h3>Verify with evidence</h3>
                <p>Inspect trees, conflicts, dependencies, and minimal failure sequences.</p>
              </div>
            </div>

            <section className="panel" aria-labelledby="capabilities">
              <div className="panel-header">
                <h2 id="capabilities">What you can investigate</h2>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setTab('docs')}
                >
                  Step-by-step guide →
                </button>
              </div>
              <div className="feature-grid">
                <div className="feature-item">
                  <h3>Alternative Universes</h3>
                  <p>Reorder, omit, or transplant commits to test counterfactual timelines.</p>
                </div>
                <div className="feature-item">
                  <h3>Commutativity Matrix</h3>
                  <p>See if A → B and B → A produce the same tree, different trees, or conflicts.</p>
                </div>
                <div className="feature-item">
                  <h3>Hidden Dependencies</h3>
                  <p>Separate file-overlap hints from real order-dependent conflicts.</p>
                </div>
                <div className="feature-item">
                  <h3>Failure Minimization</h3>
                  <p>Automatically shrink a failing sequence to the smallest reproducible set.</p>
                </div>
                <div className="feature-item">
                  <h3>Isolated Execution</h3>
                  <p>Run checks inside non-root, offline containers with human-only approval.</p>
                </div>
                <div className="feature-item">
                  <h3>Optional Local AI</h3>
                  <p>Connect your local Ollama model for cited Q&amp;A. Zero cloud APIs required.</p>
                </div>
              </div>
            </section>

            <section className="panel" aria-labelledby="status">
              <div className="panel-header">
                <h2 id="status">Project status</h2>
                <span className="tag tag-accent">Local-first · MIT</span>
              </div>
              <p>
                Static mode displays clearly labeled synthetic demonstrations and imported
                investigation artifacts. Local repository analysis, universe construction and
                execution are not available yet in this browser interface.
              </p>
              <p className="muted">
                Run the deterministic engine locally via CLI (<code>mergemultiverse</code>).
                No paid APIs, cloud backend, or hidden telemetry are required.
              </p>
            </section>

            <div className="grid-2">
              <section className="panel" aria-labelledby="cli">
                <div className="panel-header">
                  <h2 id="cli">CLI quick-start</h2>
                </div>
                <div className="code-wrap">
                  <button
                    type="button"
                    className="btn btn-copy"
                    onClick={() => void handleCopyCli()}
                  >
                    {copiedCli ? 'Copied' : 'Copy'}
                  </button>
                  <pre className="code">{CLI_SNIPPET}</pre>
                </div>
              </section>

              <section className="panel" aria-labelledby="connect">
                <div className="panel-header">
                  <h2 id="connect">Connect local engine</h2>
                  <span className="tag">Optional</span>
                </div>
                <p className="muted">
                  Session tokens stay strictly in memory and are never persisted to browser storage.
                </p>
                <div className="connect-row">
                  <input
                    className="input"
                    type="url"
                    aria-label="Local engine URL"
                    value={engineUrl}
                    onChange={(e) => setEngineUrl(e.target.value)}
                  />
                  <input
                    className="input"
                    type="password"
                    aria-label="Ephemeral session token"
                    placeholder="Session token"
                    value={sessionToken}
                    onChange={(e) => setSessionToken(e.target.value)}
                  />
                  <button type="button" className="btn" onClick={() => void handleConnect()}>
                    Connect
                  </button>
                </div>
                <p className="muted" role="status">{engineStatus}</p>
              </section>
            </div>
          </>
        )}

        {tab === 'multiverse' && (
          <section className="panel" aria-labelledby="mv-heading">
            <div className="panel-header">
              <h2 id="mv-heading">Multiverse Explorer (Synthetic Demo)</h2>
              <span className="tag">SYNTHETIC_DEMO</span>
            </div>
            <p className="muted">
              Hover a branch or row to highlight the corresponding alternative history from base B.
            </p>
            <div className="graph-box">
              <svg
                className="graph"
                viewBox="0 0 660 220"
                role="img"
                aria-label="Synthetic universe divergence graph from base B"
              >
                {SYNTHETIC_UNIVERSES.map((u, idx) => {
                  const active = hoveredUniverse === null || hoveredUniverse === u.id;
                  const stroke = u.status === 'conflict' ? 'var(--conflict)' : 'var(--accent)';
                  return (
                    <g key={u.id} style={{ opacity: active ? 1 : 0.3, transition: 'opacity 200ms' }}>
                      <path
                        className="edge-path"
                        d={`M 74 109 C 145 109, 145 ${u.y}, 216 ${u.y}`}
                        fill="none"
                        stroke={stroke}
                        strokeWidth={hoveredUniverse === u.id ? 2.6 : 1.75}
                        style={{ animationDelay: `${idx * 75}ms` }}
                      />
                      <g
                        className="graph-node"
                        style={{ animationDelay: `${idx * 75 + 110}ms` }}
                        onMouseEnter={() => setHoveredUniverse(u.id)}
                        onMouseLeave={() => setHoveredUniverse(null)}
                      >
                        <rect
                          x="216"
                          y={u.y - 16}
                          width="270"
                          height="32"
                          rx="5"
                          fill="var(--surface)"
                          stroke={hoveredUniverse === u.id ? stroke : 'var(--border-strong)'}
                        />
                        <text
                          x="230"
                          y={u.y + 4}
                          fill="var(--text)"
                          fontSize="12"
                          fontFamily="ui-monospace, SFMono-Regular, monospace"
                        >
                          {u.sequence}
                        </text>
                        <text
                          x="472"
                          y={u.y + 4}
                          textAnchor="end"
                          fill={stroke}
                          fontSize="11"
                          fontWeight="600"
                        >
                          {u.status}
                        </text>
                      </g>
                    </g>
                  );
                })}
                <circle
                  cx="56"
                  cy="109"
                  r="18"
                  fill="var(--surface-raised)"
                  stroke="var(--accent)"
                  strokeWidth="2"
                />
                <text
                  x="56"
                  y="114"
                  textAnchor="middle"
                  fill="var(--text)"
                  fontSize="13"
                  fontWeight="700"
                >
                  B
                </text>
              </svg>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Universe</th>
                  <th>Sequence</th>
                  <th>Status</th>
                  <th>Tree</th>
                  <th>Classification</th>
                </tr>
              </thead>
              <tbody>
                {SYNTHETIC_UNIVERSES.map((u, idx) => (
                  <tr
                    key={u.id}
                    className={hoveredUniverse === u.id ? 'row-highlight' : undefined}
                    style={{ animationDelay: `${idx * 45}ms` }}
                    onMouseEnter={() => setHoveredUniverse(u.id)}
                    onMouseLeave={() => setHoveredUniverse(null)}
                  >
                    <td>{u.label}</td>
                    <td className="mono">{u.sequence}</td>
                    <td>
                      <span className={u.status === 'conflict' ? 'tag tag-conflict' : 'tag tag-same'}>
                        {u.status}
                      </span>
                    </td>
                    <td className="mono">{u.tree}</td>
                    <td>{u.epistemic}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {tab === 'commutativity' && (
          <section className="panel" aria-labelledby="comm-heading">
            <div className="panel-header">
              <h2 id="comm-heading">Pairwise Commutativity Matrix (Synthetic Demo)</h2>
              <span className="tag">Tree-level only</span>
            </div>
            <p className="muted">
              Select any pair to inspect its classification scope. Scoped to textual replay and
              resulting tree identity; does not claim universal semantic equivalence.
            </p>
            <table>
              <thead>
                <tr>
                  <th>Change</th>
                  {MATRIX_NAMES.map((name) => (
                    <th key={name}>{name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {SYNTHETIC_MATRIX.map((row, rowIdx) => (
                  <tr key={row.name} style={{ animationDelay: `${rowIdx * 45}ms` }}>
                    <th scope="row">{row.name}</th>
                    {row.cells.map((cell, colIdx) => {
                      const cls =
                        cell === '—'
                          ? 'cell-btn cell-none'
                          : `cell-btn cell-${cell.toLowerCase()}`;
                      return (
                        <td key={colIdx}>
                          <button
                            type="button"
                            className={cls}
                            disabled={cell === '—'}
                            onClick={() =>
                              setSelectedPair({
                                a: row.name,
                                b: MATRIX_NAMES[colIdx],
                                result: cell,
                              })
                            }
                          >
                            {cell}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            {selectedPair && (
              <div className="detail-banner" role="status">
                <strong>
                  {selectedPair.a} ↔ {selectedPair.b}: {selectedPair.result}
                </strong>{' '}
                —{' '}
                {selectedPair.result === 'SAME' &&
                  'Both orders constructed identical Git trees (observed tree-level commutativity).'}
                {selectedPair.result === 'DIFF' &&
                  'Both orders constructed cleanly but produced different resulting trees.'}
                {selectedPair.result === 'CONFLICT' &&
                  'At least one replay order encountered a textual merge conflict.'}
              </div>
            )}
          </section>
        )}

        {tab === 'dependencies' && (
          <section className="panel" aria-labelledby="dep-heading">
            <div className="panel-header">
              <h2 id="dep-heading">Dependency Explorer (Synthetic Demo)</h2>
              <span className="tag">Evidence-backed</span>
            </div>
            <table>
              <thead>
                <tr>
                  <th>From</th>
                  <th>To</th>
                  <th>Type</th>
                  <th>Epistemic</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {SYNTHETIC_DEPS.map((d, i) => (
                  <tr key={i} style={{ animationDelay: `${i * 55}ms` }}>
                    <td>{d.from}</td>
                    <td>{d.to}</td>
                    <td>
                      <span className="tag">{d.type}</span>
                    </td>
                    <td>{d.epistemic}</td>
                    <td className="mono">{d.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {tab === 'evidence' && (
          <section className="panel" aria-labelledby="ev-heading">
            <div className="panel-header">
              <h2 id="ev-heading">Evidence & Investigation Import</h2>
              <span className="tag">Client-side only</span>
            </div>
            <p className="muted">
              Import a JSON investigation artifact locally in your browser. Files never leave this
              device.
            </p>
            <label className="file-label">
              Import JSON artifact (max 4 MiB):
              <input
                type="file"
                accept="application/json,.json"
                onChange={(e) => void handleImport(e.target.files?.[0])}
              />
            </label>
            {importedName && <p className="ok">Loaded local artifact: {importedName}</p>}
            {importedError && <p className="err">{importedError}</p>}
          </section>
        )}

        {tab === 'docs' && <DocsView />}

        {tab === 'ai' && (
          <section className="panel" aria-labelledby="ai-heading">
            <div className="panel-header">
              <h2 id="ai-heading">Optional Local AI Assistant</h2>
              <span className="tag">Loopback only</span>
            </div>
            <p>
              <strong>Status:</strong> Unavailable in Static Mode. The deterministic laboratory
              remains fully functional without AI.
            </p>
            <p className="muted">
              When running locally, connect an existing loopback Ollama instance
              (<code>http://127.0.0.1:11434</code>). No models are downloaded automatically and no
              cloud APIs are used. AI cannot grant experiment execution approval.
            </p>
          </section>
        )}
      </main>
    </div>
  );
}
