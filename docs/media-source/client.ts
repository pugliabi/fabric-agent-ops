/**
 * Stands in for app/src/client.ts so the real app runs on invented data, without Fabric.
 * Nothing here comes from a real tenant: Contoso, its people, agents and numbers are made up.
 */
import type { Row } from '../../app/src/logic';

const LAST_DAY = Date.UTC(2026, 10, 30); // the last complete day in the pictures
const DAYS = 42;
const iso = (t: number) => `${new Date(t).toISOString().slice(0, 10)}T00:00:00`;
const DATES = Array.from({ length: DAYS }, (_, i) => LAST_DAY - (DAYS - 1 - i) * 864e5);

let seed = 7; // the same numbers every time
const random = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

type Work = [surface: string, action: string, workspace: string, item: string, perDay: number];
interface Agent {
  key: string; name: string; owner: string; tool: string; mixed?: boolean;
  from: number; weekdays: boolean; chance: number; growth?: number; work: Work[];
}
const F = 'Finance', S = 'Sales analytics', O = 'Operations', D = 'Data platform';
const AGENTS: Agent[] = [
  { key: '11111111-aaaa-4aaa-8aaa-000000000001', name: 'Finance model builder', owner: 'dana@contoso.example', tool: 'Claude Code', from: 0, weekdays: true, chance: 0.97, growth: 1.5, work: [
    ['Semantic model', 'Looked', F, 'Finance_SM', 34], ['Semantic model', 'Built', F, 'Finance_SM', 21], ['Report', 'Built', F, 'Month-end close', 11],
    ['Notebook', 'Ran', D, 'Load_Ledger_NB', 8], ['Lakehouse', 'Looked', D, 'Finance_LH', 13], ['Lakehouse', 'Wrote data', D, 'Finance_LH', 9]] },
  { key: '11111111-aaaa-4aaa-8aaa-000000000002', name: 'Report helper', owner: 'sam@contoso.example', tool: 'GitHub Copilot', from: 3, weekdays: true, chance: 0.85, growth: 0.8, work: [
    ['Report', 'Looked', S, 'Pipeline review', 18], ['Report', 'Built', S, 'Pipeline review', 14], ['Report', 'Built', S, 'Regional sales', 9], ['Semantic model', 'Looked', S, 'Sales_SM', 22]] },
  { key: '11111111-aaaa-4aaa-8aaa-000000000003', name: 'Support data agent', owner: 'lee@contoso.example', tool: 'Fabric data agent', from: 8, weekdays: false, chance: 0.95, growth: 1.2, work: [
    ['Data agent', 'Ran', O, 'Support answers', 31], ['Warehouse', 'Looked', O, 'Support_WH', 19], ['Lakehouse', 'Looked', O, 'Tickets_LH', 12]] },
  { key: '11111111-aaaa-4aaa-8aaa-000000000004', name: 'Pipeline fixer', owner: 'dana@contoso.example', tool: 'Claude Code', from: 14, weekdays: true, chance: 0.6, work: [
    ['Pipeline', 'Looked', D, 'Daily_Load_PL', 9], ['Pipeline', 'Built', D, 'Daily_Load_PL', 6], ['Pipeline', 'Ran', D, 'Daily_Load_PL', 7], ['Notebook', 'Built', D, 'Clean_Orders_NB', 10]] },
  { key: '11111111-aaaa-4aaa-8aaa-000000000005', name: 'Nightly quality checker', owner: 'lee@contoso.example', tool: 'Custom agent', mixed: true, from: 0, weekdays: false, chance: 1, work: [
    ['Semantic model', 'Looked', S, 'Sales_SM', 12], ['Lakehouse', 'Looked', D, 'Sales_LH', 16], ['SQL database', 'Wrote data', D, 'Quality_DB', 7]] },
  { key: '11111111-aaaa-4aaa-8aaa-000000000006', name: 'Docs writer', owner: 'priya@contoso.example', tool: 'Claude Code', from: 22, weekdays: true, chance: 0.5, work: [
    ['Semantic model', 'Looked', F, 'Finance_SM', 15], ['Semantic model', 'Looked', S, 'Sales_SM', 13], ['Report', 'Looked', O, 'Service levels', 6]] },
];

