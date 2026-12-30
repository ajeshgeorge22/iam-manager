"use client";
import { Rows } from "@/components/content";
import { RequestPage } from "@/components/request-picker";
import { Empty, Loaded, Panel, Status } from "@/components/ui";
import { useApi } from "@/lib/api";
import { AGENTS, when } from "@/lib/format";
import type { Json, TestRun } from "@/lib/types";

type Threat = { key: string; title: string; stride: string; boundary: string; likelihood: string; impact: string; mitigation: string };
type Assessment = { summary: string; verdict: string; threats: Threat[]; findings: { key: string; title: string; severity: string; blocking: boolean; detail: string; recommendation: string; affected_agent: string; source: string }[]; controls: { [k: string]: Json }[] };
const LEVELS = ["high", "medium", "low"];

export default function Security() {
  return <RequestPage from={6} title="Security review" lead="Threat model, findings, policy tests and control coverage.">{(r) => <Review id={r.id} />}</RequestPage>;
}

function Review({ id }: { id: string }) {
  const view = useApi<{ assessment: Assessment | null; tests: TestRun[] }>(`/architecture/requests/${id}/security`, 6000);
  return (
    <Loaded data={view.data} error={view.error}>
      {({ assessment: a, tests }) => a ? (
        <>
          <Panel><p className="text-[15px]"><strong className="font-semibold">Verdict: {a.verdict}.</strong> {a.summary}</p></Panel>
          <Panel title="Findings"><ul className="grid gap-0">{a.findings.map((f) => (
            <li key={f.key} className="grid gap-1 border-t border-line py-3 first:border-t-0 first:pt-0">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1"><strong className="font-medium">{f.key} {f.title}</strong><Status value={f.severity} />{f.blocking && <span className="text-crit">Blocks approval</span>}</div>
              <span className="text-ink-2">{f.detail}</span><span>{f.recommendation}</span><span className="text-[13px] text-ink-2">Affects {AGENTS[f.affected_agent] ?? f.affected_agent}. Found by {f.source === "reviewer" ? "the security agent" : `design rule ${f.source}`}.</span>
            </li>))}</ul></Panel>
          <div className="grid gap-4 2xl:grid-cols-[360px_minmax(0,1fr)]">
            <Panel title="Risk matrix"><Matrix threats={a.threats} /></Panel>
            <Panel title="STRIDE threat model"><Rows rows={a.threats as unknown as { [k: string]: Json }[]} /></Panel>
          </div>
          <Panel title="Policy and sandbox tests">
            {tests.length ? <ul className="grid">{tests.map((t) => (
              <li key={t.id} className="border-t border-line py-2.5 first:border-t-0"><details><summary className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1"><span className="mr-auto">{t.suite}</span><span className="text-[13px] text-ink-2">{t.passed} passed, {t.failed} failed, {when(t.created_at)}</span><Status value={t.status} /></summary>
                <ul className="mt-2 grid gap-1 pl-4">{[...t.details].sort((x, y) => Number(x.passed) - Number(y.passed)).map((d) => <li key={d.name} className="flex gap-3 font-mono text-[12.5px]"><Status value={d.passed ? "passed" : "failed"} />{d.name}</li>)}</ul></details></li>))}</ul>
              : <p className="text-ink-2">No test has run for this request.</p>}
          </Panel>
          <Panel title="Control coverage"><Rows rows={a.controls} /><p className="mt-2 text-[13px] text-ink-2">This maps the design to published guidance. It is not a certification.</p></Panel>
        </>
      ) : <Empty>The security review has not run yet.</Empty>}
    </Loaded>
  );
}

function Matrix({ threats }: { threats: Threat[] }) {
  const weight = (l: string, i: string) => LEVELS.length * 2 - LEVELS.indexOf(l) - LEVELS.indexOf(i) - 2;
  return (
    <table className="w-full max-w-[420px] table-fixed text-center text-[13px]">
      <caption className="sr-only">Threats by likelihood and impact</caption>
      <thead><tr><th className="w-[84px] text-left font-normal text-ink-2">Impact</th>{["low", "medium", "high"].map((l) => <th key={l} className="pb-1.5 font-normal capitalize text-ink-2">{l}</th>)}</tr></thead>
      <tbody>{LEVELS.map((i) => <tr key={i}><th className="text-left font-normal capitalize text-ink-2">{i}</th>{["low", "medium", "high"].map((l) => {
        const here = threats.filter((t) => t.likelihood === l && t.impact === i);
        const w = weight(l, i);
        return <td key={l} className={`h-[62px] border-2 border-surface p-1 ${here.length ? (w >= 3 ? "bg-crit-wash text-crit" : w === 2 ? "bg-warn-wash text-warn" : "bg-raised") : "bg-raised"}`}>{here.map((t) => t.key).join(" ")}</td>;
      })}</tr>)}</tbody>
      <tfoot><tr><td /><td colSpan={3} className="pt-1.5 text-ink-2">Likelihood</td></tr></tfoot>
    </table>
  );
}
