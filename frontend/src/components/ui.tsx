"use client";
import { AlertTriangle, CheckCircle2, CircleDashed, LoaderCircle, X, XCircle } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import { statusOf, type Tone } from "@/lib/format";

const ICON = { good: CheckCircle2, warn: AlertTriangle, crit: XCircle, acc: LoaderCircle, muted: CircleDashed };
const COLOR: Record<Tone, string> = { good: "text-good", warn: "text-warn", crit: "text-crit", acc: "text-accent", muted: "text-ink-2" };

/** Status always has an icon and a word, never colour alone. */
/** For anything wider than a phone: people without a mouse can focus it and scroll with the arrow keys. */
export const scrolls = { tabIndex: 0, role: "region", "aria-label": "Table, scrolls sideways" } as const;

export function Status({ value, label, tone }: { value: string; label?: string; tone?: Tone }) {
  const [t, text] = statusOf(value);
  const shown = tone ?? t;
  const Icon = ICON[shown];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${COLOR[shown]}`}>
      <Icon size={14} strokeWidth={2.2} aria-hidden className={`flex-none ${shown === "acc" ? "animate-spin [animation-duration:2.5s]" : ""}`} />
      {label ?? text}
    </span>
  );
}

export function Panel({ title, action, children, className = "", flush = false }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={`panel ${className}`}>
      {title && <div className="head"><h2>{title}</h2>{action}</div>}
      <div className={flush ? "" : `px-[18px] pb-4 ${title ? "" : "pt-4"}`}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, lead, children }: { title: string; lead: string; children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center gap-3">
      <div className="mr-auto min-w-0"><h1>{title}</h1><p className="max-w-[75ch] text-ink-2">{lead}</p></div>
      {children}
    </header>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="px-[18px] py-6 text-ink-2">{children}</p>;

/** Shows loading and errors in one place, so no page can mistake "failed" for "empty". */
export function Loaded<T>({ data, error, children }: { data?: T; error?: ApiError; children: (data: T) => ReactNode }) {
  if (data !== undefined) return <>{children(data)}</>;
  if (error)
    return (
      <div className="panel px-[18px] py-5" role="alert">
        <Status value="failed" label={error.message} />
        {error.detail && <p className="mt-1 text-ink-2">{error.detail}</p>}
      </div>
    );
  return <p className="px-1 py-6 text-ink-2" role="status">Loading...</p>;
}

export function ErrorNote({ error }: { error?: ApiError | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="rounded-[7px] border border-crit bg-crit-wash px-3 py-2">
      <strong className="font-semibold">{error.message}.</strong> {error.detail}
    </p>
  );
}

export function Dialog({ title, open, onClose, children, wide = false }: { title: string; open: boolean; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (open && d && !d.open) d.showModal();
    if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => { if (e.target === ref.current) onClose(); }} aria-label={title}
      className={`${wide ? "w-[min(980px,calc(100vw-32px))]" : "w-[min(600px,calc(100vw-32px))]"} max-h-[88vh] rounded-xl border border-line-strong bg-surface p-0 text-ink backdrop:bg-black/60`}>
      {open && (
        <div className="grid gap-4 p-5">
          <div className="flex items-start gap-3"><h2 className="mr-auto text-[17px]">{title}</h2><button className="rounded p-1 hover:bg-raised" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
          {children}
        </div>
      )}
    </dialog>
  );
}

export function Tabs({ items, value, onChange, label }: { items: [string, ReactNode][]; value: string; onChange: (v: string) => void; label: string }) {
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto border-b border-line">
      {items.map(([key, text], i) => (
        <button key={key} role="tab" id={`tab-${key}`} aria-selected={value === key} tabIndex={value === key ? 0 : -1} onClick={() => onChange(key)}
          onKeyDown={(e) => {
            const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
            if (!step) return;
            const next = items[(i + step + items.length) % items.length][0];
            onChange(next);
            document.getElementById(`tab-${next}`)?.focus();
          }}
          className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 ${value === key ? "border-accent font-medium text-ink" : "border-transparent text-ink-2 hover:text-ink"}`}>{text}</button>
      ))}
    </div>
  );
}

export function Stage({ stage }: { stage: number }) {
  return (
    <div className="grid gap-1.5">
      <div className="flex w-32 gap-0.5" aria-hidden>{Array.from({ length: 8 }, (_, i) => <i key={i} className={`h-1 flex-1 rounded-sm ${i < stage ? "bg-accent" : "bg-line"}`} />)}</div>
      <span className="text-[13px] text-ink-2">{stage} of 8</span>
    </div>
  );
}

export const Hash = ({ value }: { value: string }) => <code className="block break-all rounded-[7px] border border-line bg-page px-2.5 py-2 font-mono text-[12.5px]">{value}</code>;
export const Tag = ({ children }: { children: ReactNode }) => <span className="inline-block rounded border border-line-strong px-1.5 py-px text-[12px] text-ink-2">{children}</span>;
