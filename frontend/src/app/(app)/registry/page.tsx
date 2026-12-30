"use client";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useMe } from "@/components/shell";
import { Dialog, ErrorNote, Loaded, PageHeader, Panel, Status, scrolls } from "@/components/ui";
import { post, useApi, type ApiError } from "@/lib/api";
import { ago, when } from "@/lib/format";

type Agent = { id: string; name: string; spiffe_id: string; owner: string; owner_account: string | null; purpose: string; scopes: { resource: string; actions: string[]; stores: string[] }[]; credential_reference: string; status: string; expires_at: string; proposer: string; proposer_id: string; decided_by: string | null };

export default function Registry() {
  const me = useMe();
  const list = useApi<Agent[]>("/agents/registry", 6000);
  const [adding, setAdding] = useState(false);
  const [stopping, setStopping] = useState<Agent | null>(null);
  const [moving, setMoving] = useState<Agent | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const reviewer = me.roles.includes("security_reviewer");
  const stops = reviewer || me.roles.includes("platform_admin");

  async function act(a: Agent, decision: string) {
    setError(null);
    try { await post(`/agents/registry/${a.id}/${decision}`); setStopping(null); await list.reload(); } catch (e) { setError(e as ApiError); }
  }
  return (
    <>
      <PageHeader title="Agent registry" lead="Every AI agent has its own identity, an owner, a scope and an end date. Services check this list on each request.">
        {me.roles.includes("architect") && <button className="btn btn-primary" onClick={() => setAdding(true)}><Plus size={16} />Propose an agent</button>}
      </PageHeader>
      {!stopping && <ErrorNote error={error} />}
      <Panel flush>
        <Loaded data={list.data} error={list.error}>
          {(rows) => (
            <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[900px] [&_th]:border-t-0"><thead><tr><th>Agent</th><th>Owner</th><th>May do</th><th>State</th><th>Ends</th><th /></tr></thead>
              <tbody>{rows.map((a) => (
                <tr key={a.id}><td><strong className="font-medium">{a.name}</strong><div className="font-mono text-[12px] text-ink-2">{a.spiffe_id}</div><div className="max-w-[320px] text-[13px] text-ink-2">{a.purpose}</div></td><td>{a.owner}<div className="text-[13px] text-ink-2">{a.owner_account ?? "no account named"}</div></td>
                  <td>{a.scopes.map((s, i) => <div key={i}>{s.actions.join(", ")}<div className="text-[13px] text-ink-2">stores {s.stores.join(", ")}</div></div>)}</td>
                  <td><Status value={a.status} />{a.decided_by && <div className="text-[12.5px] text-ink-2">by {a.decided_by}</div>}</td><td title={when(a.expires_at)}>{ago(a.expires_at)}</td>
                  <td><div className="flex justify-end gap-2">
                    {a.status === "requested" && reviewer && (a.proposer_id === me.id ? <span className="text-ink-2">You proposed this</span> : <><button className="btn btn-small" onClick={() => void act(a, "reject")}>Decline</button><button className="btn btn-small btn-primary" onClick={() => void act(a, "approve")}>Approve</button></>)}
                    {a.status === "suspended" && me.roles.includes("architect") && <button className="btn btn-small" onClick={() => { setError(null); setMoving(a); }}>Name new owner</button>}
                    {["active", "suspended"].includes(a.status) && stops && <button className="btn btn-small btn-danger" onClick={() => { setError(null); setStopping(a); }}>Revoke</button>}
                  </div></td></tr>))}</tbody></table></div>)}
        </Loaded>
      </Panel>
      <Dialog open={!!stopping} onClose={() => setStopping(null)} title={`Revoke ${stopping?.name}?`}>
        <p>Its next request will be denied. This cannot be undone here; a new registration is needed to bring the agent back.</p><ErrorNote error={error} />
        <div className="flex justify-end gap-2"><button className="btn" onClick={() => setStopping(null)}>Keep it</button><button className="btn btn-danger" onClick={() => stopping && void act(stopping, "revoke")}>Revoke agent</button></div>
      </Dialog>
      <Dialog open={!!moving} onClose={() => setMoving(null)} title={`New owner for ${moving?.name}`}>{moving && <NewOwner agent={moving} onDone={() => { setMoving(null); void list.reload(); }} />}</Dialog>
      <Dialog open={adding} onClose={() => setAdding(false)} title="Propose an agent"><NewAgent onDone={() => { setAdding(false); void list.reload(); }} /></Dialog>
    </>
  );
}

function NewOwner({ agent, onDone }: { agent: Agent; onDone: () => void }) {
  const [error, setError] = useState<ApiError | null>(null);
  async function submit(data: FormData) {
    try { await post(`/agents/registry/${agent.id}/owner`, { owner: String(data.get("owner")).trim(), owner_account: String(data.get("account")).trim() }); onDone(); } catch (e) { setError(e as ApiError); }
  }
  return (
    <form className="grid gap-3" action={submit}>
      <p>An agent stops when its owner no longer has an account. After you name a new owner, a security reviewer must approve it again.</p>
      <label className="grid gap-1.5"><span className="font-medium">Named owner</span><input name="owner" required minLength={3} className="field" /></label>
      <label className="grid gap-1.5"><span className="font-medium">User name of the owner</span><input name="account" required className="field" /></label>
      <ErrorNote error={error} /><button className="btn btn-primary justify-self-end">Send for approval</button>
    </form>
  );
}

function NewAgent({ onDone }: { onDone: () => void }) {
  const [error, setError] = useState<ApiError | null>(null);
  async function submit(data: FormData) {
    const value = (k: string) => String(data.get(k) ?? "").trim();
    const items = (k: string) => value(k).split(",").map((s) => s.trim()).filter(Boolean);
    try {
      await post("/agents/registry", { name: value("name"), owner: value("owner"), owner_account: value("account"), purpose: value("purpose"), days_valid: Number(value("days")), scopes: [{ resource: value("resource"), actions: items("actions"), stores: items("stores") }] });
      onDone();
    } catch (e) { setError(e as ApiError); }
  }
  const field = (name: string, label: string, props = {}) => <label className="grid gap-1.5"><span className="font-medium">{label}</span><input name={name} required className="field" {...props} /></label>;
  return (
    <form className="grid gap-3" action={submit}>
      {field("name", "Name, in lower case with hyphens", { pattern: "[a-z][a-z0-9\\-]{2,40}", placeholder: "shelf-audit" })}{field("owner", "Named owner", { placeholder: "Jordan Bell, store operations lead" })}{field("account", "User name of the owner", { placeholder: "jordan", pattern: "[\\w.@+\\-]{2,120}" })}{field("purpose", "Purpose", { minLength: 10 })}
      <div className="grid gap-3 sm:grid-cols-2">{field("resource", "Resource", { defaultValue: "inventory" })}{field("actions", "Actions", { defaultValue: "inventory.read" })}{field("stores", "Stores", { defaultValue: "0412" })}{field("days", "Days until it ends", { type: "number", min: 1, max: 365, defaultValue: 90 })}</div>
      <ErrorNote error={error} /><p className="text-[13px] text-ink-2">A security reviewer must approve it before it can act.</p><button className="btn btn-primary justify-self-end">Propose</button>
    </form>
  );
}
