import { useState } from 'react';

type TabId =
  | 'overview'
  | 'multiverse'
  | 'commutativity'
  | 'dependencies'
  | 'evidence'
  | 'ai';

interface UniverseRow {
  id: string;
  label: string;
  sequence: string;
  status: string;
  tree: string;
  epistemic: string;
}

const SYNTHETIC_UNIVERSES: UniverseRow[] = [
  {
    id: 'u-ref',
    label: 'Reference (Actual)',
    sequence: 'B → A → C',
    status: 'constructed',
    tree: 'a1b2c3d4e5f6',
    epistemic: 'SYNTHETIC_DEMO',
  },
  {
    id: 'u-rev',
    label: 'Reversed Order',
    sequence: 'B → C → A',
    status: 'conflict',
    tree: '—',
    epistemic: 'SYNTHETIC_DEMO',
  },
  {
    id: 'u-omit-a',
    label: 'Historical Omission (no A)',
    sequence: 'B → C',
    status: 'constructed',
    tree: 'f6e5d4c3b2a1',
    epistemic: 'SYNTHETIC_DEMO',
  },
  {
    id: 'u-omit-c',
    label: 'Historical Omission (no C)',
    sequence: 'B → A',
    status: 'constructed',
    tree: '998877665544',
    epistemic: 'SYNTHETIC_DEMO',
  },
];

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

const TABS: { id: TabId; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'multiverse', label: 'Multiverse' },
  { id: 'commutativity', label: 'Commutativity' },
  { id: 'dependencies', label: 'Dependencies' },
  { id: 'evidence', label: 'Evidence' },
  { id: 'ai', label: 'Local AI' },
];

