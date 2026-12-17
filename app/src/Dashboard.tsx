import { useEffect, useState } from 'react';

import { Bars, Trend } from './charts';
import { dax } from './client';
import { ACTIONS, PERIODS, dayLabel, type Period, type Row } from './logic';

const LAST_30 = 'TREATAS ( { TRUE () }, dim_date[is_last_30_days] )';
const CARDS = ['Monthly Active Agents', 'Weekly Active Agents', 'Daily Active Agents', 'Agents per Person', 'Active Principals', 'Unreviewed Identities'];
const FOLLOWS_DATES = new Set(['Agents per Person', 'Active Principals', 'Unreviewed Identities']);

const cardCell = (m: string) =>
  `"${m}", ${FOLLOWS_DATES.has(m) ? `CALCULATE ( [${m}], dim_date[is_last_30_days] = TRUE () )` : `[${m}]`}`;
const trend = (p: Period, filter = '') =>
  `EVALUATE SUMMARIZECOLUMNS ( dim_date[${PERIODS[p]}], ${filter}"Active Agents", [Active Agents] + 0 ) ORDER BY dim_date[${PERIODS[p]}]`;

const QUERIES = {
  cards: `EVALUATE ROW ( ${[...CARDS, 'Last Loaded Day'].map(cardCell).join(', ')} )`,
  day: trend('day', 'TREATAS ( { TRUE () }, dim_date[is_loaded] ), '),
  week: trend('week'),
  month: trend('month'),
  matrix: `EVALUATE SUMMARIZECOLUMNS ( dim_surface[surface], dim_action[action], ${LAST_30}, "Active Agents", [Active Agents] )`,
  surfaces: `EVALUATE SUMMARIZECOLUMNS ( dim_surface[surface], ${LAST_30}, "Active Agents", [Active Agents] ) ORDER BY [Active Agents] DESC, dim_surface[surface]`,
  workspaces: `EVALUATE SUMMARIZECOLUMNS ( dim_workspace[workspace_id], dim_workspace[workspace_name], ${LAST_30}, "Active Agents", [Active Agents] ) ORDER BY [Active Agents] DESC, dim_workspace[workspace_name]`,
  unmapped: `EVALUATE unmapped_activities ORDER BY unmapped_activities[event_count] DESC`,
};
type Name = keyof typeof QUERIES;

export function Dashboard({ version, onReview }: { version: number; onReview: () => void }) {
  const [data, setData] = useState<Record<Name, Row[]> | null>(null);
  const [error, setError] = useState('');
  const [period, setPeriod] = useState<Period>('day');

  useEffect(() => {
    const names = Object.keys(QUERIES) as Name[];
    Promise.all(names.map((n) => dax(QUERIES[n])))
      .then((all) => { setData(Object.fromEntries(names.map((n, i) => [n, all[i]])) as Record<Name, Row[]>); setError(''); })
      .catch((e: Error) => setError(e.message));
  }, [version]);

  if (error) return <p className="error" role="alert">The semantic model did not answer: {error}</p>;
  if (!data) return <p className="empty">Reading AgentOps_SM…</p>;

  const cards = data.cards[0] ?? {};
  const actions = ACTIONS.filter((a) => data.matrix.some((r) => r.action === a));
  const cell = (s: Row, a: string) => data.matrix.find((r) => r.surface === s.surface && r.action === a)?.['Active Agents'];

  return (
    <>
      <section className="cards" aria-label="Headline numbers">
        {CARDS.map((name) => {
          const n = Number(cards[name] ?? 0);
          return <div key={name} className="card"><span>{name}</span><strong>{name === 'Agents per Person' ? n.toFixed(1) : n.toLocaleString()}</strong></div>;
        })}
      </section>
      <p className="note">
        {cards['Last Loaded Day']
          ? `Up to ${dayLabel(String(cards['Last Loaded Day']))}, the last complete day.`
          : 'No complete day has been loaded yet.'}
        {Number(cards['Monthly Active Agents'] ?? 0) === 0 && <> No verified agent was active. <button className="link" onClick={onReview}>Review identities</button></>}
      </p>

      <section className="panel">
        <header>
          <h2>Active agents over time</h2>
          <div className="toggle" role="group" aria-label="Group by">
            {(Object.keys(PERIODS) as Period[]).map((p) => (
              <button key={p} aria-pressed={p === period} onClick={() => setPeriod(p)}>{p[0].toUpperCase() + p.slice(1)}</button>
            ))}
          </div>
        </header>
        <Trend rows={data[period]} dateField={PERIODS[period]} noun={period} />
      </section>

      <div className="two">
        <section className="panel">
          <h2>Agents by surface and action, 30 days</h2>
          {data.surfaces.length ? (
            <div className="scroll">
              <table>
                <thead><tr><th>Surface</th>{actions.map((a) => <th key={a} className="num">{a}</th>)}<th className="num">Any</th></tr></thead>
                <tbody>
                  {data.surfaces.map((s) => (
                    <tr key={String(s.surface)}>
                      <td>{s.surface}</td>
                      {actions.map((a) => <td key={a} className="num">{cell(s, a) ?? ''}</td>)}
                      <td className="num total">{s['Active Agents']}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty">No verified agent was active.</p>}
          <p className="note">One agent can appear in several cells, so these do not add up.</p>
        </section>
        <section className="panel">
          <h2>Agents by workspace, 30 days</h2>
          <Bars rows={data.workspaces} id="workspace_id" field="workspace_name" value="Active Agents" />
        </section>
      </div>

      {data.unmapped.length > 0 && (
        <section className="panel">
          <h2>Unmapped activities</h2>
          <p className="note">These still count as activity, but the maps do not say what they are yet.</p>
          <table>
            <thead><tr><th>Kind</th><th>Name in the log</th><th className="num">Events</th></tr></thead>
            <tbody>{data.unmapped.map((r) => <tr key={`${r.kind}${r.value}`}><td>{r.kind}</td><td>{r.value}</td><td className="num">{r.event_count}</td></tr>)}</tbody>
          </table>
        </section>
      )}
    </>
  );
}
