"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useMe } from "@/components/shell";
import { Empty, ErrorNote, Loaded, PageHeader, Panel, Stage, Status, scrolls } from "@/components/ui";
import { post, useApi, type ApiError } from "@/lib/api";
import { ago } from "@/lib/format";
import type { RequestSummary } from "@/lib/types";

const TEMPLATES: [string, string][] = [
  ["Enterprise target state", "Design a target-state IAM architecture for a global enterprise supporting employees, customers, suppliers, cloud workloads and autonomous AI agents acting on behalf of named people."],
  ["Passwordless", "Design a phishing-resistant passwordless architecture for retail associates using shared devices, personal mobile devices and corporate workstations."],
  ["API authorization", "Design an authorization framework for enterprise APIs using RBAC, ABAC, least privilege and separation of duties."],
  ["Legacy modernization", "Plan the migration of legacy applications that use LDAP, SAML and custom sessions to a modern hybrid identity platform."],
  ["AI agents", "Design an identity architecture for 500 autonomous AI agents accessing APIs, databases and internal services."],
  ["Lifecycle", "Design joiner, mover and leaver automation with SCIM provisioning, access reviews and separation of duties for store staff."],
  ["PAM and PKI", "Design privileged access management with just-in-time elevation, break-glass accounts, certificate rotation and secret handling."],
  ["Review a design", "Review our login design: store associates sign in with passkeys and use SMS codes as a fallback on shared devices."],
];

export default function Workbench() {
  const me = useMe();
  const router = useRouter();
  const list = useApi<RequestSummary[]>("/architecture/requests", 5000);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function read(file: File | undefined) {
    if (!file) return;
    const content = (await file.text()).slice(0, 15_000);
    setText((t) => `${t}\n\nAttached document "${file.name}":\n${content}`.trim());
  }
  async function submit() {
    setBusy(true);
    setError(null);
    try {
      router.push(`/workbench/${(await post<{ id: string }>("/architecture/requests", { text })).id}`);
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Architecture workbench" lead="Describe what you need. The supervisor picks the specialists, and nothing is released before a person approves it." />
      {me.roles.includes("architect") ? (
        <Panel title="New request">
          <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Example requests">{TEMPLATES.map(([name, t]) => <button type="button" key={name} className="btn btn-small" onClick={() => setText(t)}>{name}</button>)}</div>
            <label htmlFor="text" className="font-medium">What do you need designed?</label>
            <textarea id="text" className="field min-h-36 resize-y" value={text} onChange={(e) => setText(e.target.value)} maxLength={20_000} placeholder="Describe the people, systems and constraints. Do not include passwords or real personal data." />
            <ErrorNote error={error} />
            <div className="flex flex-wrap items-center gap-3">
              <label className="text-[13px] text-ink-2">Attach a text document <input type="file" accept=".txt,.md,.csv,.json,.yaml" className="ml-2 text-[13px]" onChange={(e) => void read(e.target.files?.[0])} /></label>
              <button className="btn btn-primary ml-auto" disabled={busy || text.trim().length < 10}>{busy ? "Starting..." : "Start design"}</button>
            </div>
          </form>
        </Panel>
      ) : <p className="panel px-[18px] py-4 text-ink-2">Your role can read requests. Architects submit them.</p>}
      <Panel flush title="All requests">
        <Loaded data={list.data} error={list.error}>
          {(rows) => rows.length ? (
            <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[720px]"><thead><tr><th>Request</th><th>Status</th><th>Stage</th><th>Requested by</th><th>Created</th></tr></thead>
              <tbody>{rows.map((r) => <tr key={r.id}><td><Link className="hover:underline" href={`/workbench/${r.id}`}>{r.title}</Link><div className="font-mono text-[12.5px] text-ink-2">{r.reference}</div></td><td><Status value={r.status} label={r.status === "running" ? r.stage_label : undefined} /></td><td><Stage stage={r.stage} /></td><td>{r.requester}</td><td>{ago(r.created_at)}</td></tr>)}</tbody></table></div>
          ) : <Empty>No requests yet. Choose an example above to see the full workflow.</Empty>}
        </Loaded>
      </Panel>
    </>
  );
}
