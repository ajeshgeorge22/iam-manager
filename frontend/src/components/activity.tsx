"use client";
import { useState } from "react";
import type { Dashboard } from "@/lib/types";

const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

/** Tool calls per day. Denied calls are stacked on top with a gap, a label and a table alternative. */
export function Activity({ daily }: { daily: Dashboard["daily"] }) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const max = Math.max(4, ...daily.map((d) => d.allowed + d.denied));
  const W = 560, H = 170, base = 140, step = W / daily.length;
  const scale = (n: number) => (n / max) * 118;
  const shown = hover === null ? null : daily[hover];
  return (
    <div className="px-[18px] pb-4">
      <div className="mb-2 flex min-h-[22px] flex-wrap items-center gap-4 text-[12.5px] text-ink-2">
        <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-sm bg-accent" />Allowed</span>
        <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-sm bg-crit" />Denied</span>
        <span className="ml-auto tabular-nums text-ink" aria-live="polite">{shown ? `${day(shown.day)}: ${shown.allowed} allowed, ${shown.denied} denied` : ""}</span>
        <button className="btn btn-small" onClick={() => setTable(!table)}>{table ? "Show chart" : "Show table"}</button>
      </div>
      {table ? (
        <div className="max-h-[190px] overflow-auto">
          <table className="grid-table"><thead><tr><th>Day</th><th className="num">Allowed</th><th className="num">Denied</th><th className="num">New requests</th></tr></thead>
            <tbody>{daily.map((d) => <tr key={d.day}><td>{day(d.day)}</td><td className="num">{d.allowed}</td><td className="num">{d.denied}</td><td className="num">{d.requests}</td></tr>)}</tbody></table>
        </div>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="img" aria-label={`Tool calls per day for 14 days, highest ${max}`} onMouseLeave={() => setHover(null)}>
          {[0, 0.5, 1].map((f) => (
            <g key={f}><line x1={0} x2={W} y1={base - 118 * f} y2={base - 118 * f} stroke="var(--line)" /><text x={0} y={base - 118 * f - 4} fontSize={11} fill="var(--ink-2)">{Math.round(max * f)}</text></g>
          ))}
          {daily.map((d, i) => {
            const x = i * step + step / 2 - 9, a = scale(d.allowed), b = scale(d.denied);
            return (
              <g key={d.day} onMouseEnter={() => setHover(i)}>
                <rect x={i * step} y={10} width={step} height={base} fill={hover === i ? "var(--raised)" : "transparent"} opacity={0.6} />
                {d.allowed > 0 && <path d={`M${x} ${base}v${-Math.max(a - 4, 0)}q0 -4 4 -4h10q4 0 4 4v${Math.max(a - 4, 0)}z`} fill="var(--accent)" />}
                {d.denied > 0 && <rect x={x} y={base - a - 2 - Math.max(b, 3)} width={18} height={Math.max(b, 3)} rx={2} fill="var(--crit)" />}
                {(i % 3 === 1 || i === daily.length - 1) && <text x={i * step + step / 2} y={base + 18} textAnchor="middle" fontSize={11} fill="var(--ink-2)">{day(d.day)}</text>}
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}
