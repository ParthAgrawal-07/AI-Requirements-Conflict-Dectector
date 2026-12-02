import type { ReactNode } from "react";

// Small dependency-free charts: every value is printed beside its mark, so a chart is never the
// only way to read a number (and never colour alone).
export const CHART_COLOURS = ["#1f5bd8", "#c2410c", "#2f7a3d", "#865b00", "#6d28d9", "#0f766e", "#8a8578"];

export interface Datum {
  key: string;
  label: string;
  value: number;
  to?: string | null;
  link?: (children: ReactNode, to: string) => ReactNode;
}

/** Horizontal bars, longest = 100%. */
export function BarChart({ data, render }: { data: Datum[]; render?: (datum: Datum, count: ReactNode) => ReactNode }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <ul className="bars" role="list">
      {data.map((d, i) => {
        const count = render ? render(d, d.value) : d.value;
        return (
          <li key={d.key}>
            <span className="bar-label">{d.label}</span>
            <span className="bar-track" aria-hidden="true">
              <span className="bar-fill" style={{ width: `${(d.value / max) * 100}%`, background: CHART_COLOURS[i % CHART_COLOURS.length] }} />
            </span>
            <span className="bar-value">{count}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** A ring split by share, with its legend and numbers beside it. */
export function Donut({ data, title, render }: { data: Datum[]; title: string; render?: (datum: Datum, count: ReactNode) => ReactNode }) {
  const total = data.reduce((sum, d) => sum + d.value, 0);
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  return (
    <div className="donut">
      <svg viewBox="0 0 120 120" role="img" aria-label={`${title}: ${data.map((d) => `${d.label} ${d.value}`).join(", ")}`}>
        <circle cx="60" cy="60" r={radius} fill="none" stroke="#ece8df" strokeWidth="16" />
        {total > 0 &&
          data.map((d, i) => {
            const length = (d.value / total) * circumference;
            const arc = (
              <circle
                key={d.key}
                cx="60"
                cy="60"
                r={radius}
                fill="none"
                stroke={CHART_COLOURS[i % CHART_COLOURS.length]}
                strokeWidth="16"
                strokeDasharray={`${length} ${circumference - length}`}
                strokeDashoffset={-offset}
                transform="rotate(-90 60 60)"
              />
            );
            offset += length;
            return arc;
          })}
        <text x="60" y="58" textAnchor="middle" className="donut-total">{total}</text>
        <text x="60" y="74" textAnchor="middle" className="donut-caption">total</text>
      </svg>
      <ul className="donut-legend">
        {data.map((d, i) => (
          <li key={d.key}>
            <span className="donut-dot" style={{ background: CHART_COLOURS[i % CHART_COLOURS.length] }} aria-hidden="true" /> {d.label}{" "}
            <strong>{render ? render(d, d.value) : d.value}</strong>
            {total > 0 && <span className="muted small"> · {Math.round((d.value / total) * 100)}%</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
