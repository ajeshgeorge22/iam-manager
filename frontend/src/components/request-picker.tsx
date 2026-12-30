"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";
import { useApi, useEvents } from "@/lib/api";
import type { RequestDetail, RequestSummary } from "@/lib/types";
import { Loaded, PageHeader, Status } from "./ui";

/** Pages about one request share this frame. Without a choice it opens the newest one that has reached stage `from`. */
export function RequestPage({ title, lead, children, from = 1 }: { title: string; lead: string; from?: number; children: (request: RequestDetail) => ReactNode }) {
  const router = useRouter();
  const chosen = useSearchParams().get("request");
  const list = useApi<RequestSummary[]>("/architecture/requests");
  const id = chosen || (list.data?.find((r) => r.stage >= from) ?? list.data?.[0])?.id || null;
  const detail = useApi<RequestDetail>(id ? `/architecture/requests/${id}` : null, 5000);
  useEvents(id, detail.reload);
  return (
    <>
      <PageHeader title={title} lead={lead}>
        {!!list.data?.length && (
          <label className="flex items-center gap-2"><span className="text-ink-2">Request</span>
            <select className="field max-w-[340px]" value={id ?? ""} onChange={(e) => router.replace(`?request=${e.target.value}`)}>
              {list.data.map((r) => <option key={r.id} value={r.id}>{r.reference} {r.title}</option>)}
            </select>
          </label>
        )}
      </PageHeader>
      <Loaded data={list.data} error={list.error}>
        {(all) => all.length ? (
          <Loaded data={detail.data} error={detail.error}>
            {(r) => (
              <>
                <p className="flex flex-wrap items-center gap-x-4 gap-y-1"><strong>{r.title}</strong><Status value={r.status} label={r.status === "running" ? r.stage_label : undefined} /><span className="text-ink-2">Requested by {r.requester}</span>
                  <Link className="link" href={`/workbench/${r.id}`}>Open request</Link></p>
                {children(r)}
              </>
            )}
          </Loaded>
        ) : <p className="panel px-[18px] py-6">No requests yet. <Link className="link" href="/workbench">Start one in the workbench</Link>.</p>}
      </Loaded>
    </>
  );
}
