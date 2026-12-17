import { useEffect, useState } from 'react';

import { Bars, Stack } from './charts';
import { dax } from './client';
import { ACTIONS, OTHER, PERIODS, RANGES, WORKLOADS, dayLabel, inRange, scope, stack, type Period, type Range, type Row } from './logic';

const AGENTS = `EVALUATE SUMMARIZECOLUMNS ( dim_principal[principal_key], dim_principal[display_name], dim_principal[owner_upn], dim_principal[tool], dim_principal[mixed], dim_principal[first_seen], dim_principal[last_seen], TREATAS ( { "Agent" }, dim_principal[label] ), "Agent Events", [Agent Events] + 0 ) ORDER BY [Agent Events] DESC, dim_principal[display_name]`;
const CARDS = { 'Agent Events': 'Events', 'Active Agents': 'Active agents', 'Agent Active Days': 'Active days', 'Agent Workspaces': 'Workspaces touched', 'Agent Items': 'Items touched' };
type Card = keyof typeof CARDS;
const TOP = 15;

function queries(range: Range, period: Period, agent?: string) {
  const only = scope(range, agent), date = `dim_date[${PERIODS[period]}]`;
  return {
    cards: `EVALUATE CALCULATETABLE ( ROW ( ${Object.keys(CARDS).map((m) => `"${m}", [${m}]`).join(', ')} ), ${only} )`,
    dates: `EVALUATE SUMMARIZECOLUMNS ( ${date}, ${inRange(range)}, "Days", COUNTROWS ( dim_date ) ) ORDER BY ${date}`,
    trend: `EVALUATE SUMMARIZECOLUMNS ( ${date}, dim_surface[surface], ${only}, "Agent Events", [Agent Events] )`,
    workloads: `EVALUATE SUMMARIZECOLUMNS ( dim_surface[surface], ${only}, "Agent Events", [Agent Events], "Agent Active Days", [Agent Active Days] ) ORDER BY [Agent Events] DESC`,
    actions: `EVALUATE SUMMARIZECOLUMNS ( dim_surface[surface], dim_action[action], ${only}, "Agent Events", [Agent Events] )`,
    workspaces: `EVALUATE SUMMARIZECOLUMNS ( dim_workspace[workspace_id], dim_workspace[workspace_name], ${only}, "Agent Events", [Agent Events] ) ORDER BY [Agent Events] DESC`,
    agents: `EVALUATE SUMMARIZECOLUMNS ( dim_principal[principal_key], dim_principal[display_name], ${only}, "Agent Events", [Agent Events] ) ORDER BY [Agent Events] DESC`,
    items: `EVALUATE TOPN ( ${TOP}, SUMMARIZECOLUMNS ( dim_item[item_key], dim_item[item_name], dim_item[item_surface], ${only}, "Agent Events", [Agent Events], "Agent Active Days", [Agent Active Days] ), [Agent Events], DESC ) ORDER BY [Agent Events] DESC`,
  };
}
type Data = Record<keyof ReturnType<typeof queries>, Row[]> & { period: Period };

function Toggle<T extends string>({ label, options, value, onChange }: { label: string; options: Record<T, string>; value: T; onChange: (v: T) => void }) {
  return (
    <div className="toggle" role="group" aria-label={label}>
      {(Object.keys(options) as T[]).map((o) => <button key={o} aria-pressed={o === value} onClick={() => onChange(o)}>{options[o]}</button>)}
    </div>
  );
}

