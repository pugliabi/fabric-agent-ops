import { useCallback, useEffect, useState } from 'react';

import { client } from './client';
import { LABELS, dayLabel, toDraft, toUpdate, type Draft, type Evidence } from './logic';

const registry = client.connectors.registry;

interface Candidate {
  key: string;
  evidence?: Evidence;
  suggested?: string;
  reason?: string;
  saved: Draft;
}
interface Override { aliasKey: string; principalKey: string; action: string }

async function loadCandidates(): Promise<Candidate[]> {
  const rows = await registry.PrincipalRegistry
    .select(['principalKey', 'label', 'mixed', 'agentName', 'ownerUpn', 'tool', 'suggestedLabel', 'suggestedReason', 'evidence'])
    .first(5000)
    .execute();
  return rows
    .map((r) => {
      const evidence = r.evidence ? (JSON.parse(r.evidence) as Evidence) : undefined;
      return { key: r.principalKey, evidence, suggested: r.suggestedLabel, reason: r.suggestedReason, saved: toDraft({ ...r, mixed: r.mixed === true }, evidence) };
    })
    .sort((a, b) => Number(!!a.saved.label) - Number(!!b.saved.label) || (b.evidence?.events_30d ?? 0) - (a.evidence?.events_30d ?? 0));
}

const loadOverrides = async (): Promise<Override[]> =>
  registry.AliasOverride.select(['aliasKey', 'principalKey', 'action']).first(5000).execute();

const nameOf = (c: Candidate) => c.saved.agentName || c.evidence?.display_name || c.key;

export function Review({ user, onRefreshed }: { user: string; onRefreshed: () => void }) {
  const [list, setList] = useState<Candidate[] | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [overrides, setOverrides] = useState<Override[]>([]);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => {
    const [rows, aliases] = await Promise.all([loadCandidates(), loadOverrides()]);
    setList(rows);
    setDrafts({});
    setOverrides(aliases);
  }, []);
  useEffect(() => { reload().catch((e: Error) => setError(e.message)); }, [reload]);

  async function attempt(work: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await work(); } catch (e) { setError((e as Error).message); setStatus(''); } finally { setBusy(false); }
  }

  const override = (aliasKey: string, principalKey: string, action: 'merge' | 'split') => attempt(async () => {
    if (overrides.some((o) => o.aliasKey === aliasKey)) await registry.AliasOverride.update({ aliasKey }, { principalKey, action });
    else await registry.AliasOverride.create({ aliasKey, principalKey, action });
    setOverrides(await loadOverrides());
    setStatus(`Saved. The ${action} takes effect after the next refresh.`);
  });

  const undo = (aliasKey: string) => attempt(async () => {
    await registry.AliasOverride.delete({ aliasKey });
    setOverrides(await loadOverrides());
    setStatus('Removed. This takes effect after the next refresh.');
  });

  const saveAndRefresh = () => attempt(async () => {
    const unlabelled = list!.find((c) => drafts[c.key] && !drafts[c.key].label);
    if (unlabelled) throw new Error(`Choose a label for ${nameOf(unlabelled)} first.`);
    for (const [principalKey, draft] of Object.entries(drafts)) {
      await registry.PrincipalRegistry.update({ principalKey }, toUpdate(draft, user, new Date()));
    }
    await reload();
    setStatus('Saved. Updating the numbers, which takes a few minutes…');
    await client.functions.startRefresh.invoke();
    for (let state = 'NotStarted'; state === 'NotStarted' || state === 'InProgress';) {
      await new Promise((r) => setTimeout(r, 10_000));
      state = await client.functions.refreshStatus.invoke();
      if (state === 'Failed' || state === 'Cancelled') {
        throw new Error(`Your labels are saved, but the pipeline run ended as ${state}. Open AgentOps_Daily_PL in Fabric for the reason.`);
      }
    }
    await reload();
    setStatus('The numbers are up to date.');
    onRefreshed();
  });

  if (!list) return error ? <p className="error" role="alert">The registry did not answer: {error}</p> : <p className="empty">Reading AgentOps_DB…</p>;
  const waiting = list.filter((c) => !c.saved.label).length;

  return (
    <>
      <div className="actionbar">
        <p>{waiting ? `${waiting} ${waiting === 1 ? 'identity needs' : 'identities need'} a label. Only those labelled Agent or Mixed are counted.` : 'Every identity has a label.'}</p>
        <button className="primary" disabled={busy} onClick={saveAndRefresh}>{busy ? 'Working…' : 'Save and refresh'}</button>
      </div>
      <p className="status" role="status">{status}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {list.map((c) => (
        <Identity key={c.key} candidate={c} others={list.filter((o) => o.key !== c.key)} draft={drafts[c.key] ?? c.saved} busy={busy}
          onChange={(d) => setDrafts((all) => ({ ...all, [c.key]: d }))}
          onMerge={(target) => override(c.key, target, 'merge')} onSplit={(alias) => override(alias, alias, 'split')} />
      ))}
      {overrides.length > 0 && (
        <section className="panel">
          <h2>Manual merges and splits</h2>
          <table><tbody>
            {overrides.map((o) => (
              <tr key={o.aliasKey}>
                <td>{o.action === 'merge' ? `${o.aliasKey} is part of ${o.principalKey}` : `${o.aliasKey} stands alone`}</td>
                <td className="num"><button className="link" disabled={busy} onClick={() => undo(o.aliasKey)}>Undo</button></td>
              </tr>
            ))}
          </tbody></table>
        </section>
      )}
    </>
  );
}

