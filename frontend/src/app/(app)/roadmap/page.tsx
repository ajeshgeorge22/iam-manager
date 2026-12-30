"use client";
import { Rows } from "@/components/content";
import { RequestPage } from "@/components/request-picker";
import { Empty, Loaded, Panel, scrolls } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { DesignView, Json } from "@/lib/types";

type Item = { name: string; start_quarter: number; quarters: number; outcomes: string[]; depends_on: string[] };
type Wave = { number: number; name: string; applications: string[]; weeks: number; rollback: string; exit_criteria: string[] };
type Advice = { advice: { kpis: { [k: string]: Json }[]; options: { [k: string]: Json }[]; engineering_standards: string[] } | null };

export default function Roadmap() {
  return <RequestPage from={8} title="Roadmap" lead="Stages, migration waves and measures of success.">{(r) => <Plan id={r.id} />}</RequestPage>;
}

function Plan({ id }: { id: string }) {
  const view = useApi<DesignView>(`/architecture/requests/${id}/design`);
  const advice = useApi<Advice>(`/architecture/requests/${id}/decisions`).data?.advice;
  return (
    <Loaded data={view.data} error={view.error}>
      {(d) => {
        const items = (d.designs.architecture?.roadmap ?? []) as unknown as Item[];
        if (!items.length) return <Empty>The architecture agent has not written a roadmap yet.</Empty>;
        const end = Math.max(...items.map((i) => i.start_quarter + i.quarters - 1));
        const waves = (d.designs.modernization?.waves ?? []) as unknown as Wave[];
        return (
          <>
            <Panel title="Stages by quarter">
              <div {...scrolls} className="overflow-x-auto"><div className="grid min-w-[720px] items-center gap-y-2.5" style={{ gridTemplateColumns: `230px repeat(${end}, minmax(48px, 1fr))` }}>
                <span />{Array.from({ length: end }, (_, i) => <span key={i} className="border-l border-line pl-1.5 text-[12.5px] text-ink-2">Q{i + 1}</span>)}
                {items.map((i, row) => (
                  <div key={i.name} className="contents">
                    <div className="pr-3" style={{ gridRow: row + 2, gridColumn: 1 }}><strong className="font-medium">{i.name}</strong><div className="text-[12.5px] text-ink-2">{i.depends_on.length ? `After ${i.depends_on.join(", ")}` : "Starts first"}</div></div>
                    <div className="rounded-md border border-accent bg-accent-wash px-2.5 py-1.5 text-[12.5px]" style={{ gridRow: row + 2, gridColumn: `${i.start_quarter + 1} / span ${i.quarters}` }}>{i.outcomes.join(". ")}</div>
                  </div>))}
              </div></div>
            </Panel>
            {waves.length > 0 && <Panel title="Migration waves"><ol className="grid gap-4 lg:grid-cols-3">{waves.map((w) => (
              <li key={w.number} className="grid content-start gap-2 rounded-lg border border-line p-3.5"><strong className="font-semibold">Wave {w.number}: {w.name}</strong><span className="text-ink-2">{w.weeks} weeks</span><ul className="list-disc pl-5">{w.applications.map((a) => <li key={a}>{a}</li>)}</ul><p><span className="text-ink-2">Rollback.</span> {w.rollback}</p><p><span className="text-ink-2">Done when.</span> {w.exit_criteria.join(". ")}</p></li>))}</ol></Panel>}
            {advice ? <><Panel title="Measures of success"><Rows rows={advice.kpis} /></Panel><Panel title="Option scores (illustrative)"><Rows rows={advice.options} /></Panel></> : <p className="text-ink-2">Measures and option scores are written after approval.</p>}
          </>
        );
      }}
    </Loaded>
  );
}
