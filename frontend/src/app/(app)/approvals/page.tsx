"use client";
import { useState } from "react";
import { DesignContent } from "@/components/content";
import { useMe } from "@/components/shell";
import { Dialog, Empty, ErrorNote, Hash, Loaded, PageHeader, Panel, Status, Tabs, scrolls } from "@/components/ui";
import { post, useApi, type ApiError } from "@/lib/api";
import { AGENTS, ago, when, words } from "@/lib/format";
import type { Approval, Check, Design } from "@/lib/types";

type Version = { version: number; sha256: string; intact: boolean; content: { designs?: Record<string, Design>; rego?: string }; previous: { designs?: Record<string, Design>; rego?: string } | null };
const RANK: Record<string, number> = { failed: 0, "not completed": 1, warning: 2, passed: 3, "not applicable": 4 };
const worstFirst = (checks: Check[]) => [...checks].sort((a, b) => (RANK[a.status] ?? 1) - (RANK[b.status] ?? 1));

export default function Approvals() {
  const list = useApi<Approval[]>("/approvals", 6000);
  const [open, setOpen] = useState<Approval | null>(null);
  return (
    <>
      <PageHeader title="Approvals" lead="A decision covers one exact version. If the content changes, the approval no longer applies." />
      <Loaded data={list.data} error={list.error}>
        {(all) => {
          const waiting = all.filter((a) => a.status === "pending");
          const past = all.filter((a) => a.status !== "pending");
          return (
            <>
              <Panel flush title="Waiting for a decision">
                {waiting.length ? <ul>{waiting.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line px-[18px] py-3.5">
                    <div className="mr-auto min-w-0"><strong className="font-semibold">{a.title}</strong><div className="text-ink-2">{a.reference}, {a.purpose === "design" ? "design package" : `policy ${a.version.name}`} version {a.version.version}, from {a.requester} {ago(a.created_at)}</div></div>
                    <span className="grid gap-0.5 text-[13px]">{worstFirst(a.checks).filter((c) => c.status !== "passed" && c.status !== "not applicable").slice(0, 2).map((c) => <Status key={c.name} value={c.status} label={c.detail} />)}</span>
                    <button className="btn btn-primary" onClick={() => setOpen(a)}>Review version {a.version.version}</button>
                  </li>))}</ul> : <Empty>Nothing is waiting. New designs appear here when their checks finish.</Empty>}
              </Panel>
              <Panel flush title="Earlier decisions">
                {past.length ? <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[760px]"><thead><tr><th>Item</th><th>Decision</th><th>By</th><th>Comments</th><th>When</th><th /></tr></thead>
                  <tbody>{past.map((a) => <tr key={a.id}><td>{a.title}<div className="text-[12.5px] text-ink-2">{a.reference}, {a.purpose === "design" ? "design" : "policy promotion"}, version {a.version.version}</div></td><td><Status value={a.status} /></td><td>{a.record?.approver ?? "-"}</td><td className="max-w-[260px]">{a.record?.comments || "-"}</td><td>{when(a.record?.at ?? a.created_at)}</td><td><button className="btn btn-small" onClick={() => setOpen(a)}>View</button></td></tr>)}</tbody></table></div>
                  : <Empty>No decision has been made yet.</Empty>}
              </Panel>
            </>
          );
        }}
      </Loaded>
      <Dialog wide open={!!open} onClose={() => setOpen(null)} title={open ? `${open.title}, version ${open.version.version}` : ""}>{open && <Review key={open.id} item={open} onDone={() => { setOpen(null); void list.reload(); }} />}</Dialog>
    </>
  );
}