function Identity({ candidate: c, others, draft, busy, onChange, onMerge, onSplit }: {
  candidate: Candidate; others: Candidate[]; draft: Draft; busy: boolean;
  onChange: (d: Draft) => void; onMerge: (target: string) => void; onSplit: (alias: string) => void;
}) {
  const e = c.evidence;
  const [target, setTarget] = useState(e?.possible_merges[0] ?? '');
  const field = (key: 'agentName' | 'ownerUpn' | 'tool', text: string, hint: string) => (
    <label>{text}<input value={draft[key]} placeholder={hint} disabled={busy} onChange={(ev) => onChange({ ...draft, [key]: ev.target.value })} /></label>
  );
  return (
    <section className="panel identity">
      <div>
        <h2>{nameOf(c)}</h2>
        {c.suggested && <p>Suggested: <strong>{c.suggested}</strong>. {c.reason}.</p>}
        {e && (
          <dl>
            <dt>Type</dt><dd>{e.identity_type}</dd>
            <dt>Activity</dt><dd>{e.events_30d.toLocaleString()} events in 30 days, {dayLabel(e.first_seen)} to {dayLabel(e.last_seen)}</dd>
            <dt>Touched</dt><dd>{e.surfaces.join(', ')} ({e.actions.join(', ').toLowerCase()})</dd>
            <dt>Workspaces</dt><dd>{e.workspaces.join(', ')}</dd>
          </dl>
        )}
        <details>
          <summary>{e && e.possible_merges.length > 0 ? 'May be the same as another identity' : 'Merge or split'}</summary>
          <div className="merge">
            <label>Part of
              <select value={target} disabled={busy} onChange={(ev) => setTarget(ev.target.value)}>
                <option value="">Choose an identity</option>
                {others.map((o) => <option key={o.key} value={o.key}>{nameOf(o)}</option>)}
              </select>
            </label>
            <button disabled={busy || !target} onClick={() => onMerge(target)}>Merge</button>
          </div>
          <ul className="aliases">
            {(e?.aliases ?? [c.key]).map((a) => (
              <li key={a}><code>{a}</code>{a !== c.key && <button className="link" disabled={busy} onClick={() => onSplit(a)}>Split off</button>}</li>
            ))}
          </ul>
        </details>
      </div>
      <div className="form">
        <label>Label
          <select value={draft.label} disabled={busy} onChange={(ev) => onChange({ ...draft, label: ev.target.value })}>
            <option value="" disabled>Not reviewed</option>
            {LABELS.map((l) => <option key={l} value={l}>{l === 'Mixed' ? 'Mixed (agent and schedule)' : l}</option>)}
          </select>
        </label>
        {field('agentName', 'Name', 'What people call it')}
        {field('ownerUpn', 'Owner', 'person@company.com')}
        {field('tool', 'Tool', 'Claude Code, GitHub Copilot…')}
      </div>
    </section>
  );
}
