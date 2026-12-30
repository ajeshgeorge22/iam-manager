"use client";
import { useState } from "react";
import { Empty, ErrorNote, Loaded, PageHeader, Panel, Status, scrolls } from "@/components/ui";
import { get, useApi, type ApiError } from "@/lib/api";
import { when, words } from "@/lib/format";
import type { Json } from "@/lib/types";

type Event = { seq: number; actor_kind: string; actor: string; action: string; target_kind: string; target_id: string; decision: string; details: Record<string, Json>; occurred_at: string; hash: string; trace_id: string | null };
const FILTERS = [["", "Everything"], ["request", "Requests"], ["approval", "Approval requests"], ["artifact", "Decisions"], ["policy", "Policy releases"], ["registry", "Agent registry"], ["tool", "Denied tool calls"], ["inventory", "Inventory API"], ["lab", "Lab runs"]];

export default function Audit() {
  const [action, setAction] = useState("");
  const events = useApi<Event[]>(`/audit/events${action ? `?action=${action}` : ""}`, 8000);
  const [check, setCheck] = useState<{ checked: number; intact: boolean; first_broken: number | null } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  return (
    <>
      <PageHeader title="Audit trail" lead="Records can be added but not changed. Each one contains the hash of the record before it.">
        <button className="btn" onClick={async () => { setError(null); try { setCheck(await get("/audit/verify")); } catch (e) { setError(e as ApiError); } }}>Verify the chain</button>
      </PageHeader>
      <ErrorNote error={error} />
      {check && <p className="panel px-[18px] py-3" role="status"><Status value={check.intact ? "passed" : "failed"} label={check.intact ? `All ${check.checked} records are intact` : `The chain breaks at record ${check.first_broken}`} /></p>}
      <Panel flush title="Events" action={<label className="flex items-center gap-2"><span className="text-ink-2">Show</span><select className="field w-auto" value={action} onChange={(e) => setAction(e.target.value)}>{FILTERS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>}>
        <Loaded data={events.data} error={events.error}>
          {(rows) => rows.length ? (
            <div {...scrolls} className="overflow-x-auto"><table className="grid-table min-w-[860px]"><thead><tr><th className="num">No.</th><th>Time</th><th>Who</th><th>Action</th><th>Result</th><th>Details</th></tr></thead>
              <tbody>{rows.map((e) => <tr key={e.seq}><td className="num text-ink-2">{e.seq}</td><td className="whitespace-nowrap">{when(e.occurred_at)}</td><td>{e.actor}<div className="text-[12.5px] text-ink-2">{words(e.actor_kind)}</div></td><td>{words(e.action)}</td>
                <td><Status value={/denied|refused|stopped/.test(e.decision) ? "denied" : "done"} label={words(e.decision)} /></td>
                <td className="max-w-[420px]"><details><summary className="cursor-pointer truncate font-mono text-[12.5px] text-ink-2">{e.target_id}</summary><pre className="code mt-1">{JSON.stringify({ target: `${e.target_kind} ${e.target_id}`, ...e.details, hash: e.hash }, null, 2)}</pre></details></td></tr>)}</tbody></table></div>
          ) : <Empty>No event matches.</Empty>}
        </Loaded>
      </Panel>
    </>
  );
}