function Review({ item, onDone }: { item: Approval; onDone: () => void }) {
  const me = useMe();
  const version = useApi<Version>(`/artifacts/versions/${item.version.version_id}`);
  const [tab, setTab] = useState("checks");
  const [comments, setComments] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const design = item.purpose === "design";
  const role = design ? "security_reviewer" : "release_manager";
  const why = item.status !== "pending" ? null : !me.roles.includes(role) ? `Only a ${words(role).toLowerCase()} can decide this.` : design && item.requester_id === me.id ? "You submitted this request, so someone else must decide." : null;
  const can = item.status === "pending" && !why;

  async function decide(action: string) {
    setBusy(true);
    setError(null);
    try {
      const body = { version_id: item.version.version_id, sha256: item.version.sha256, comments };
      await post(design ? `/architecture/requests/${item.request_id}/${action}` : `/artifacts/versions/${item.version.version_id}/promote`, body);
      onDone();
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  return (
    <Loaded data={version.data} error={version.error}>
      {(v) => {
        const designs = v.content.designs ?? {};
        const changed = v.previous?.designs ? Object.keys(designs).filter((k) => JSON.stringify(designs[k]) !== JSON.stringify(v.previous?.designs?.[k])) : [];
        const tabs: [string, string][] = [["checks", "Checks"], ...Object.keys(designs).map((k) => [k, AGENTS[k]] as [string, string]), ...(v.content.rego ? [["policy", "Policy"] as [string, string]] : []), ...(v.previous ? [["changes", "Changes"] as [string, string]] : [])];
        return (
          <>
            <Tabs label="What to review" items={tabs} value={tab} onChange={setTab} />
            <div role="tabpanel" aria-labelledby={`tab-${tab}`} className="max-h-[46vh] overflow-y-auto pr-1">
              {tab === "checks" && <ul className="grid">{worstFirst(item.checks).map((c) => <li key={c.name} className="flex flex-wrap items-center gap-x-4 border-t border-line py-2 first:border-t-0"><span className="mr-auto">{c.name}<br /><span className="text-[13px] text-ink-2">{c.detail}</span></span><Status value={c.status} /></li>)}</ul>}
              {designs[tab] && <DesignContent content={designs[tab]} />}
              {tab === "policy" && <pre className="code" tabIndex={0}>{v.content.rego}</pre>}
              {tab === "changes" && (v.content.rego ? <Diff before={v.previous?.rego ?? ""} after={v.content.rego} />
                : changed.length ? <div className="grid gap-5">{changed.map((k) => <section key={k} className="grid gap-2"><h3>{AGENTS[k]}</h3><Diff before={text(v.previous?.designs?.[k])} after={text(designs[k])} /></section>)}</div> : <p className="text-ink-2">Nothing in the designs changed since the previous version.</p>)}
            </div>
            <div className="grid gap-1.5"><span className="text-ink-2">{can ? "You are deciding on exactly this content (SHA-256)" : "SHA-256 of this version"}</span><Hash value={item.version.sha256} />{!v.intact && <p className="text-crit">The stored content does not match this hash.</p>}</div>
            {item.record && <p><Status value={item.status} /> by {item.record.approver} on {when(item.record.at)}{item.record.comments && `: ${item.record.comments}`}</p>}
            {why && <p className="text-ink-2">{why}</p>}
            {can && (
              <>
                <label className="grid gap-1.5"><span className="font-medium">Comments</span><textarea className="field min-h-16" value={comments} onChange={(e) => setComments(e.target.value)} placeholder={design ? "Required when you ask for changes" : "Optional"} /></label>
                <ErrorNote error={error} />
                <div className="flex flex-wrap items-center justify-end gap-2"><span className="mr-auto text-[13px] text-ink-2">This request ends {ago(item.expires_at)}.</span>
                  {design ? <><button className="btn btn-danger" disabled={busy} onClick={() => void decide("reject")}>Reject</button><button className="btn" disabled={busy || !comments.trim()} onClick={() => void decide("revise")}>Ask for changes</button><button className="btn btn-primary" disabled={busy || !v.intact} onClick={() => void decide("approve")}>Approve version {item.version.version}</button></>
                    : <button className="btn btn-primary" disabled={busy || !v.intact} onClick={() => void decide("promote")}>{busy ? "Testing, signing and publishing..." : "Promote to live"}</button>}
                </div>
              </>
            )}
          </>
        );
      }}
    </Loaded>
  );
}

const text = (d?: Design) => (d ? Object.entries(d).map(([k, v]) => (k === "rego" ? `rego:\n${String(v)}` : `${k}: ${JSON.stringify(v, null, 1)}`)).join("\n") : "");

/** Line comparison. Only changed lines and a little context are shown. */
function Diff({ before, after }: { before: string; after: string }) {
  const a = before.split("\n"), b = after.split("\n");
  const table = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) table[i][j] = a[i] === b[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
  const lines: [string, string][] = [];
  let i = 0, j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) { lines.push([" ", a[i++]]); j++; }
    else if (j < b.length && (i === a.length || table[i][j + 1] >= table[i + 1][j])) lines.push(["+", b[j++]]);
    else lines.push(["-", a[i++]]);
  }
  const near = lines.map((_, n) => lines.slice(Math.max(0, n - 2), n + 3).some(([k]) => k !== " "));
  return <pre className="code">{lines.map(([k, l], n) => near[n] ? <span key={n} className={`block ${k === "+" ? "bg-accent-wash" : k === "-" ? "bg-crit-wash line-through decoration-1" : "text-ink-2"}`}>{k} {l}</span> : near[n - 1] ? <span key={n} className="block text-ink-2">  ...</span> : null)}</pre>;
}
