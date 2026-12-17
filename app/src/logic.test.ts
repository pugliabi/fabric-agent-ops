import { expect, test } from 'vitest';

import { dayLabel, scope, stack, ticks, toDraft, toRows, toUpdate } from './logic';

test('DAX column names are cleaned and big integers converted', () => {
  expect(toRows(['dim_surface[surface]', '[Active Agents]'], [['Report', 3n], [null, null]])).toEqual([
    { surface: 'Report', 'Active Agents': 3 }, { surface: null, 'Active Agents': null }]);
});

test('Mixed is stored as an agent with a flag and shown as Mixed again', () => {
  const saved = toUpdate({ label: 'Mixed', agentName: ' Bot ', ownerUpn: 'A@B.c', tool: '' }, 'me@b.c', new Date(0));
  expect(saved).toMatchObject({ label: 'Agent', mixed: true, agentName: 'Bot', ownerUpn: 'a@b.c', tool: null });
  expect(toDraft(saved).label).toBe('Mixed');
});

test('relabelling clears the mixed flag', () => {
  expect(toUpdate({ label: 'Agent', agentName: '', ownerUpn: '', tool: '' }, 'x', new Date(0)).mixed).toBe(false);
});

test.each([[0, [0, 1]], [1, [0, 1]], [4, [0, 1, 2, 3, 4]], [9, [0, 3, 6, 9]], [1513, [0, 500, 1000, 1500, 2000]]])('ticks up to %i are whole', (max, expected) => {
  expect(ticks(max)).toEqual(expected);
});

test('dates do not shift with the browser time zone', () => {
  expect(dayLabel('2026-12-15T00:00:00Z')).toBe('Dec 15');
});

test('days without activity stay in the chart as gaps', () => {
  const s = stack(['d1', 'd2', 'd3'], [{ date: 'd1', surface: 'Report', 'Agent Events': 2 }, { date: 'd3', surface: 'Report', 'Agent Events': 1 }], 'date');
  expect(s.columns.map((c) => c.total)).toEqual([2, 0, 1]);
});

test('workloads without their own colour are added up as Other, and nothing is lost', () => {
  const s = stack(['d1'], [
    { date: 'd1', surface: 'Unknown', 'Agent Events': 3 }, { date: 'd1', surface: 'Dashboard', 'Agent Events': 4 },
    { date: 'd1', surface: 'Lakehouse', 'Agent Events': 5 }], 'date');
  expect(s.series).toEqual(['Lakehouse', 'Other']);
  expect(s.columns[0]).toEqual({ date: 'd1', total: 12, parts: { Lakehouse: 5, Other: 7 } });
});

test('a query covers one agent only when one is given, and quotes are escaped', () => {
  expect(scope('30')).not.toContain('principal_key');
  expect(scope('7', 'a"b')).toContain('TREATAS ( { "a""b" }, dim_principal[principal_key] )');
});

test('a single workload without its own colour keeps its name', () => {
  const s = stack(['d1'], [{ date: 'd1', surface: 'Scorecard', 'Agent Events': 3 }], 'date');
  expect(s.series).toEqual(['Scorecard']);
  expect(s.columns[0].parts).toEqual({ Scorecard: 3 });
});