export function App() {
  const [tab, setTab] = useState<TabId>('overview');
  const [importedName, setImportedName] = useState<string | null>(null);
  const [importedError, setImportedError] = useState<string | null>(null);
  const [engineUrl, setEngineUrl] = useState('http://127.0.0.1:8765');
  const [sessionToken, setSessionToken] = useState('');
  const [engineStatus, setEngineStatus] = useState<string>('Disconnected (Static Mode)');

  const handleConnect = async () => {
    setEngineStatus('Checking loopback engine...');
    try {
      const parsed = new URL(engineUrl);
      if (!['127.0.0.1', 'localhost', '[::1]'].includes(parsed.hostname)) {
        setEngineStatus('Rejected: only loopback engine URLs are allowed.');
        return;
      }
      const res = await fetch(`${parsed.origin}/capabilities`, {
        headers: sessionToken ? { Authorization: `Bearer ${sessionToken}` } : {},
      });
      if (!res.ok) {
        setEngineStatus(`Engine responded HTTP ${res.status} (check session token).`);
        return;
      }
      const data = (await res.json()) as { version?: string };
      setEngineStatus(`Connected (engine ${data.version ?? 'unknown'})`);
    } catch {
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
        <div>
          <p className="eyebrow">MERGEMULTIVERSE</p>
          <span className="mode-pill">Static Mode · Local Engine Disconnected</span>
        </div>
        <nav aria-label="Workspaces" className="tabs" role="tablist">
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
      </header>

      <main>
        {tab === 'overview' && (
          <>
            <h1>What if software had evolved differently?</h1>
            <p className="lead">
              A local-first laboratory for constructing, comparing, and investigating alternative
              development histories with reproducible evidence.
            </p>
            <section className="panel" aria-labelledby="status">
              <h2 id="status">Project status</h2>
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
            <section className="panel" aria-labelledby="cli">
              <h2 id="cli">CLI quick-start</h2>
              <pre className="code">
                {[
                  'mergemultiverse history ./repo --limit 50',
                  'mergemultiverse commutativity ./repo <BASE> <A> <B>',
                  'mergemultiverse dependencies ./repo <BASE> <A> <B> <C>',
                  'mergemultiverse experiment-preflight --runtime docker',
                  'mergemultiverse serve --allowed-origin http://127.0.0.1:5173',
                ].join('\n')}
              </pre>
            </section>
            <section className="panel" aria-labelledby="connect">
              <h2 id="connect">Connect local engine (optional)</h2>
              <p className="muted">
                Session tokens are kept strictly in memory and never persisted to browser storage.
              </p>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.5rem' }}>
                <input
                  type="url"
                  aria-label="Local engine URL"
                  value={engineUrl}
                  onChange={(e) => setEngineUrl(e.target.value)}
                />
                <input
                  type="password"
                  aria-label="Ephemeral session token"
                  placeholder="Session token"
                  value={sessionToken}
                  onChange={(e) => setSessionToken(e.target.value)}
                />
                <button type="button" className="tab active" onClick={() => void handleConnect()}>
                  Connect
                </button>
              </div>
              <p className="muted" role="status">{engineStatus}</p>
            </section>
          </>
        )}

        {tab === 'multiverse' && (
          <section className="panel" aria-labelledby="mv-heading">
            <h2 id="mv-heading">Multiverse Explorer (Synthetic Demo)</h2>
            <p className="muted">
              Clearly labeled synthetic example illustrating branching alternative histories.
            </p>
            <svg
              className="graph"
              viewBox="0 0 640 160"
              role="img"
              aria-label="Synthetic universe divergence graph from base B"
            >
              <line x1="60" y1="80" x2="210" y2="35" stroke="#5b7a94" strokeWidth="2" />
              <line x1="60" y1="80" x2="210" y2="80" stroke="#c86b6b" strokeWidth="2" />
              <line x1="60" y1="80" x2="210" y2="125" stroke="#5b7a94" strokeWidth="2" />
              <circle cx="60" cy="80" r="14" fill="#1e2d3d" stroke="#91ddce" strokeWidth="2" />
              <text x="60" y="85" textAnchor="middle" fill="#edf3f5" fontSize="12">B</text>
              <rect x="210" y="20" width="180" height="30" rx="4" fill="#1e2d3d" stroke="#91ddce" />
              <text x="300" y="40" textAnchor="middle" fill="#edf3f5" fontSize="12">
                B → A → C (constructed)
              </text>
              <rect x="210" y="65" width="180" height="30" rx="4" fill="#2d1e22" stroke="#c86b6b" />
              <text x="300" y="85" textAnchor="middle" fill="#f5d0d0" fontSize="12">
                B → C → A (conflict)
              </text>
              <rect x="210" y="110" width="180" height="30" rx="4" fill="#1e2d3d" stroke="#6f90ab" />
              <text x="300" y="130" textAnchor="middle" fill="#edf3f5" fontSize="12">
                B → C (omission)
              </text>
            </svg>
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
                {SYNTHETIC_UNIVERSES.map((u) => (
                  <tr key={u.id}>
                    <td>{u.label}</td>
                    <td className="mono">{u.sequence}</td>
                    <td>{u.status}</td>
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
            <h2 id="comm-heading">Pairwise Commutativity Matrix (Synthetic Demo)</h2>
            <p className="muted">
              Scoped to textual replay and resulting tree identity. Does not claim universal
              semantic equivalence.
            </p>
            <table>
              <thead>
                <tr>
                  <th>Change</th>
                  <th>PR A</th>
                  <th>PR B</th>
                  <th>PR C</th>
                </tr>
              </thead>
              <tbody>
                {SYNTHETIC_MATRIX.map((row) => (
                  <tr key={row.name}>
                    <th scope="row">{row.name}</th>
                    {row.cells.map((cell, i) => (
                      <td key={i} className={`cell-${cell.toLowerCase()}`}>
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {tab === 'dependencies' && (
          <section className="panel" aria-labelledby="dep-heading">
            <h2 id="dep-heading">Dependency Explorer (Synthetic Demo)</h2>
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
                  <tr key={i}>
                    <td>{d.from}</td>
                    <td>{d.to}</td>
                    <td>{d.type}</td>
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
            <h2 id="ev-heading">Evidence & Investigation Import</h2>
            <p className="muted">
              Import a JSON investigation artifact locally in your browser. Files never leave this
              device.
            </p>
            <label className="file-label">
              Import JSON artifact:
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

        {tab === 'ai' && (
          <section className="panel" aria-labelledby="ai-heading">
            <h2 id="ai-heading">Optional Local AI Assistant</h2>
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
