"use client";
import Link from "next/link";
import { useState } from "react";
import { useMe } from "@/components/shell";
import { Dialog, Empty, ErrorNote, Loaded, PageHeader, Panel, Status, scrolls } from "@/components/ui";
import { post, useApi, type ApiError } from "@/lib/api";
import { when } from "@/lib/format";
import type { VersionInfo } from "@/lib/types";

type Policies = {
  live: { available: boolean; policy_id: string | null; release: { revision: string; released_by: string; released_at: string } | null };
  candidates: { version: VersionInfo; policy_id: string; change_note: string; status: string; rego: string; request_id: string; reference: string }[];
};
type Answer = { source: string; allow: boolean; reasons: string[]; available: boolean; milliseconds: number };

const person = (roles: string[], extra = {}) => ({ type: "user", id: "u1", tenant: "northstar", roles, store: "0412", region: "west", assurance: "AAL2", ...extra });
const stock = (extra = {}) => ({ type: "inventory", tenant: "northstar", store: "0412", region: "west", ...extra });
const agent = (status: string) => ({ subject: { type: "agent", id: "spiffe://northstar.example/agent/replenishment", tenant: "northstar", roles: [] }, action: "inventory.read", resource: stock(), agent: { spiffe_id: "spiffe://northstar.example/agent/replenishment", status, expires_at: "2099-01-01T00:00:00Z", scopes: [{ resource: "inventory", actions: ["inventory.read"], stores: ["0412"] }] }, context: {} });
const CASES: [string, object][] = [
  ["Associate reads own store", { subject: person(["store_associate"]), action: "inventory.read", resource: stock(), context: {} }],
  ["Associate reads another store", { subject: person(["store_associate"]), action: "inventory.read", resource: stock({ store: "0999" }), context: {} }],
  ["Manager reads another region", { subject: person(["store_manager"]), action: "inventory.read", resource: stock({ store: "0977", region: "east" }), context: {} }],
  ["Manager changes stock on a personal device", { subject: person(["store_manager"]), action: "inventory.adjust", resource: stock(), context: { managed_device: false } }],
  ["Approver approves own order", { subject: person(["finance_approver"]), action: "order.approve", resource: { type: "order", tenant: "northstar", region: "west", created_by: "u1" }, context: {} }],
  ["AI agent in its scope", agent("active")], ["Revoked AI agent", agent("revoked")],
  ["User from another company", { subject: person(["store_manager"], { tenant: "contoso" }), action: "inventory.read", resource: stock(), context: {} }],
];

export default function PoliciesPage() {
  const me = useMe();
  const view = useApi<Policies>("/policies", 8000);
  const [shown, setShown] = useState<Policies["candidates"][number] | null>(null);
  const [target, setTarget] = useState("");
  const [input, setInput] = useState(JSON.stringify(CASES[0][1], null, 2));
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const simulates = me.roles.some((r) => ["architect", "security_reviewer", "release_manager"].includes(r));
  let valid = true;
  try { JSON.parse(input); } catch { valid = false; }

  async function run(body = input) {
    setBusy(true); setError(null); setAnswer(null);
    try { setAnswer(await post<Answer>("/policies/simulate", { input: JSON.parse(body), version_id: target || null })); } catch (e) { setError(e as ApiError); }
    setBusy(false);
  }

  return (
    <>
      <PageHeader title="Policies" lead="Agents write Rego. OPA tests it against rules that people wrote, and only an approved version goes live." />
      <Loaded data={view.data} error={view.error}>
        {(p) => (
          <>
            <Panel title="Live policy" action={me.roles.includes("release_manager") && p.live.policy_id !== "northstar-baseline" && (
              <button className="btn btn-small btn-danger" disabled={busy} onClick={async () => { setBusy(true); try { await post("/policies/rollback"); await view.reload(); } catch (e) { setError(e as ApiError); } setBusy(false); }}>Return to baseline</button>)}>
              {p.live.available && p.live.release ? <p className="flex flex-wrap items-center gap-x-6 gap-y-1"><Status value="Live" label={p.live.policy_id ?? ""} /><span className="font-mono text-[12.5px]">{p.live.release.revision}</span><span className="text-ink-2">Signed bundle released by {p.live.release.released_by}, {when(p.live.release.released_at)}</span></p>
                : <p className="text-crit">OPA did not answer. Every request is denied until it does.</p>}
            </Panel>
            {simulates && (
              <Panel title="Decision simulator">
                <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                  <div className="grid content-start gap-3">
                    <label className="grid gap-1.5"><span className="font-medium">Ask this policy</span><select className="field" value={target} onChange={(e) => { setTarget(e.target.value); setAnswer(null); }}><option value="">Live: {p.live.policy_id}</option>{p.candidates.map((c) => <option key={c.version.version_id} value={c.version.version_id}>{c.policy_id} from {c.reference}</option>)}</select></label>
                    <div className="flex flex-wrap gap-2" role="group" aria-label="Example questions">{CASES.map(([name, value]) => <button key={name} className="btn btn-small" onClick={() => { const t = JSON.stringify(value, null, 2); setInput(t); void run(t); }}>{name}</button>)}</div>
                    <div aria-live="polite" className="min-h-24">
                      {busy && <p className="text-ink-2">Asking OPA...</p>}
                      <ErrorNote error={error} />
                      {answer && <div className={`rounded-lg border p-4 ${answer.allow ? "border-good" : "border-crit bg-crit-wash"}`}><p className="text-[18px] font-semibold"><Status value={answer.allow ? "passed" : "denied"} label={answer.allow ? "Allowed" : "Denied"} /></p>{answer.reasons.map((r) => <p key={r}>{r}</p>)}<p className="mt-1 text-[13px] text-ink-2">Answered by the {answer.source} in {answer.milliseconds} ms</p></div>}
                    </div>
                  </div>
                  <div className="grid content-start gap-2"><label htmlFor="input" className="font-medium">Input</label><textarea id="input" spellCheck={false} className="field min-h-[330px] font-mono text-[12.5px]" value={input} onChange={(e) => setInput(e.target.value)} aria-invalid={!valid} /><div className="flex items-center gap-3">{!valid && <span className="text-crit">This is not valid JSON.</span>}<button className="btn btn-primary ml-auto" disabled={busy || !valid} onClick={() => void run()}>Ask</button></div></div>
                </div>
              </Panel>)}
            <Panel flush title="Versions written by agents">
              {p.candidates.length ? <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[720px]"><thead><tr><th>Policy</th><th>From</th><th>What changed</th><th>State</th><th /></tr></thead><tbody>{p.candidates.map((c) => <tr key={c.version.version_id}><td>{c.policy_id}<div className="font-mono text-[12.5px] text-ink-2">{c.version.sha256.slice(0, 16)}</div></td><td><Link className="link" href={`/workbench/${c.request_id}`}>{c.reference}</Link></td><td className="max-w-[340px]">{c.change_note}</td><td><Status value={c.status} /></td><td><button className="btn btn-small" onClick={() => setShown(c)}>View Rego</button></td></tr>)}</tbody></table></div>
                : <Empty>No approved request has produced a policy yet.</Empty>}
            </Panel>
          </>
        )}
      </Loaded>
      <Dialog wide open={!!shown} onClose={() => setShown(null)} title={shown?.policy_id ?? ""}><pre className="code max-h-[65vh]" tabIndex={0}>{shown?.rego}</pre></Dialog>
    </>
  );
}
