"use client";
import { Plus, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Activity } from "@/components/activity";
import { AgentMap } from "@/components/agent-map";
import { useMe } from "@/components/shell";
import { Empty, Loaded, PageHeader, Panel, Stage, Status, scrolls } from "@/components/ui";
import { useApi } from "@/lib/api";
import { AGENTS, ago, plural, seconds, statusOf } from "@/lib/format";
import type { Dashboard, Integration, RequestSummary } from "@/lib/types";

const KIND: Record<string, [string, string, (id: string | null) => string]> = {
  approval: ["warn", "Approval", () => "/approvals"], promotion: ["warn", "Promotion", () => "/approvals"], needs_input: ["acc", "Question from the supervisor", (id) => `/workbench/${id}`],
  needs_attention: ["crit", "Stopped", (id) => `/workbench/${id}`], agent_request: ["warn", "New AI agent", () => "/registry"], agent_expiring: ["warn", "Registration ends soon", () => "/registry"],
};

export default function DashboardPage() {
  const me = useMe();
  const reads = me.roles.some((r) => r !== "platform_admin");
  const summary = useApi<Dashboard>("/dashboard/summary", 4000);
  const integrations = useApi<Integration[]>("/integrations", 20_000);
  const requests = useApi<RequestSummary[]>(reads ? "/architecture/requests" : null, 5000);
  const [agent, setAgent] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="Dashboard" lead={`${me.organization}, an invented organisation`}>
        {me.roles.includes("architect") && <Link className="btn btn-primary" href="/workbench"><Plus size={16} />New architecture request</Link>}
      </PageHeader>
      <Loaded data={summary.data} error={summary.error}>
        {(d) => {
          const c = d.counts;
          const waiting = c.pending_approvals + c.needs_input;
          return (
            <>
              <section className="panel grid grid-cols-2 lg:grid-cols-5 [&>div]:border-line max-lg:[&>div:nth-child(even)]:border-l lg:[&>div+div]:border-l max-lg:[&>div:nth-child(n+3)]:border-t" aria-label="Summary">
                {[
                  ["Workflows running", c.running, `${plural(c.total, "request")} in total`],
                  ["Waiting for a person", waiting, `${plural(c.pending_approvals, "approval")}, ${plural(c.needs_input, "question")}`],
                  ["Open high-risk findings", c.high_risks, c.critical_risks ? `${c.critical_risks} critical` : "none critical"],
                  ["Tool calls today", c.tool_calls_24h, `${c.denied_24h} denied by policy`],
                  ["Registered AI agents", c.registered_agents, "each with an owner and expiry"],
                ].map(([label, value, note]) => (
                  <div key={label} className="px-[18px] py-3.5"><span className="text-ink-2">{label}</span><b className="mt-0.5 block text-[31px] leading-tight font-semibold tabular-nums">{value}</b><span className="text-[13px] text-ink-2">{note}</span></div>
                ))}
              </section>

              <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_330px]">
                <Panel flush title="Live agent activity" action={
                  <div className="flex gap-4 text-[12.5px] text-ink-2">
                    {[["Running", "border-accent border-dashed"], ["Used today", "border-accent"], ["Denied", "border-crit border-dashed"], ["Idle", "border-line-strong"]].map(([t, cls]) => <span key={t} className="flex items-center gap-1.5"><i className={`w-[18px] border-t-2 ${cls}`} />{t}</span>)}
                  </div>}>
                  <AgentMap data={d} integrations={integrations.data} selected={agent} onSelect={setAgent} />
                </Panel>
                <Panel flush title="Needs attention" className="max-h-[520px] overflow-y-auto">
                  {d.attention.length ? (
                    <ul>{d.attention.map((a, i) => {
                      const [tone, kind, href] = KIND[a.kind] ?? ["muted", a.kind, () => "/"];
                      return (
                        <li key={i} className="grid justify-items-start gap-1 border-t border-line px-[18px] py-3">
                          <span className="text-[12.5px] font-medium"><Status value="" tone={tone as "warn"} label={kind} /></span>
                          <strong className="font-semibold">{a.title}</strong><span className="text-[13px] text-ink-2">{a.detail}, {ago(a.since)}</span>
                          <Link className="link text-[13px]" href={href(a.request_id)}>Open {a.reference}</Link>
                        </li>);
                    })}</ul>
                  ) : <Empty>Nothing is waiting for a person.</Empty>}
                </Panel>
              </div>

              {reads && (
                <Panel flush title={<span className="flex flex-wrap items-center gap-3">Architecture requests{agent && <button className="btn btn-small border-accent bg-accent-wash" onClick={() => setAgent(null)}>Agent: {AGENTS[agent]} <X size={14} aria-label="Clear filter" /></button>}</span>}
                  action={<Link className="link" href="/workbench">All requests</Link>}>
                  <Loaded data={requests.data} error={requests.error}>
                    {(all) => {
                      const rows = all.filter((r) => !agent || r.agents.includes(agent)).slice(0, 8);
                      return rows.length ? <RequestTable rows={rows} /> : <Empty>{agent ? "No request used this agent yet." : "No requests yet. Start one with the button above."}</Empty>;
                    }}
                  </Loaded>
                </Panel>
              )}

              <div className="grid gap-4 xl:grid-cols-2">
                <Panel flush title="Tool calls in the last 14 days"><Activity daily={d.daily} /></Panel>
                <Panel flush title="Connected services">
                  <Loaded data={integrations.data} error={integrations.error}>
                    {(list) => <ul className="grid gap-x-6 px-[18px] pb-4 sm:grid-cols-2">{list.map((i) => <li key={i.key} className="flex items-start gap-3 border-t border-line py-2"><div className="mr-auto min-w-0"><div>{i.name}</div><div className="text-[12.5px] text-ink-2">{i.use}</div></div><Status value={i.status} /></li>)}</ul>}
                  </Loaded>
                </Panel>
              </div>

              <Panel flush title="Agents">
                <div {...scrolls} className="overflow-x-auto"><table className="grid-table">
                  <thead><tr><th>Agent</th><th>State</th><th className="num">Runs</th><th className="num">Failed</th><th className="num">Average time</th><th className="num">Tool calls today</th><th className="num">Denied</th><th>Last run</th></tr></thead>
                  <tbody>{d.agents.map((a) => <tr key={a.name}><td>{AGENTS[a.name]}</td><td><Status value={a.running ? "running" : "queued"} label={a.running ? "Running" : "Idle"} /></td><td className="num">{a.runs}</td><td className="num">{a.failed}</td><td className="num">{a.runs ? seconds(a.average_ms) : "-"}</td><td className="num">{a.tool_calls}</td><td className="num">{a.denied_calls}</td><td>{ago(a.last_run)}</td></tr>)}</tbody>
                </table></div>
              </Panel>
            </>
          );
        }}
      </Loaded>
    </>
  );
}

function RequestTable({ rows }: { rows: RequestSummary[] }) {
  return (
    <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[820px]">
      <thead><tr><th>Request</th><th>Status</th><th>Stage</th><th>High-risk findings</th><th className="num">Agents</th><th>Updated</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.id}>
          <td><Link className="hover:underline" href={`/workbench/${r.id}`}>{r.title}</Link><div className="font-mono text-[12.5px] text-ink-2">{r.reference}</div></td>
          <td><Status value={r.status} label={r.status === "running" ? r.stage_label : statusOf(r.status)[1]} /></td><td><Stage stage={r.stage} /></td>
          <td>{r.high_risks ? <Status value="high" label={`${r.high_risks} open`} /> : <Status value="queued" label={r.stage < 5 ? "Not reviewed yet" : "None open"} tone={r.stage < 5 ? "muted" : "good"} />}</td><td className="num">{r.agents.length}</td><td>{ago(r.updated_at)}</td>
        </tr>))}</tbody>
    </table></div>
  );
}
