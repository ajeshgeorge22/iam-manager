"use client";
import type { ReactNode } from "react";
import { words } from "@/lib/format";
import type { Design, Evidence, Json } from "@/lib/types";
import { Diagram } from "./diagram";
import { Status, Tag, scrolls } from "./ui";

type Rec = { key: string; statement: string; rationale: string; requirement_keys: string[]; evidence: Evidence[]; confidence: string };
const HIDDEN = new Set(["summary", "recommendations", "diagrams", "rego", "files", "decisions", "decision_records"]);
const isObject = (v: Json): v is { [k: string]: Json } => typeof v === "object" && v !== null && !Array.isArray(v);
const STATUS_FIELDS = new Set(["severity", "likelihood", "impact", "criticality", "complexity", "status"]);

function Cell({ name, value }: { name: string; value: Json }): ReactNode {
  if (value === null || value === "") return <span className="text-ink-2">-</span>;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.length ? <ul className="grid gap-0.5">{value.map((v, i) => <li key={i}>{isObject(v) ? Object.values(v).join(", ") : String(v)}</li>)}</ul> : <span className="text-ink-2">None</span>;
  if (isObject(value)) return Object.entries(value).map(([k, v]) => `${words(k)}: ${String(v)}`).join("; ");
  if (STATUS_FIELDS.has(name)) return <Status value={String(value)} />;
  if (name === "key" || name === "number") return <span className="font-mono text-[12.5px]">{String(value)}</span>;
  return typeof value === "string" && /^[a-z]+(_[a-z]+)+$/.test(value) ? words(value) : String(value);
}

// The database does not keep the order of fields, so the order people expect is set here.
const FIRST = ["key", "number", "title", "name", "event", "population", "party", "option", "criterion", "score", "control", "scope", "protocol", "stride", "boundary", "severity", "likelihood", "impact", "credential", "assurance"];
const LAST = ["depends_on", "note", "notes", "consequences", "recovery", "how_it_works", "mitigation", "rollback", "exit_criteria"];
const position = (k: string) => (FIRST.includes(k) ? FIRST.indexOf(k) : LAST.includes(k) ? 200 + LAST.indexOf(k) : 100);
const SECTIONS = ["methods", "roles", "attributes", "domains", "trust_boundaries", "agent_classes", "lifecycle", "jit", "standing_privilege", "break_glass", "applications", "waves", "certificates", "principles", "current_state"];
const TAIL = ["risks", "assumptions", "open_questions"];
const section = (k: string) => (SECTIONS.includes(k) ? SECTIONS.indexOf(k) : TAIL.includes(k) ? 200 + TAIL.indexOf(k) : 100);

export function Rows({ rows }: { rows: { [k: string]: Json }[] }) {
  const columns = Object.keys(rows[0]).sort((a, b) => position(a) - position(b));
  return (
    <div {...scrolls} className="overflow-x-auto rounded-lg border border-line">
      <table className="grid-table min-w-[760px] [&_th]:border-t-0">
        <thead><tr>{columns.map((c) => <th key={c}>{words(c)}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{columns.map((c) => <td key={c} className={c === "key" || c === "number" ? "w-14 whitespace-nowrap" : "min-w-[100px]"}><Cell name={c} value={r[c]} /></td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function Recommendations({ items }: { items: Rec[] }) {
  return (
    <ol className="grid gap-4">
      {items.map((r) => (
        <li key={r.key} className="border-l-2 border-accent pl-4">
          <p className="font-medium"><span className="mr-2 font-mono text-[12.5px] text-ink-2">{r.key}</span>{r.statement}</p>
          <p className="max-w-[80ch] text-ink-2">{r.rationale}</p>
          <p className="mt-1.5 flex flex-wrap gap-1.5">
            {r.evidence.map((e, i) => <Tag key={i}>{e.kind === "source" ? `Source: ${e.source_id}${e.section ? `, ${e.section}` : ""}` : "Assumption"}</Tag>)}
            {r.requirement_keys.length > 0 && <Tag>Answers {r.requirement_keys.join(", ")}</Tag>}
            <Tag>Confidence {r.confidence}</Tag>
          </p>
        </li>
      ))}
    </ol>
  );
}

/** Draws any agent's structured output. Everything is shown as text, never as HTML. */
export function DesignContent({ content, diagrams = true }: { content: Design; diagrams?: boolean }) {
  const drawn = (content.diagrams ?? []) as unknown as { name: string; title: string; mermaid: string }[];
  return (
    <div className="grid gap-6">
      <p className="max-w-[80ch] text-[15px]">{String(content.summary ?? "")}</p>
      {diagrams && drawn.map((d) => <section key={d.name} className="grid gap-2"><h3>{d.title}</h3><Diagram title={d.title} source={d.mermaid} /></section>)}
      <section className="grid gap-3"><h3>Recommendations</h3><Recommendations items={(content.recommendations ?? []) as unknown as Rec[]} /></section>
      {Object.entries(content).filter(([k, v]) => !HIDDEN.has(k) && !(Array.isArray(v) && !v.length)).sort(([a], [b]) => section(a) - section(b)).map(([key, value]) => (
        <section key={key} className="grid gap-2">
          <h3>{words(key)}</h3>
          {Array.isArray(value) && isObject(value[0]) ? <Rows rows={value as { [k: string]: Json }[]} />
            : Array.isArray(value) ? <ul className="grid list-disc gap-1 pl-5">{value.map((v, i) => <li key={i}>{String(v)}</li>)}</ul>
            : isObject(value) ? <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[180px_1fr]">{Object.entries(value).map(([k, v]) => <div key={k} className="contents"><dt className="text-ink-2">{words(k)}</dt><dd><Cell name={k} value={v} /></dd></div>)}</dl>
            : <p><Cell name={key} value={value} /></p>}
        </section>
      ))}
    </div>
  );
}
