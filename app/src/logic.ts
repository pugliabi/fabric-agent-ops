export type Row = Record<string, string | number | boolean | null>;

/** "table[column]" and "[Measure]" become plain names; 64-bit integers become numbers. */
export function toRows(columns: string[], rows: unknown[][]): Row[] {
  const names = columns.map((c) => c.replace(/^.*\[/, '').replace(/\]$/, ''));
  return rows.map((r) => Object.fromEntries(names.map((n, i) => {
    const v = r[i];
    return [n, typeof v === 'bigint' ? Number(v) : v instanceof Date ? v.toISOString() : (v ?? null)];
  })) as Row);
}

export interface Evidence {
  display_name: string;
  identity_type: string;
  owner_upn: string | null;
  events_30d: number;
  first_seen: string;
  last_seen: string;
  surfaces: string[];
  actions: string[];
  workspaces: string[];
  rhythm_score: number;
  aliases: string[];
  possible_merges: string[];
}

export interface Draft {
  label: string;
  agentName: string;
  ownerUpn: string;
  tool: string;
}

export interface Stored {
  label?: string | null;
  mixed?: boolean | null;
  agentName?: string | null;
  ownerUpn?: string | null;
  tool?: string | null;
}

export const LABELS = ['Agent', 'Automation', 'Human', 'Ignore', 'Mixed'];

export function toDraft(row: Stored, evidence?: Evidence): Draft {
  return {
    label: row.mixed ? 'Mixed' : (row.label ?? ''),
    agentName: row.agentName ?? '',
    ownerUpn: row.ownerUpn ?? evidence?.owner_upn ?? '',
    tool: row.tool ?? '',
  };
}

// The SDK types leave out null, but null is what clears a column. Leaving a field out keeps its old value.
const CLEAR = null as unknown as undefined;

/** What to store. Mixed is an agent with a flag, so its activity still counts. */
export function toUpdate(draft: Draft, verifiedBy: string, now: Date) {
  return {
    label: draft.label === 'Mixed' ? 'Agent' : draft.label,
    mixed: draft.label === 'Mixed',
    agentName: draft.agentName.trim() || CLEAR,
    ownerUpn: draft.ownerUpn.trim().toLowerCase() || CLEAR,
    tool: draft.tool.trim() || CLEAR,
    verifiedBy,
    verifiedAt: now,
  };
}

/** Round axis steps: whole numbers only, because half an agent means nothing. */
export function ticks(max: number): number[] {
  const raw = max / 4, unit = 10 ** Math.floor(Math.log10(Math.max(raw, 1)));
  const step = raw <= 5 ? Math.max(1, Math.ceil(raw)) : [1, 2, 5, 10].find((n) => n * unit >= raw)! * unit;
  return Array.from({ length: Math.ceil(Math.max(max, 1) / step) + 1 }, (_, i) => i * step);
}

export function dayLabel(iso: string): string {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

export const PERIODS = { day: 'date', week: 'week_start', month: 'month_start' } as const;
export type Period = keyof typeof PERIODS;
export const RANGES = { '7': '7 days', '30': '30 days', all: 'All loaded' } as const;
export type Range = keyof typeof RANGES;

export const ACTIONS = ['Looked', 'Built', 'Ran', 'Wrote data', 'Other'];
/** Each workload keeps its colour on every chart (--s1 to --s8). The rest share the neutral one. */
export const WORKLOADS = ['Semantic model', 'Report', 'Lakehouse', 'Notebook', 'Pipeline', 'Warehouse', 'SQL database', 'Data agent'];
export const OTHER = 'Other';

export const inRange = (range: Range) =>
  range === '7'
    ? 'FILTER ( ALL ( dim_date[date] ), dim_date[date] > [Last Loaded Day] - 7 && dim_date[date] <= [Last Loaded Day] )'
    : `TREATAS ( { TRUE () }, dim_date[${range === '30' ? 'is_last_30_days' : 'is_loaded'}] )`;

/** The filters behind every usage number: the dates, and one agent when one is picked. */
export const scope = (range: Range, agent?: string) =>
  inRange(range) + (agent ? `, TREATAS ( { "${agent.replace(/"/g, '""')}" }, dim_principal[principal_key] )` : '');

export interface Column { date: string; total: number; parts: Record<string, number> }

/** One column per date, quiet dates included, split by workload. */
export function stack(dates: string[], rows: Row[], dateField: string): { series: string[]; columns: Column[] } {
  const small = [...new Set(rows.map((r) => String(r.surface)))].filter((s) => !WORKLOADS.includes(s));
  const rest = small.length === 1 ? small[0] : OTHER;
  const columns = new Map(dates.map((date) => [date, { date, total: 0, parts: {} } as Column]));
  for (const r of rows) {
    const column = columns.get(String(r[dateField]));
    if (!column) continue;
    const name = WORKLOADS.includes(String(r.surface)) ? String(r.surface) : rest;
    const n = Number(r['Agent Events'] ?? 0);
    column.parts[name] = (column.parts[name] ?? 0) + n;
    column.total += n;
  }
  const all = [...columns.values()];
  return { series: [...WORKLOADS, rest].filter((s) => all.some((c) => c.parts[s])), columns: all };
}
