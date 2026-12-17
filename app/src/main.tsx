import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';

import './style.css';

import { signIn, signInSilently } from './client';
import { Dashboard } from './Dashboard';
import type { Period, Range } from './logic';
import { Review } from './Review';
import { Usage } from './Usage';

const TABS = { dashboard: 'Active agents', usage: 'Total usage', agent: 'Agent detail', review: 'Review identities' } as const;
type Tab = keyof typeof TABS;

function App() {
  const [user, setUser] = useState<string | null>();
  const [error, setError] = useState('');
  const [view, setView] = useState<Tab>('dashboard');
  const [agent, setAgent] = useState<string>();
  const [range, setRange] = useState<Range>('30');
  const [period, setPeriod] = useState<Period>('day');
  const [version, setVersion] = useState(0);

  useEffect(() => {
    signInSilently()
      .then((s) => setUser(s?.isAuthenticated ? (s.user?.email ?? 'unknown') : null))
      .catch((e: Error) => { setError(e.message); setUser(null); });
  }, []);

  if (user === undefined) return <main><p className="empty">Connecting to Fabric…</p></main>;
  if (user === null) {
    const start = () => signIn().then((s) => setUser(s.user?.email ?? 'unknown')).catch((e: Error) => setError(e.message));
    return (
      <main className="signin">
        <h1>Agent Ops</h1>
        <p>Sign in with your Fabric account to see which agents are active in your tenant.</p>
        <button className="primary" onClick={start}>Sign in</button>
        {error && <p className="error" role="alert">{error}</p>}
      </main>
    );
  }
  return (
    <main>
      <header className="top">
        <h1>Agent Ops</h1>
        <nav>
          {(Object.keys(TABS) as Tab[]).map((t) => (
            <button key={t} aria-current={view === t ? 'page' : undefined} onClick={() => setView(t)}>{TABS[t]}</button>
          ))}
        </nav>
      </header>
      {/* These two stay mounted, so a refresh in progress survives switching tabs. */}
      <div hidden={view !== 'dashboard'}><Dashboard version={version} onReview={() => setView('review')} /></div>
      {(view === 'usage' || view === 'agent') && (
        <Usage key={view} one={view === 'agent'} agent={agent} version={version} range={range} period={period}
          onAgent={(key) => { setAgent(key); setView('agent'); }} onRange={setRange} onPeriod={setPeriod} onReview={() => setView('review')} />
      )}
      <div hidden={view !== 'review'}><Review user={user} onRefreshed={() => setVersion((v) => v + 1)} /></div>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