interface Fact { day: number; agent: Agent; surface: string; action: string; workspace: string; item: string; n: number }
const FACTS: Fact[] = DATES.flatMap((t, day) => AGENTS.flatMap((agent) => {
  const weekend = [0, 6].includes(new Date(t).getUTCDay());
  if (day < agent.from || (agent.weekdays && weekend) || (day < DAYS - 1 && random() > agent.chance)) return [];
  const scale = (1 + (agent.growth ?? 0) * (day / DAYS)) * (0.55 + random() * 0.9);
  return agent.work.filter(() => random() < 0.8).map(([surface, action, workspace, item, perDay]) =>
    ({ day, agent, surface, action, workspace, item, n: Math.max(1, Math.round(perDay * scale * (0.7 + random() * 0.6))) }));
}));

const COLUMNS: Record<string, (f: Fact) => Row[string]> = {
  date: (f) => iso(DATES[f.day]), week_start: (f) => weekStart(DATES[f.day]), month_start: (f) => `${iso(DATES[f.day]).slice(0, 8)}01T00:00:00`,
  surface: (f) => f.surface, action: (f) => f.action, workspace_id: (f) => f.workspace, workspace_name: (f) => f.workspace,
  item_key: (f) => f.item, item_name: (f) => f.item, item_surface: (f) => f.surface,
  principal_key: (f) => f.agent.key, display_name: (f) => f.agent.name, owner_upn: (f) => f.agent.owner, tool: (f) => f.agent.tool, mixed: (f) => !!f.agent.mixed,
  first_seen: (f) => iso(DATES[f.agent.from]), last_seen: () => iso(LAST_DAY),
};
const weekStart = (t: number) => iso(t - ((new Date(t).getUTCDay() + 6) % 7) * 864e5);

const distinct = (rows: Fact[], of: (f: Fact) => unknown) => new Set(rows.map(of)).size;
const MEASURES: Record<string, (rows: Fact[]) => number> = {
  'Agent Events': (r) => r.reduce((sum, f) => sum + f.n, 0), 'Active Agents': (r) => distinct(r, (f) => f.agent.key),
  'Agent Active Days': (r) => distinct(r, (f) => f.day), 'Agent Workspaces': (r) => distinct(r, (f) => f.workspace), 'Agent Items': (r) => distinct(r, (f) => f.item),
};
const last = (days: number) => FACTS.filter((f) => f.day >= DAYS - days);

