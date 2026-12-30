"use client";
import { useState } from "react";
import { DesignContent } from "@/components/content";
import { RequestPage } from "@/components/request-picker";
import { TrustMap } from "@/components/trust-map";
import { Empty, Hash, Loaded, Panel, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { AGENTS, words } from "@/lib/format";
import type { DesignView, RequestDetail } from "@/lib/types";

export default function DesignStudio() {
  return <RequestPage from={5} title="Design studio" lead="The proposed architecture, one tab for each specialist.">{(r) => <Studio key={r.id} request={r} />}</RequestPage>;
}

type Decisions = { records: { number: number; title: string; context: string; decision: string; consequences: string }[] };

function Studio({ request }: { request: RequestDetail }) {
  const view = useApi<DesignView>(`/architecture/requests/${request.id}/design`, 5000);
  const decisions = useApi<Decisions>(`/architecture/requests/${request.id}/decisions`, 8000);
  const [tab, setTab] = useState("architecture");
  return (
    <Loaded data={view.data} error={view.error}>
      {(d) => {
        const names = Object.keys(AGENTS).filter((n) => d.designs[n]);
        if (!names.length) return <Empty>The specialists have not finished a design yet.</Empty>;
        const current = tab === "decisions" || d.designs[tab] ? tab : names[0];
        return (
          <Panel flush>
            <div className="px-3 pt-2"><Tabs label="Designs" value={current} onChange={setTab} items={[...names.map((n) => [n, AGENTS[n]] as [string, string]), ["decisions", "Decisions"]]} /></div>
            <div role="tabpanel" aria-labelledby={`tab-${current}`} className="grid gap-6 p-[18px]">
              {!d.complete && <p className="text-warn">Work in progress. The package is not assembled yet.</p>}
              {current === "decisions" ? (
                <>
                  {d.resolved_decisions.length > 0 && <section className="grid gap-2"><h3>Conflicts the supervisor resolved</h3>{d.resolved_decisions.map((x) => <p key={x.key}><strong className="font-medium">{words(x.key)}: {x.value}</strong><br /><span className="text-ink-2">{x.reason}</span></p>)}</section>}
                  <section className="grid gap-4"><h3>Architecture decision records</h3>
                    {decisions.data?.records.length ? decisions.data.records.map((a) => (
                      <article key={a.number} className="grid max-w-[80ch] gap-1 border-l-2 border-accent pl-4"><strong className="font-medium">ADR {a.number}: {a.title}</strong><p><span className="text-ink-2">Context.</span> {a.context}</p><p><span className="text-ink-2">Decision.</span> {a.decision}</p><p><span className="text-ink-2">Consequences.</span> {a.consequences}</p></article>
                    )) : <p className="text-ink-2">Decision records are written after approval.</p>}</section>
                </>
              ) : (
                <>
                  {current === "architecture" && <section className="grid gap-2"><h3>Target state</h3><TrustMap design={d.designs.architecture} /></section>}
                  <DesignContent content={d.designs[current]} diagrams={current !== "architecture"} />
                  {current === "authorization" && <section className="grid gap-2"><h3>Rego policy</h3><pre className="code max-h-[420px]">{String(d.designs.authorization.rego)}</pre></section>}
                </>
              )}
              {d.version && <section className="grid gap-1.5"><h3>Package version {d.version.version}, SHA-256</h3><Hash value={d.version.sha256} /></section>}
            </div>
          </Panel>
        );
      }}
    </Loaded>
  );
}
