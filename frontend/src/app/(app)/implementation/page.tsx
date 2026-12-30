"use client";
import { Download } from "lucide-react";
import { useState } from "react";
import { RequestPage } from "@/components/request-picker";
import { Empty, Hash, Loaded, Panel, Status } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { RequestDetail, TestRun, VersionInfo } from "@/lib/types";

type Implementation = { version: VersionInfo | null; content: { summary: string; files: { path: string; language: string; purpose: string; content: string }[]; run_notes: string[] } | null };

export default function ImplementationPage() {
  return <RequestPage from={8} title="Implementation" lead="Reference code written after approval and tested in a container without network access.">{(r) => <Files key={r.id} request={r} />}</RequestPage>;
}

function Files({ request }: { request: RequestDetail }) {
  const view = useApi<Implementation>(`/architecture/requests/${request.id}/implementation`, 6000);
  const tests = useApi<{ tests: TestRun[] }>(`/architecture/requests/${request.id}/security`, 6000).data?.tests.filter((t) => t.suite.startsWith("sandbox"));
  const [picked, setPicked] = useState(0);
  return (
    <Loaded data={view.data} error={view.error}>
      {({ content, version }) => {
        if (!content || !version) return <Empty>Code is written only after a person approves the design.</Empty>;
        const file = content.files[picked] ?? content.files[0];
        return (
          <>
            <Panel title="Sandbox results" action={<a className="btn btn-small" href={`/api/v1/architecture/requests/${request.id}/export`}><Download size={15} />Download ZIP</a>}>
              {tests?.length ? <ul className="grid gap-x-8 sm:grid-cols-2">{tests.map((t) => <li key={t.id} className="flex gap-3 border-t border-line py-2"><span className="mr-auto">{t.suite.replace("sandbox: ", "")}</span><span className="text-[13px] text-ink-2">{t.passed} passed, {t.failed} failed</span><Status value={t.status} /></li>)}</ul> : <p className="text-ink-2">Tests are running.</p>}
            </Panel>
            <Panel flush title="Files">
              <div className="grid border-t border-line lg:grid-cols-[270px_minmax(0,1fr)]">
                <ul className="border-line p-2 lg:border-r">{content.files.map((f, i) => <li key={f.path}><button aria-pressed={f === file} onClick={() => setPicked(i)} className={`w-full rounded px-2.5 py-1.5 text-left font-mono text-[12.5px] ${f === file ? "bg-accent-wash" : "hover:bg-raised"}`}>{f.path}</button></li>)}</ul>
                <div className="grid min-w-0 content-start gap-2 p-3"><p className="text-ink-2">{file.purpose}</p><pre className="code max-h-[560px]" tabIndex={0}>{file.content}</pre></div>
              </div>
            </Panel>
            <Panel title={`Version ${version.version}, SHA-256`}><Hash value={version.sha256} /><ul className="mt-3 list-disc pl-5 text-ink-2">{content.run_notes.map((n) => <li key={n}>{n}</li>)}</ul></Panel>
          </>
        );
      }}
    </Loaded>
  );
}