/** How much agents did, over time and by workload: every agent together, or the one picked. */
export function Usage({ one, agent, version, range, period, onAgent, onRange, onPeriod, onReview }: {
  one: boolean; agent?: string; version: number; range: Range; period: Period;
  onAgent: (key: string) => void; onRange: (r: Range) => void; onPeriod: (p: Period) => void; onReview: () => void;
}) {
  const [agents, setAgents] = useState<Row[] | null>(null);
  const [data, setData] = useState<Data | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => { dax(AGENTS).then(setAgents).catch((e: Error) => setError(e.message)); }, [version]);

  const picked = one ? (agents?.find((a) => a.principal_key === agent) ?? agents?.[0]) : undefined;
  const key = picked && String(picked.principal_key);
  const ready = !one || !!key;

  useEffect(() => {
    if (!ready) return;
    let stale = false;
    setLoading(true);
    const asked = Object.entries(queries(range, period, key));
    Promise.all(asked.map(([, q]) => dax(q)))
      .then((all) => { if (!stale) { setData({ ...Object.fromEntries(asked.map(([n], i) => [n, all[i]])), period } as Data); setError(''); } })
      .catch((e: Error) => { if (!stale) setError(e.message); })
      .finally(() => { if (!stale) setLoading(false); });
    return () => { stale = true; };
  }, [ready, key, range, period, version]);

  if (error) return <p className="error" role="alert">The semantic model did not answer: {error}</p>;
  if (agents && !agents.length) {
    return <p className="empty">No identity is labelled as an agent yet. <button className="link" onClick={onReview}>Review identities</button></p>;
  }
  if (!agents || !data) return <p className="empty">Reading AgentOps_SM…</p>;

  const cards = data.cards[0] ?? {};
  const total = Number(cards['Agent Events'] ?? 0);
  const actions = ACTIONS.filter((a) => data.actions.some((r) => r.action === a));
  const cell = (s: Row, a: string) => data.actions.find((r) => r.surface === s.surface && r.action === a)?.['Agent Events'];
  const field = PERIODS[data.period];
  const chart = stack(data.dates.map((r) => String(r[field])), data.trend, field);

  return (
    <>
      <div className="filters">
        {one && (
          <label>Agent
            <select value={key} onChange={(e) => onAgent(e.target.value)}>
              {agents.map((a) => <option key={String(a.principal_key)} value={String(a.principal_key)}>{a.display_name}</option>)}
            </select>
          </label>
        )}
        <Toggle label="Dates" options={RANGES} value={range} onChange={onRange} />
        <Toggle label="Group by" options={{ day: 'Day', week: 'Week', month: 'Month' }} value={period} onChange={onPeriod} />
      </div>
      {picked && (
        <p className="note">
          {[picked.tool, picked.owner_upn && `owned by ${picked.owner_upn}`, `first seen ${dayLabel(String(picked.first_seen))}`, `last seen ${dayLabel(String(picked.last_seen))}`].filter(Boolean).join(', ')}
        </p>
      )}
      {picked?.mixed && <p className="advice">This identity also runs on a schedule. Give the agent its own identity to tell the two apart.</p>}

      <div className={loading ? 'loading' : undefined} aria-busy={loading}>
        <section className="cards" aria-label={one ? 'Usage by this agent' : 'Usage by every agent'}>
          {(Object.keys(CARDS) as Card[]).filter((m) => !one || m !== 'Active Agents').map((m) => (
            <div key={m} className="card"><span>{CARDS[m]}</span><strong>{Number(cards[m] ?? 0).toLocaleString()}</strong></div>
          ))}
        </section>

        <section className="panel">
          <h2>Events over time, by workload</h2>
          <Stack {...chart} noun={data.period} />
        </section>

        {total > 0 && (
          <>
            <section className="panel">
              <h2>What {one ? 'it' : 'they'} did in each workload</h2>
              <div className="scroll">
                <table>
                  <thead><tr><th>Workload</th>{actions.map((a) => <th key={a} className="num">{a}</th>)}<th className="num">Events</th><th className="num">Share</th><th className="num">Active days</th></tr></thead>
                  <tbody>
                    {data.workloads.map((s) => (
                      <tr key={String(s.surface)}>
                        <td>{s.surface}</td>
                        {actions.map((a) => <td key={a} className="num">{cell(s, a)?.toLocaleString() ?? ''}</td>)}
                        <td className="num total">{Number(s['Agent Events']).toLocaleString()}</td>
                        <td className="num">{(Number(s['Agent Events']) / total).toLocaleString('en-US', { style: 'percent', maximumFractionDigits: 1 })}</td>
                        <td className="num">{s['Agent Active Days']}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {chart.series.includes(OTHER) && <p className="note">The chart groups {data.workloads.map((s) => String(s.surface)).filter((s) => !WORKLOADS.includes(s)).join(', ')} as Other.</p>}
            </section>

            <div className="two">
              {!one && (
                <section className="panel">
                  <h2>Events by agent</h2>
                  <Bars rows={data.agents} id="principal_key" field="display_name" value="Agent Events" onPick={onAgent} />
                  <p className="note">Select an agent to see its detail.</p>
                </section>
              )}
              <section className="panel">
                <h2>Events by workspace</h2>
                <Bars rows={data.workspaces} id="workspace_id" field="workspace_name" value="Agent Events" />
              </section>
              <section className="panel">
                <h2>Top {TOP} items</h2>
                <div className="scroll">
                  <table>
                    <thead><tr><th>Item</th><th>Workload</th><th className="num">Events</th><th className="num">Active days</th></tr></thead>
                    <tbody>{data.items.map((r) => (
                      <tr key={String(r.item_key)}><td>{r.item_name}</td><td>{r.item_surface}</td><td className="num">{Number(r['Agent Events']).toLocaleString()}</td><td className="num">{r['Agent Active Days']}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </section>
            </div>
          </>
        )}
      </div>
    </>
  );
}
