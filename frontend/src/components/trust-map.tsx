"use client";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo, useState } from "react";
import type { Design } from "@/lib/types";

type Domain = { name: string; population: string; identity_provider: string; directory: string; assurance: string };
type Boundary = { name: string; crossing: string; control: string };

/** Target state drawn from the structured design, not from text the model drew. */
export function TrustMap({ design }: { design: Design }) {
  const domains = design.domains as unknown as Domain[];
  const boundaries = design.trust_boundaries as unknown as Boundary[];
  const [picked, setPicked] = useState<{ title: string; rows: [string, string][] } | null>(null);
  const { nodes, edges } = useMemo(() => {
    const box = (accent = false) => ({ background: accent ? "var(--accent-wash)" : "var(--raised)", color: "var(--ink)", border: `1px solid var(${accent ? "--accent" : "--line-strong"})`, borderRadius: 8, fontSize: 13, padding: "10px 12px", width: 190 });
    const place = (id: string, x: number, y: number, label: string, accent = false): Node => ({ id, position: { x, y }, data: { label }, style: box(accent), sourcePosition: "right" as Node["sourcePosition"], targetPosition: "left" as Node["targetPosition"] });
    const link = (source: string, target: string, label = ""): Edge => ({ id: `${source}-${target}`, source, target, label, markerEnd: { type: MarkerType.ArrowClosed, color: "var(--line-strong)" }, labelStyle: { fill: "var(--ink-2)", fontSize: 11 }, labelBgStyle: { fill: "var(--page)" } });
    const middle = ((domains.length - 1) * 95) / 2;
    return {
      nodes: [
        ...domains.flatMap((d, i) => [place(`p${i}`, 0, i * 95, d.name), place(`i${i}`, 260, i * 95, d.identity_provider)]),
        place("api", 540, middle, "Enforcement point at each API"), place("pdp", 820, middle - 70, "Policy decision point", true), place("svc", 820, middle + 70, "Applications and data"), place("log", 1090, middle - 70, "Decision log"),
      ],
      edges: [...domains.flatMap((_, i) => [link(`p${i}`, `i${i}`, "signs in"), link(`i${i}`, "api", "token")]), link("api", "pdp", "allowed?"), link("api", "svc", "if allowed"), link("pdp", "log")],
    };
  }, [domains]);
  return (
    <div className="grid gap-3">
      <div className="h-[430px] overflow-hidden rounded-lg border border-line bg-page">
        <ReactFlow nodes={nodes} edges={edges} fitView nodesConnectable={false} nodesDraggable proOptions={{ hideAttribution: false }} zoomOnScroll={false} preventScrolling={false}
          onNodeClick={(_, n) => {
            const d = /^[pi]\d+$/.test(n.id) ? domains[Number(n.id.slice(1))] : null;
            setPicked(d ? { title: d.name, rows: [["Who", d.population], ["Signs in with", d.identity_provider], ["Directory", d.directory], ["Assurance", d.assurance]] }
              : { title: String(n.data.label), rows: boundaries.filter((b) => b.name.includes("API") || n.id !== "api").map((b) => [b.name, b.control]) });
          }}>
          <Background gap={22} color="var(--line)" /><Controls showInteractive={false} />
        </ReactFlow>
      </div>
      {picked ? (
        <div className="rounded-lg border border-line p-3" aria-live="polite"><h3 className="mb-1">{picked.title}</h3><dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[180px_1fr]">{picked.rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-ink-2">{k}</dt><dd>{v}</dd></div>)}</dl></div>
      ) : <p className="text-[13px] text-ink-2">Select a box to see its details. Drag to rearrange.</p>}
    </div>
  );
}