/** Answers the few shapes of query the app sends, from the facts above. */
export async function dax(query: string): Promise<Row[]> {
  if (query.includes('unmapped_activities')) return [];
  if (query.includes('"Monthly Active Agents"')) {
    const month = last(30), agents = MEASURES['Active Agents'];
    return [{ 'Monthly Active Agents': agents(month), 'Weekly Active Agents': agents(last(7)), 'Daily Active Agents': agents(last(1)),
      'Agents per Person': agents(month) / distinct(month, (f) => f.agent.owner), 'Active Principals': AGENTS.length + REVIEW.length + 1,
      'Unreviewed Identities': REVIEW.length, 'Last Loaded Day': iso(LAST_DAY) }];
  }
  const days = query.includes('is_last_30_days') ? 30 : query.includes('[Last Loaded Day] - 7') ? 7 : DAYS;
  const agent = /TREATAS \( \{ "([^"]+)" \}, dim_principal\[principal_key\]/.exec(query)?.[1];
  const rows = last(days).filter((f) => !agent || f.agent.key === agent);
  const measures = Object.keys(MEASURES).filter((m) => query.includes(`"${m}"`));
  if (query.includes('CALCULATETABLE')) return [Object.fromEntries(measures.map((m) => [m, MEASURES[m](rows)]))];

  const head = query.slice(query.indexOf('SUMMARIZECOLUMNS (') + 18).split(/TREATAS|FILTER|"/)[0];
  const fields = [...head.matchAll(/dim_\w+\[(\w+)\]/g)].map((m) => m[1]);
  const groups = new Map<string, { values: Row; rows: Fact[] }>();
  for (const f of rows) {
    const values = Object.fromEntries(fields.map((c) => [c, COLUMNS[c](f)]));
    const id = JSON.stringify(values);
    if (!groups.has(id)) groups.set(id, { values, rows: [] });
    groups.get(id)!.rows.push(f);
  }
  const result = [...groups.values()].map((g) => ({ ...g.values, ...Object.fromEntries(measures.map((m) => [m, MEASURES[m](g.rows)])) }) as Row);
  if (['date', 'week_start', 'month_start'].includes(fields[0])) return result.sort((a, b) => String(a[fields[0]]).localeCompare(String(b[fields[0]])));
  const by = measures[0];
  return result.sort((a, b) => Number(b[by]) - Number(a[by])).slice(0, query.includes('TOPN') ? 15 : undefined);
}

const seen = (from: number, to = DAYS - 1) => ({ first_seen: iso(DATES[from]), last_seen: iso(DATES[to]) });
const REVIEW = [
  { principalKey: '22222222-bbbb-4bbb-8bbb-000000000001', suggestedLabel: 'Agent', suggestedReason: '57 definition reads or builds outside any repeating schedule', evidence: {
    display_name: 'sp-claude-marketing', identity_type: 'Service principal', owner_upn: null, events_30d: 412, ...seen(19), surfaces: ['Report', 'Semantic model'],
    actions: ['Built', 'Looked'], workspaces: ['Marketing', 'Sales analytics'], rhythm_score: 0.18, aliases: ['22222222-bbbb-4bbb-8bbb-000000000001', '33333333-cccc-4ccc-8ccc-000000000001'], possible_merges: [] } },
  { principalKey: 'sam@contoso.example|Power Automate flow', suggestedLabel: 'Automation', suggestedReason: "Power Automate flows running under a person's account", evidence: {
    display_name: 'sam@contoso.example (Power Automate flow)', identity_type: 'User + client', owner_upn: 'sam@contoso.example', events_30d: 240, ...seen(0), surfaces: ['Semantic model'],
    actions: ['Ran'], workspaces: ['Sales analytics'], rhythm_score: 0.97, aliases: ['sam@contoso.example|Power Automate flow'], possible_merges: [] } },
  { principalKey: '22222222-bbbb-4bbb-8bbb-000000000002', suggestedLabel: 'Automation', suggestedReason: '99% of events fall in hours that repeat, and it never builds anything', evidence: {
    display_name: 'sp-nightly-load', identity_type: 'Service principal', owner_upn: null, events_30d: 180, ...seen(0), surfaces: ['Lakehouse', 'Pipeline'],
    actions: ['Ran', 'Wrote data'], workspaces: ['Data platform'], rhythm_score: 0.99, aliases: ['22222222-bbbb-4bbb-8bbb-000000000002'], possible_merges: [] } },
];
const rows = [...REVIEW.map((r) => ({ ...r, evidence: JSON.stringify(r.evidence) })), ...AGENTS.map((a) => {
  const mine = last(30).filter((f) => f.agent === a), all = (of: (f: Fact) => string) => [...new Set(mine.map(of))].sort();
  return { principalKey: a.key, label: 'Agent', mixed: !!a.mixed, agentName: a.name, ownerUpn: a.owner, tool: a.tool, evidence: JSON.stringify({
    display_name: a.name, identity_type: 'Service principal', owner_upn: a.owner, events_30d: MEASURES['Agent Events'](mine), ...seen(a.from),
    surfaces: all((f) => f.surface), actions: all((f) => f.action), workspaces: all((f) => f.workspace), rhythm_score: 0.2, aliases: [a.key], possible_merges: [] }) };
})];

/** Saving a label changes the sample rows in memory, so it behaves as it does in Fabric until the page is reloaded. */
const table = (get: () => any[]) => {
  const update = async ({ principalKey }: { principalKey: string }, changes: object) => { Object.assign(get().find((r) => r.principalKey === principalKey) ?? {}, changes); };
  const chain = { select: () => chain, first: () => chain, execute: async () => get(), update, create: async () => undefined, delete: async () => undefined };
  return chain;
};
export const client = {
  connectors: { registry: { PrincipalRegistry: table(() => rows), AliasOverride: table(() => []) } },
  functions: { startRefresh: { invoke: async () => undefined }, refreshStatus: { invoke: async () => 'Completed' } },
} as any;
export const signInSilently = async () => ({ isAuthenticated: true, user: { email: 'dana@contoso.example' } });
export const signIn = signInSilently;
