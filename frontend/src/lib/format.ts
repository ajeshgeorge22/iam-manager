export const AGENTS: Record<string, string> = {
  supervisor: "Supervisor", architecture: "Enterprise architecture", authentication: "Authentication", authorization: "Authorization", governance: "Identity governance",
  nonhuman: "AI-agent identity", pam_pki: "PAM and PKI", modernization: "Modernization", security: "Security review", engineering: "Engineering", advisory: "Advisory",
};

export type Tone = "good" | "warn" | "crit" | "acc" | "muted";
const STATUS: Record<string, [Tone, string]> = {
  queued: ["muted", "Queued"], running: ["acc", "Running"], needs_input: ["warn", "Needs an answer"], awaiting_approval: ["warn", "Waiting for approval"], completed: ["good", "Complete"],
  rejected: ["crit", "Rejected"], needs_attention: ["crit", "Needs attention"], cancelled: ["muted", "Cancelled"], failed: ["crit", "Failed"], passed: ["good", "Passed"], "not completed": ["warn", "Not completed"], "not applicable": ["muted", "Not applicable"],
  warning: ["warn", "Check this"], interrupted: ["warn", "Interrupted"], done: ["good", "Done"], denied: ["crit", "Denied"], pending: ["warn", "Waiting"], approved: ["good", "Approved"], revise: ["warn", "Changes requested"],
  expired: ["crit", "Expired"], superseded: ["muted", "Replaced by a newer version"], active: ["good", "Active"], requested: ["warn", "Waiting for approval"], suspended: ["warn", "Suspended"], revoked: ["crit", "Revoked"],
  candidate: ["warn", "Candidate"], live: ["good", "Live"], retired: ["muted", "Retired"], Live: ["good", "Live"], Simulated: ["warn", "Simulated"], Offline: ["crit", "Offline"],
  low: ["muted", "Low"], medium: ["warn", "Medium"], high: ["crit", "High"], critical: ["crit", "Critical"], designed: ["good", "Designed"], "needs organisation": ["warn", "Needs the organisation"], gap: ["crit", "Gap"],
};
export const statusOf = (value: string): [Tone, string] => STATUS[value] ?? ["muted", words(value)];

export function words(value: string): string {
  const text = value.replaceAll("_", " ").replaceAll(".", " ").trim();
  const fixed = text.replace(/\b(scim|sod|jit|kpis?|api|id|pam|pki|ttl|oauth|url)\b/gi, (w) => ({ kpis: "KPIs", kpi: "KPI", oauth: "OAuth", sod: "SoD" })[w.toLowerCase()] ?? w.toUpperCase());
  return fixed.charAt(0).toUpperCase() + fixed.slice(1);
}

export function ago(iso: string | null, now = Date.now()): string {
  if (!iso) return "never";
  const seconds = Math.round((now - new Date(iso).getTime()) / 1000);
  const future = seconds < 0;
  const s = Math.abs(seconds);
  const [n, unit] = s < 60 ? [0, "just now"] : s < 3600 ? [Math.round(s / 60), "minute"] : s < 86400 ? [Math.round(s / 3600), "hour"] : [Math.round(s / 86400), "day"];
  if (unit === "just now") return unit;
  const text = `${n} ${unit}${n === 1 ? "" : "s"}`;
  return future ? `in ${text}` : `${text} ago`;
}

export const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
export const seconds = (ms: number | null) => (ms === null ? "-" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
