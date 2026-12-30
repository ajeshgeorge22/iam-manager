"use client";
import { Play } from "lucide-react";
import { useState } from "react";
import { Empty, ErrorNote, Loaded, PageHeader, Panel, Status } from "@/components/ui";
import { post, useApi, type ApiError } from "@/lib/api";
import { when } from "@/lib/format";
import type { Evaluation } from "@/lib/types";

const DEMOS: { key: string; suite: string; title: string; about: string; run: boolean }[] = [
  { key: "passwordless", suite: "Demo A", title: "A. Passwordless store associate", about: "A browser with a virtual security key signs in to the store portal. A password alone is refused.", run: false },
  { key: "authorization", suite: "Demo B", title: "B. Fine-grained authorization", about: "Real requests to the inventory API: allowed, wrong store, wrong region, self-approval and another company.", run: true },
  { key: "agent", suite: "Demo C", title: "C. Autonomous agent", about: "SPIRE attests a container, Keycloak and Vault give it short-lived credentials, and suspension stops it.", run: true },
  { key: "lifecycle", suite: "Lifecycle", title: "Joiner, mover and leaver", about: "Invented HR events change real Keycloak accounts through its SCIM interface.", run: true },
];

export default function Lab() {
  const results = useApi<Evaluation[]>("/evaluations", 10_000);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function run(key: string) {
    setBusy(key); setError(null);
    try { await post(`/lab/demos/${key}/run`); await results.reload(); } catch (e) { setError(e as ApiError); }
    setBusy(null);
  }
  return (
    <>
      <PageHeader title="Identity lab" lead="Demonstrations on running identity software. Each result below was recorded by a real run." >
        <a className="btn" href="http://localhost:3001" target="_blank" rel="noreferrer">Store portal</a><a className="btn" href="http://localhost:3002" target="_blank" rel="noreferrer">Supplier portal</a>
      </PageHeader>
      <ErrorNote error={error} />
      <Loaded data={results.data} error={results.error}>
        {(all) => {
          const known = DEMOS.map((d) => d.suite);
          const other = [...new Set(all.map((e) => e.suite))].filter((s) => !known.includes(s));
          return (
            <>
              {DEMOS.map((d) => <Suite key={d.key} title={d.title} about={d.about} rows={all.filter((e) => e.suite === d.suite)} action={d.run && <button className="btn btn-primary btn-small" disabled={!!busy} onClick={() => void run(d.key)}><Play size={14} />{busy === d.key ? "Running..." : "Run now"}</button>} />)}
              {other.map((s) => <Suite key={s} title={s} about="" rows={all.filter((e) => e.suite === s)} />)}
            </>
          );
        }}
      </Loaded>
    </>
  );
}

function Suite({ title, about, rows, action }: { title: string; about: string; rows: Evaluation[]; action?: React.ReactNode }) {
  const bad = rows.filter((r) => r.status !== "passed").length;
  return (
    <Panel flush title={title} action={<>{rows.length > 0 && <Status value={bad ? "failed" : "passed"} label={bad ? `${bad} of ${rows.length} not as expected` : `${rows.length} of ${rows.length} as expected`} />}{action}</>}>
      {about && <p className="-mt-1 px-[18px] pb-3 text-ink-2">{about}</p>}
      {rows.length ? (
        <ol>{rows.map((r) => (
          <li key={r.id} className="border-t border-line"><details><summary className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 px-[18px] py-2.5"><span className="mr-auto"><span className="block">{r.name}</span><span className="text-[13px] text-ink-2">{r.detail}</span></span>{r.integration !== "live" && <Status value="Simulated" label={r.integration} />}<Status value={r.status} label={r.status === "passed" ? "As expected" : undefined} /></summary>
            <pre className="code mx-[18px] mb-3">{JSON.stringify(r.evidence, null, 2)}</pre></details></li>))}
          <li className="border-t border-line px-[18px] py-2 text-[13px] text-ink-2">Run {when(rows[0].created_at)}</li></ol>
      ) : <Empty>No recorded run yet.</Empty>}
    </Panel>
  );
}
