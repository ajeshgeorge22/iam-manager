"use client";
import { scrolls } from "./ui";
import type { Dashboard, Integration } from "@/lib/types";
import { AGENTS, plural } from "@/lib/format";

const ORDER = ["architecture", "authentication", "authorization", "governance", "nonhuman", "pam_pki", "modernization", "security", "engineering", "advisory"];
const TARGETS: [string, string, string | null][] = [
  ["knowledge", "Knowledge base", "knowledge"], ["database", "Request text", "database"], ["opa", "Design rules on OPA", "opa"], ["sandbox", "Sandbox", "sandbox"], ["validators", "Built-in checks", null],
];
const W = 164, H = 48, GATE = { x: 496, y: 230 }, TX = 652, TW = 194;
const ax = (i: number) => (i % 2 ? 196 : 14);
const ay = (i: number) => 12 + Math.floor(i / 2) * 86 + (i % 2 ? 43 : 0);
const ty = (i: number) => 20 + i * 93;

// First-column lines run through the gap between second-column agents.
const into = (i: number) => {
  const y = ay(i) + H / 2;
  const start = i % 2 ? `M${ax(i) + W} ${y}` : `M${ax(i) + W} ${y}H${196 + W}`;
  return `${start}C${196 + W + 62} ${y} ${GATE.x - 96} ${GATE.y} ${GATE.x - 42} ${GATE.y}`;
};
const out = (i: number) => {
  const y = ty(i) + H / 2;
  return `M${GATE.x + 42} ${GATE.y}C${GATE.x + 100} ${GATE.y} ${TX - 70} ${y} ${TX} ${y}`;
};

export function AgentMap({ data, integrations, selected, onSelect }: { data: Dashboard; integrations?: Integration[]; selected: string | null; onSelect: (agent: string | null) => void }) {
  const agent = (name: string) => data.agents.find((a) => a.name === name);
  const calls = (name: string) => data.edges.filter((e) => e.agent === name);
  const agentEdges = ORDER.map((name, i) => {
    const state = agent(name)?.running ? "run" : calls(name).some((e) => !e.allowed) ? "no" : calls(name).length ? "used" : "";
    return { d: into(i), state, key: name };
  });
  const targetEdges = TARGETS.map(([key], i) => {
    const mine = data.edges.filter((e) => e.target === key && (!selected || e.agent === selected));
    return { d: out(i), state: mine.length ? (mine.some((e) => data.agents.find((a) => a.name === e.agent)?.running) ? "run" : "used") : "", key };
  });
  const rank = (s: string) => ["", "used", "no", "run"].indexOf(s);
  const denied = data.edges.filter((e) => !e.allowed).reduce((n, e) => n + e.count, 0);

  return (
    <div {...scrolls} className="overflow-x-auto px-2 pb-2">
      <svg viewBox="0 0 860 462" className="map block h-auto w-full min-w-[720px]" role="group" aria-label="Specialist agents reach their tools only through the tool gateway. Select an agent to filter the request list.">
        {[...agentEdges, ...targetEdges].sort((a, b) => rank(a.state) - rank(b.state)).map((e) => <path key={e.key} className={`edge ${e.state}`} d={e.d} />)}
        {ORDER.map((name, i) => {
          const a = agent(name);
          const count = a?.tool_calls ?? 0;
          const note = a?.running ? "Running" : a?.denied_calls ? `${plural(a.denied_calls, "call")} denied` : count ? `${plural(count, "tool call")} today` : "Idle";
          const pick = () => onSelect(selected === name ? null : name);
          return (
            <g key={name} className={`node ${a?.running ? "run" : ""}`} role="button" tabIndex={0} aria-pressed={selected === name} aria-label={`${AGENTS[name]}, ${note}. Filter requests.`} onClick={pick}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } }}>
              <rect x={ax(i)} y={ay(i)} width={W} height={H} rx={8} />
              <text x={ax(i) + 12} y={ay(i) + 20}>{AGENTS[name]}</text>
              <text className="sub" x={ax(i) + 12} y={ay(i) + 37}>{note}</text>
            </g>
          );
        })}
        <circle cx={GATE.x} cy={GATE.y} r={42} fill="var(--accent-wash)" stroke="var(--accent)" strokeWidth={1.5} />
        <text x={GATE.x} y={GATE.y - 3} textAnchor="middle">Tool</text>
        <text x={GATE.x} y={GATE.y + 14} textAnchor="middle">gateway</text>
        <text className="sub" x={GATE.x} y={GATE.y + 64} textAnchor="middle">{denied ? `${plural(denied, "call")} denied` : "OPA checks every call"}</text>
        {TARGETS.map(([key, title, integration], i) => {
          const n = data.edges.filter((e) => e.target === key && (!selected || e.agent === selected)).reduce((sum, e) => sum + e.count, 0);
          const state = integration ? (integrations?.find((x) => x.key === integration)?.status ?? "Checking") : "Live";
          return (
            <g key={key} className="tool">
              <rect x={TX} y={ty(i)} width={TW} height={H} rx={8} />
              <text x={TX + 12} y={ty(i) + 20}>{title}</text>
              <text className="sub" x={TX + 12} y={ty(i) + 37}>{state}, {plural(n, "call")} today</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
