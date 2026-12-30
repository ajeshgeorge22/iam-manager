"use client";
import { Download } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useMe } from "@/components/shell";
import { ErrorNote, Loaded, PageHeader, Panel, Stage, Status, Tag } from "@/components/ui";
import { post, useApi, useEvents, type ApiError } from "@/lib/api";
import { AGENTS, ago, seconds } from "@/lib/format";
import type { AgentsView, RequestDetail } from "@/lib/types";

const STEPS = ["Understand", "Plan", "Design", "Combine", "Review and test", "Approval", "Implementation", "Package"];

export default function RequestDetails() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const request = useApi<RequestDetail>(`/architecture/requests/${id}`, 5000);
  const agents = useApi<AgentsView>(`/architecture/requests/${id}/agents`, 5000);
  useEvents(id, () => { void request.reload(); void agents.reload(); });
  const [answers, setAnswers] = useState<string[]>([]);
  const [error, setError] = useState<ApiError | null>(null);

  async function act(path: string, body = {}) {
    setError(null);
    try { await post(`/architecture/requests/${id}/${path}`, body); await request.reload(); } catch (e) { setError(e as ApiError); }
  }

  return (
    <Loaded data={request.data} error={request.error}>
      {(r) => {
        const open = !["completed", "rejected", "cancelled"].includes(r.status);
        const q = `?request=${r.id}`;
        return (
          <>
            <PageHeader title={r.title} lead={`${r.reference}, requested by ${r.requester} ${ago(r.created_at)}`}>
              {r.is_requester && open && <button className="btn btn-danger" onClick={() => void act("cancel")}>Cancel request</button>}
              <a className="btn" href={`/api/v1/architecture/requests/${r.id}/export`}><Download size={16} />Export package</a>
            </PageHeader>
            <ErrorNote error={error} />

            <Panel>
              <div className="mb-4 flex flex-wrap items-center gap-4"><span className="text-[16px] font-medium" aria-live="polite"><Status value={r.status} label={r.status === "running" || r.status === "queued" ? r.stage_label : undefined} /></span>{r.error && <span className="text-crit">{r.error}</span>}</div>
              <ol className="grid grid-cols-2 gap-x-1 gap-y-3 sm:grid-cols-4 xl:grid-cols-8">{STEPS.map((s, i) => {
                const n = i + 1;
                const done = r.stage > n || r.status === "completed";
                return <li key={s} className="grid gap-1.5"><i className={`h-1 rounded-sm ${done ? "bg-accent" : r.stage === n && open ? "animate-pulse bg-accent motion-reduce:animate-none" : "bg-line"}`} /><span className={`text-[13px] ${r.stage === n && open ? "font-medium" : "text-ink-2"}`}>{n}. {s}</span></li>;
              })}</ol>
              {r.stage >= 3 && (
                <p className="mt-4 flex flex-wrap gap-x-5 gap-y-1">
                  <Link className="link" href={`/design${q}`}>Design</Link><Link className="link" href={`/security${q}`}>Security review</Link><Link className="link" href="/approvals">Approvals</Link><Link className="link" href={`/implementation${q}`}>Implementation</Link><Link className="link" href={`/roadmap${q}`}>Roadmap</Link><Link className="link" href={`/monitoring${q}`}>Agent details</Link>
                </p>)}
            </Panel>

            {r.status === "needs_input" && (
              <Panel title="The supervisor needs an answer" className="border-warn">
                {r.is_requester ? (
                  <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); void act("clarifications", { answers: r.questions.map((_, i) => answers[i] ?? "") }); }}>
                    {r.questions.map((question, i) => <label key={question} className="grid gap-1.5"><span className="font-medium">{question}</span><input className="field" value={answers[i] ?? ""} onChange={(e) => setAnswers((a) => r.questions.map((_, j) => (j === i ? e.target.value : a[j] ?? "")))} /></label>)}
                    <button className="btn btn-primary justify-self-start" disabled={r.questions.some((_, i) => (answers[i] ?? "").trim().length < 2)}>Send and continue</button>
                  </form>
                ) : <p className="text-ink-2">{r.requester} submitted this request and can answer: {r.questions.join(" ")}</p>}
              </Panel>
            )}
            {r.status === "awaiting_approval" && <p className="panel border-warn px-[18px] py-3.5">{r.is_requester ? "Someone other than you must decide. A security reviewer will find this under Approvals." : me.roles.includes("security_reviewer") ? <>This design waits for your decision. <Link className="link" href="/approvals">Review it</Link>.</> : "This design waits for a security reviewer."}</p>}

            <div className="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
              <Panel title="Agent runs">
                <Loaded data={agents.data} error={agents.error}>
                  {(a) => (
                    <ol className="grid gap-0">
                      {[...a.executions].reverse().map((x) => (
                        <li key={x.id} className="grid gap-1 border-t border-line py-2.5 first:border-t-0">
                          <div className="flex flex-wrap items-center gap-3"><strong className="font-medium">{AGENTS[x.agent]}</strong>{x.attempt > 1 && <Tag>Correction</Tag>}<span className="ml-auto text-[13px] text-ink-2">{seconds(x.duration_ms)}</span><Status value={x.status} /></div>
                          <span className="text-[13px]">{x.error ?? x.output_summary ?? x.task}</span>
                          {x.reason && <span className="text-[13px] text-ink-2">Why: {x.reason}</span>}
                        </li>
                      ))}
                      {!a.executions.length && <li className="text-ink-2">The worker has not started yet.</li>}
                    </ol>
                  )}
                </Loaded>
              </Panel>
              <div className="grid content-start gap-4">
                <Panel title="Requirement">
                  <p className="whitespace-pre-wrap">{r.text}</p>
                  {r.removed_data.length > 0 && <p className="mt-2 text-warn">Removed before processing: {r.removed_data.join(", ")}.</p>}
                  {r.clarifications.map((c) => <p key={c.question} className="mt-3"><span className="text-ink-2">{c.question}</span><br />{c.answer}</p>)}
                </Panel>
                {r.domains.length > 0 && <Panel title="Why these specialists"><ul className="grid gap-2">{r.domains.map((d) => <li key={d.domain}><strong className="font-medium">{AGENTS[d.domain]}</strong><br /><span className="text-ink-2">{d.reason}</span></li>)}</ul></Panel>}
                {r.requirements.length > 0 && (
                  <Panel title="Requirements and their answers"><ul className="grid gap-3">{r.requirements.map((x) => {
                    const by = [...new Set(r.trace_links.filter((t) => t.source_id === x.key && t.relation === "answered by").map((t) => t.target_id))];
                    return <li key={x.key}><span className="mr-2 font-mono text-[12.5px] text-ink-2">{x.key}</span>{x.text}<div className="text-[13px] text-ink-2">{by.length ? `Answered by ${by.join(", ")}` : "No recommendation yet"}</div></li>;
                  })}</ul></Panel>)}
                <Panel title="Run"><dl className="grid grid-cols-[140px_1fr] gap-y-1"><dt className="text-ink-2">Stage</dt><dd><Stage stage={r.stage} /></dd><dt className="text-ink-2">Model</dt><dd>{r.llm_mode === "scripted" ? "Prepared answers, no provider" : "Live provider"}</dd><dt className="text-ink-2">Tokens</dt><dd>{r.tokens.toLocaleString("en")}</dd><dt className="text-ink-2">Cost</dt><dd>${r.cost_usd.toFixed(2)}</dd></dl></Panel>
              </div>
            </div>
          </>
        );
      }}
    </Loaded>
  );
}
