import { useState } from 'react';

import { WORKLOADS, dayLabel, ticks, type Column, type Row } from './logic';

const W = 1100, H = 240, L = 32, R = 12, T = 12, B = 26;

/** One series over time, with a crosshair and a table behind it. */
export function Trend({ rows, dateField, noun }: { rows: Row[]; dateField: string; noun: string }) {
  const [at, setAt] = useState<number | null>(null);
  if (!rows.length) return <p className="empty">Nothing loaded yet.</p>;
  const values = rows.map((r) => Number(r['Active Agents'] ?? 0));
  const marks = ticks(Math.max(...values));
  const top = marks[marks.length - 1];
  const x = (i: number) => L + (rows.length === 1 ? 0.5 : i / (rows.length - 1)) * (W - L - R);
  const y = (v: number) => H - B - (v / top) * (H - T - B);
  const every = Math.ceil(rows.length / 7);
  const label = (i: number) => dayLabel(String(rows[i][dateField]));
  const move = (e: React.MouseEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    setAt(Math.max(0, Math.min(rows.length - 1, Math.round(((px - L) / (W - L - R)) * (rows.length - 1)))));
  };
  const shown = at !== null && at < rows.length ? at : null;
  return (
    <figure className="trend">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Active agents by ${noun}`} onMouseMove={move} onMouseLeave={() => setAt(null)}>
        {marks.map((m) => (
          <g key={m}>
            <line className="grid" x1={L} x2={W - R} y1={y(m)} y2={y(m)} />
            <text className="tick" x={L - 8} y={y(m) + 4} textAnchor="end">{m}</text>
          </g>
        ))}
        {rows.map((_, i) => i % every === 0 && (
          <text key={i} className="tick" x={x(i)} y={H - 6} textAnchor={x(i) > W - 30 ? 'end' : 'middle'}>{label(i)}</text>
        ))}
        <polyline className="line" points={values.map((v, i) => `${x(i)},${y(v)}`).join(' ')} />
        {rows.length < 8 && values.map((v, i) => <circle key={i} className="dot" cx={x(i)} cy={y(v)} r={4} />)}
        {shown !== null && (
          <>
            <line className="cross" x1={x(shown)} x2={x(shown)} y1={T} y2={H - B} />
            <circle className="dot" cx={x(shown)} cy={y(values[shown])} r={5} />
          </>
        )}
      </svg>
      <figcaption aria-live="polite">
        {shown === null ? 'Point at the line for a value.' : `${label(shown)}: ${values[shown]} active`}
      </figcaption>
      <details>
        <summary>Show as a table</summary>
        <table><tbody>{rows.map((_, i) => <tr key={i}><td>{label(i)}</td><td className="num">{values[i]}</td></tr>)}</tbody></table>
      </details>
    </figure>
  );
}

/** Horizontal bars with the value beside each one. */
export function Bars({ rows, id, field, value, onPick, picked }: {
  rows: Row[]; id: string; field: string; value: string; onPick?: (id: string) => void; picked?: string;
}) {
  if (!rows.length) return <p className="empty">No verified agent was active.</p>;
  const top = Math.max(...rows.map((r) => Number(r[value] ?? 0)), 1);
  return (
    <ul className="bars">
      {rows.map((r) => {
        const key = String(r[id]), name = String(r[field] ?? '(none)'), n = Number(r[value] ?? 0);
        const body = (
          <>
            <span className="bar-name" title={name}>{name}</span>
            <span><span className="bar" style={{ width: `${(n / top) * 100}%` }} /></span>
            <span className="num">{n.toLocaleString()}</span>
          </>
        );
        return (
          <li key={key}>
            {onPick ? <button aria-pressed={picked === key} onClick={() => onPick(key)}>{body}</button> : <div>{body}</div>}
          </li>
        );
      })}
    </ul>
  );
}

const colour = (s: string) => `var(--s${WORKLOADS.indexOf(s) + 1})`;
const LEFT = 52;

/** Events over time, one column per date, split by workload. */
export function Stack({ series, columns, noun }: { series: string[]; columns: Column[]; noun: string }) {
  const [at, setAt] = useState<number | null>(null);
  if (!series.length) return <p className="empty">No agent activity in this period.</p>;
  const marks = ticks(Math.max(...columns.map((c) => c.total)));
  const top = marks[marks.length - 1];
  const slot = (W - LEFT - R) / columns.length;
  const width = Math.min(24, slot * 0.72);
  const y = (v: number) => H - B - (v / top) * (H - T - B);
  const every = Math.ceil(columns.length / 10);
  const shown = at !== null ? columns[at] : undefined;
  return (
    <figure className="trend">
      <ul className="legend">{series.map((s) => <li key={s}><i style={{ background: colour(s) }} />{s}</li>)}</ul>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Agent events by ${noun} and workload`} onMouseLeave={() => setAt(null)}>
        {marks.map((m) => (
          <g key={m}>
            <line className="grid" x1={LEFT} x2={W - R} y1={y(m)} y2={y(m)} />
            <text className="tick" x={LEFT - 8} y={y(m) + 4} textAnchor="end">{m.toLocaleString()}</text>
          </g>
        ))}
        {columns.map((c, i) => {
          const x = LEFT + slot * i + (slot - width) / 2;
          const present = series.filter((s) => c.parts[s]);
          let base = 0;
          return (
            <g key={c.date} onMouseEnter={() => setAt(i)}>
              <rect className={at === i ? 'slot on' : 'slot'} x={LEFT + slot * i} y={T} width={slot} height={H - T - B} />
              {present.map((s, n) => {
                const bottom = y(base), ceiling = y(base += c.parts[s]);
                const last = n === present.length - 1;
                const tall = bottom - ceiling;
                const gap = !last && tall > 4 ? 2 : 0;
                const r = last ? Math.min(4, tall, width / 2) : 0;
                return <path key={s} style={{ fill: colour(s) }} d={`M${x},${bottom}V${ceiling + gap + r}q0,${-r} ${r},${-r}h${width - 2 * r}q${r},0 ${r},${r}V${bottom}z`} />;
              })}
              {i % every === 0 && <text className="tick" x={x + width / 2} y={H - 6} textAnchor="middle">{dayLabel(c.date)}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption aria-live="polite">
        {shown
          ? `${dayLabel(shown.date)}: ${shown.total.toLocaleString()} events. ${series.filter((s) => shown.parts[s]).map((s) => `${s} ${shown.parts[s].toLocaleString()}`).join(', ')}`
          : 'Point at a column for its numbers.'}
      </figcaption>
      <details>
        <summary>Show as a table</summary>
        <div className="scroll">
          <table>
            <thead><tr><th>{noun[0].toUpperCase() + noun.slice(1)}</th>{series.map((s) => <th key={s} className="num">{s}</th>)}<th className="num">Total</th></tr></thead>
            <tbody>{columns.map((c) => (
              <tr key={c.date}><td>{dayLabel(c.date)}</td>{series.map((s) => <td key={s} className="num">{c.parts[s]?.toLocaleString() ?? ''}</td>)}<td className="num total">{c.total.toLocaleString()}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
