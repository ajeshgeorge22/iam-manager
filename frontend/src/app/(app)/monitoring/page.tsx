"use client";
import { useState } from "react";
import { RequestPage } from "@/components/request-picker";
import { Empty, Loaded, Panel, Status, scrolls } from "@/components/ui";
import { useApi } from "@/lib/api";
import { AGENTS, seconds } from "@/lib/format";
import type { AgentsView, Execution } from "@/lib/types";

export default function Monitoring() {
  return <RequestPage from={2} title="Agent monitoring" lead="Each agent run with its tool calls, denials, time and trace.">{(r) => <Runs id={r.id} />}</RequestPage>;
}

function Runs({ id }: { id: string }) {
  const view = useApi<AgentsView>(`/architecture/requests/${id}/agents`, 4000);
  const [picked, setPicked] = useState<string | null>(null);
  return (
    <Loaded data={view.data} error={view.error}>
      {(d) => {
        if (!d.executions.length) return <Empty>No agent has run yet.</Empty>;
        const run = d.executions.find((e) => e.id === picked);
        const calls = d.tool_calls.filter((t) => !picked || t.execution_id === picked);
        return (
          <>
            <Panel title="Timeline" action={picked && <button className="btn btn-small" onClick={() => setPicked(null)}>Show all runs</button>}><Timeline runs={d.executions} picked={picked} onPick={setPicked} /></Panel>
            {run && (
              <Panel title={`${AGENTS[run.agent]}, run details`}>
                <dl className="grid gap-x-4 gap-y-1.5 sm:grid-cols-[150px_1fr]">
                  {[["Task", run.task], ["Why it ran", run.reason || "A fixed step of the workflow"], ["Result", run.error ?? run.output_summary ?? "Still running"], ["Model", run.model], ["Prompt version", run.prompt_version],
                    ["Tokens", `${run.input_tokens.toLocaleString("en")} in, ${run.output_tokens.toLocaleString("en")} out`], ["Cost", `$${run.cost_usd.toFixed(4)}`], ["Trace id", run.trace_id ?? "not recorded"]].map(([k, v]) => <div key={k} className="contents"><dt className="text-ink-2">{k}</dt><dd className="break-words">{v}</dd></div>)}
                </dl>
              </Panel>)}
            <Panel flush title={`Tool calls${run ? ` by ${AGENTS[run.agent]}` : ""}`}>
              {calls.length ? <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[680px]"><thead><tr><th>Agent</th><th>Tool</th><th>OPA decision</th><th>Result</th><th className="num">Time</th></tr></thead>
                <tbody>{calls.map((c) => <tr key={c.id}><td>{AGENTS[c.agent]}</td><td className="font-mono text-[12.5px]">{c.tool}</td><td><Status value={c.allowed ? "passed" : "denied"} label={c.allowed ? "Allowed" : `Denied: ${c.reasons.join(", ")}`} /></td><td>{c.summary || c.status}</td><td className="num">{seconds(c.duration_ms)}</td></tr>)}</tbody></table></div>
                : <Empty>This run called no tools.</Empty>}
            </Panel>
          </>
        );
      }}
    </Loaded>
  );
}

function Timeline({ runs, picked, onPick }: { runs: Execution[]; picked: string | null; onPick: (id: string) => void }) {
  // Waiting for people can take days, so gaps longer than two seconds are shortened.
  const sorted = [...runs].sort((a, b) => a.created_at.localeCompare(b.created_at));
  const { bars, total } = sorted.reduce<{ bars: { run: Execution; at: number; length: number }[]; total: number; last: number }>((acc, run) => {
    const start = new Date(run.created_at).getTime();
    const length = Math.max(run.duration_ms ?? 1500, 60);
    const at = acc.bars.length ? Math.max(0, acc.total - Math.max(0, acc.last - start) + Math.min(Math.max(0, start - acc.last), 2000)) : 0;
    return { bars: [...acc.bars, { run, at, length }], total: Math.max(acc.total, at + length), last: Math.max(acc.last, start + length) };
  }, { bars: [], total: 0, last: 0 });
  return (
    <div className="grid gap-1">
      {bars.map(({ run, at, length }) => (
        <button key={run.id} aria-pressed={picked === run.id} onClick={() => onPick(run.id)} className={`grid grid-cols-[150px_minmax(0,1fr)_60px] items-center gap-3 rounded px-2 py-1 text-left hover:bg-raised sm:grid-cols-[190px_minmax(0,1fr)_70px] ${picked === run.id ? "bg-accent-wash" : ""}`}>
          <span className="truncate">{AGENTS[run.agent]}</span>
          <span className="relative h-3 rounded-sm bg-raised"><i className={`absolute inset-y-0 rounded-sm ${run.status === "failed" || run.status === "interrupted" ? "bg-crit" : "bg-accent"} ${run.status === "running" ? "animate-pulse" : ""}`} style={{ left: `${(at / total) * 100}%`, width: `${Math.max((length / total) * 100, 0.6)}%` }} /></span>
          <span className="text-right text-[13px] tabular-nums text-ink-2">{seconds(run.duration_ms)}</span>
        </button>
      ))}
      <p className="mt-1 text-[12.5px] text-ink-2">Long pauses, such as waiting for approval, are shortened. Select a run for details.</p>
    </div>
  );
}
